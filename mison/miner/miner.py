from abc import ABC, abstractmethod
from pathlib import Path
from datetime import datetime
from typing import List, final
from collections import deque
import subprocess

from git import Repo, NULL_TREE
from pydriller import Repository, ModificationType
import requests

__all__ = ['CommitMiner', 'GitMiner', 'PydrillerMiner', 'GithubMiner', 'GitPythonMiner']

from mison.objects import ModifiedFile, Commit
import logging


def decode_metadata(value: bytes) -> str:
    """Decode Git metadata while accommodating legacy encodings."""

    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return value.decode(encoding)
        except UnicodeDecodeError:
            continue

    return value.decode("utf-8", errors="replace")


class CommitMiner(ABC):
    """ABC for mining commits from different repositories with different VCS."""
    def __init__(self, repo: str):
        """
        :param repo: String indicating the repository
        """
        self._repo = repo

    @property
    @final
    def repo(self):
        """String indicating the repository to be mined. Either a path or URL"""
        return self._repo

    @abstractmethod
    def mine_commits(self) -> List[Commit]:
        """Mine the repository using the specified parameters and return a list of Commits"""
        ...


class GitPythonMiner(CommitMiner):
    """Commit miner using the 'git' library as backend"""

    def __init__(self, repo: str, start_commit: str = None,
                         skip_merge_commits=False):
        """Mine all commits with a BFS from a given commit to its parents.

        :param repo: str, Path to repository to be mined
        :param start_commit: str, Hash of the starting commit
        :param skip_merge_commits: bool, Skip commits with more than 1 parent
        """
        super().__init__(repo)
        self._repo_obj = Repo(repo)
        self._skip_merge_commits = skip_merge_commits
        self._start_commit = start_commit
        self._logger = logging.getLogger(f"mison.miner.{type(self).__name__}")
        self._logger.info(f"Initiliazed repository {repo}.")

    def mine_commits(self) -> List[Commit]:
        commits: List[Commit] = []
        visited = set()
        if self._start_commit is None:
            start_commit = self._repo_obj.head.commit
        else:
            start_commit = self._repo_obj.commit(self._start_commit)
        self._logger.info("Starting mining commits...")
        queue = deque([start_commit])

        while queue:
            commit = queue.popleft()
            self._logger.info(f"Processing {commit.hexsha}")
            if commit.hexsha in visited: continue
            visited.add(commit.hexsha)

            # Enqueue parent commits
            for parent in commit.parents:
                queue.append(parent)

            # Skip merge commits (more than one parent)
            if self._skip_merge_commits and len(commit.parents) > 1:
                self._logger.info(f"Skipping merge commit {commit.hexsha}")
                continue

            modified_files: List[ModifiedFile] = []

            # --- ✅ get file stats directly from Git (binary-safe)
            result = subprocess.run(
                ["git", "-C", self._repo, "show", "--numstat", "--format=", commit.hexsha],
                capture_output=True, text=True, check=True
            )
            numstat = {}
            for line in result.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) != 3:
                    continue
                added, deleted, path = parts
                if added == "-" or deleted == "-":  # binary file
                    numstat[path] = (0, 0)
                else:
                    numstat[path] = (int(added), int(deleted))
            # ---

            # Diff against parent or NULL_TREE for change types
            if commit.parents:
                parent = commit.parents[0]
                diffs = parent.diff(commit, create_patch=False)
            else:
                diffs = commit.diff(NULL_TREE, create_patch=False)

            for diff in diffs:
                # default additions/deletions = 0; override with numstat if available
                additions, deletions = numstat.get(diff.b_path or diff.a_path, (0, 0))

                if diff.renamed:
                    mod_type = ModificationType.RENAME
                elif diff.new_file:
                    mod_type = ModificationType.ADD
                elif diff.deleted_file:
                    mod_type = ModificationType.DELETE
                else:
                    mod_type = ModificationType.MODIFY

                modified_files.append(
                    ModifiedFile(
                        new_path=diff.b_path,
                        old_path=diff.a_path,
                        modification_type=mod_type,
                        additions=additions,
                        deletions=deletions,
                    )
                )

            commits.append(
                Commit(
                    sha=commit.hexsha,
                    author_name=commit.author.name,
                    author_email=commit.author.email,
                    committer_name=commit.committer.name,
                    committer_email=commit.committer.email,
                    commit_date=commit.committed_datetime,
                    modified_files=modified_files,
                )
            )
        self._logger.info("Finished mining commits.")
        return commits


class PydrillerMiner(CommitMiner):
    """Commit miner using the Pydriller library as backend"""

    def __init__(self, repo: str, **kwargs):
        """Mining git repository commits and file modifications with Pydriller library

        :param repo: str, Path to the repository (can be online, will be temporarily cloned)
        :param kwargs: kwargs for pydriller.Repository (filters, commits range)
        """

        super().__init__(repo)
        self._pydriller_kwargs = {k: v for k, v in kwargs.items() if v is not None}
        self._logger = logging.getLogger(f"mison.miner.{type(self).__name__}")
        self._logger.info(f"Initiliazed repository {repo}.")

    def mine_commits(self) -> List[Commit]:
        data = []

        self._logger.info("Starting mining commits...")
        for commit in Repository(self._repo, **self._pydriller_kwargs).traverse_commits():
            modified_files = []
            self._logger.info(f"Processing {commit.hash}")
            for file in commit.modified_files:
                new_path = None if file.new_path is None else f"{commit.project_name}/{Path(file.new_path).as_posix()}"
                old_path = None if file.old_path is None else f"{commit.project_name}/{Path(file.old_path).as_posix()}"
                modified_files.append(ModifiedFile(new_path=new_path, old_path=old_path,
                                                   modification_type=file.change_type, deletions=file.deleted_lines,
                                                   additions=file.added_lines))
            data.append(Commit(sha=commit.hash, author_name=commit.author.name, author_email=commit.author.email.lower(),
                               committer_name=commit.committer.name, committer_email=commit.committer.email.lower(),
                               commit_date=commit.committer_date, modified_files=modified_files))

        self._logger.info("Finished mining commits.")
        return data


class GithubMiner(CommitMiner):
    """Commit miner using GitHub API to mine from remote GitHub repository."""
    def __init__(self, repo: str, github_token: str, per_page: int = 100):
        """ Mining git repository commits and file modifications with GitHub API.

        :param repo: str, Full URL of the GitHub repository
        :param github_token: str, GitHub API token
        :param per_page: int, Number of commits to return per page, passed to the GitHub API request (optional, default 100)
        """
        super().__init__(repo)
        self._github_token = github_token
        self._per_page = per_page
        owner_repo = repo.removeprefix('https://github.com/')
        self._owner, self._repo_name = owner_repo.split('/')
        self._logger = logging.getLogger(f"mison.miner.{type(self).__name__}")
        self._logger.info(f"Initiliazed repository {repo}.")

    def mine_commits(self) -> List[Commit]:
        project_commits_query = f"https://api.github.com/repos/{self._owner}/{self._repo_name}/commits"
        headers = {'Authorization': f'token {self._github_token}'}
        params = {'per_page': self._per_page}

        commits_data = []
        page = 1

        self._logger.info("Starting mining commits...")
        while True:
            params['page'] = page
            response = requests.get(project_commits_query, headers=headers, params=params)
            project_commits_data: list[dict] = response.json()

            if not project_commits_data:
                break

            for item in project_commits_data:
                commit_sha = item['sha']
                self._logger.info(f"Processing {commit_sha}")
                author_name: str = item.get('commit', {}).get('author', {}).get('name', None)
                author_email: str = item.get('commit', {}).get('author', {}).get('email', None)
                committer_name: str = item.get('commit', {}).get('committer', {}).get('name', None)
                committer_email: str = item.get('commit', {}).get('committer', {}).get('email', None)
                commit_date: str = item.get('commit', {}).get('committer', {}).get('date', None)

                if commit_date:
                    commit_date: datetime = datetime.fromisoformat(commit_date.replace("Z", "+00:00"))

                # Fetch detailed commit changes
                commit_changes_query = f"{project_commits_query}/{commit_sha}"
                commit_changes_response = requests.get(commit_changes_query, headers=headers)
                commit_changes_data = commit_changes_response.json()

                modified_files = []
                for file in commit_changes_data.get("files", []):
                    status = file.get("status")
                    match status:
                        case "added":
                            status = ModificationType.ADD
                        case "removed":
                            status = ModificationType.DELETE
                            # Compatibility with PyDriller
                            file["previous_filename"] = file.get("filename")
                            file["filename"] = None
                        case "modified":
                            status = ModificationType.MODIFY
                        case "renamed":
                            status = ModificationType.RENAME
                        case "copied":
                            status = ModificationType.COPY
                        case _:
                            status = ModificationType.UNKNOWN

                    new_path = f"{self._repo_name}/{file.get('filename')}"
                    old_path = None if file.get("previous_filename", None) is None else f"{self._repo_name}/{file.get('previous_filename')}"
                    modified_files.append(
                        ModifiedFile(new_path=new_path, old_path=old_path,
                                     modification_type=status, additions=file.get("additions", 0),
                                     deletions=file.get("deletions", 0)))
                commit_entry = Commit(
                    sha=commit_sha,
                    author_name=author_name,
                    author_email=author_email,
                    committer_name=committer_name,
                    committer_email=committer_email,
                    commit_date=commit_date,
                    modified_files=modified_files)
                commits_data.append(commit_entry)

            page += 1

        self._logger.info("Finished mining commits.")
        return commits_data


class GitMiner(CommitMiner):
    """Commit miner using Git directly as backend."""

    def __init__(
        self,
        repo: str,
        start_commit: str = None,
        skip_merge_commits=False,
    ):
        """Mine all commits with a BFS from a given commit to its parents.

        :param repo: str, Path to repository to be mined
        :param start_commit: str, Hash of the starting commit
        :param skip_merge_commits: bool, Skip commits with more than 1 parent
        """
        super().__init__(repo)
        self._skip_merge_commits = skip_merge_commits
        self._start_commit = start_commit
        self._logger = logging.getLogger(
            f"mison.miner.{type(self).__name__}"
        )

        self._git("rev-parse", "--git-dir")

        self._logger.info(f"Initialized repository {repo}.")

    def _git(self, *args: str) -> bytes:
        """Execute a Git command and return its output as raw bytes."""

        result = subprocess.run(
            ["git", "-C", self._repo, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
        )

        return result.stdout

    def _mine_metadata(self) -> dict:
        """Retrieve commit metadata without implicit text decoding."""

        start_commit = self._start_commit or "HEAD"

        output = self._git(
            "log",
            "--encoding=UTF-8",
            "--format=%H%x00%P%x00%an%x00%ae%x00%cn%x00%ce%x00%cI",
            "-z",
            start_commit,
            "--",
        )

        fields = output.split(b"\x00")

        if fields[-1] == b"":
            fields.pop()

        if len(fields) % 7 != 0:
            raise ValueError(
                f"Unexpected Git metadata format for {self._repo}"
            )

        metadata = {}

        for i in range(0, len(fields), 7):

            sha = fields[i].decode("ascii")

            metadata[sha] = {
                "parents": fields[i + 1].decode("ascii").split(),
                "author_name": decode_metadata(fields[i + 2]),
                "author_email": decode_metadata(fields[i + 3]),
                "committer_name": decode_metadata(fields[i + 4]),
                "committer_email": decode_metadata(fields[i + 5]),
                "commit_date": datetime.fromisoformat(
                    fields[i + 6].decode("ascii").replace("Z", "+00:00")
                ),
            }

        return metadata

    def _diff_args(self, sha: str, parents: list) -> list:
        """Construct arguments for diffing against the first parent."""

        args = [
            "diff-tree",
            "--no-commit-id",
            "-r",
            "-M",
        ]

        if parents:
            args.extend([parents[0], sha])
        else:
            args.extend(["--root", sha])

        return args

    def _mine_numstat(self, sha: str, parents: list) -> dict:
        """Retrieve file-level additions and deletions."""

        output = self._git(
            *self._diff_args(sha, parents),
            "--numstat",
            "-z",
            "--",
        )

        fields = output.split(b"\x00")
        numstat = {}

        i = 0

        while i < len(fields):

            field = fields[i]
            i += 1

            if not field:
                continue

            parts = field.split(b"\t", 2)

            if len(parts) != 3:
                raise ValueError(
                    f"Unexpected numstat format for commit {sha}"
                )

            added, deleted, path = parts

            # Renamed files have a separate old and new path.
            if path == b"":
                old_path = fields[i]
                new_path = fields[i + 1]
                i += 2
                path = new_path

            # Binary files do not have line-level statistics.
            if added == b"-" or deleted == b"-":
                numstat[path] = (0, 0)
            else:
                numstat[path] = (int(added), int(deleted))

        return numstat

    def _mine_modified_files(
        self,
        sha: str,
        parents: list,
    ) -> List[ModifiedFile]:
        """Retrieve modified files and their change types."""

        numstat = self._mine_numstat(sha, parents)

        output = self._git(
            *self._diff_args(sha, parents),
            "--name-status",
            "-z",
            "--",
        )

        fields = output.split(b"\x00")
        modified_files: List[ModifiedFile] = []

        i = 0

        while i < len(fields):

            status = fields[i]
            i += 1

            if not status:
                continue

            change_type = status[:1]

            if change_type == b"R":
                old_path = fields[i]
                new_path = fields[i + 1]
                i += 2

                mod_type = ModificationType.RENAME

            elif change_type == b"C":
                old_path = fields[i]
                new_path = fields[i + 1]
                i += 2

                mod_type = ModificationType.COPY

            else:
                path = fields[i]
                i += 1

                if change_type == b"A":
                    old_path = None
                    new_path = path
                    mod_type = ModificationType.ADD

                elif change_type == b"D":
                    old_path = path
                    new_path = None
                    mod_type = ModificationType.DELETE

                else:
                    old_path = path
                    new_path = path
                    mod_type = ModificationType.MODIFY

            additions, deletions = numstat.get(
                new_path or old_path,
                (0, 0),
            )

            modified_files.append(
                ModifiedFile(
                    new_path=(
                        decode_metadata(new_path)
                        if new_path is not None
                        else None
                    ),
                    old_path=(
                        decode_metadata(old_path)
                        if old_path is not None
                        else None
                    ),
                    modification_type=mod_type,
                    additions=additions,
                    deletions=deletions,
                )
            )

        return modified_files

    def mine_commits(self) -> List[Commit]:

        commits: List[Commit] = []
        visited = set()

        start_commit = self._git(
            "rev-parse",
            "--verify",
            f"{self._start_commit or 'HEAD'}^{{commit}}",
        ).decode("ascii").strip()

        self._logger.info("Starting mining commits...")

        metadata = self._mine_metadata()

        queue = deque([start_commit])

        while queue:

            sha = queue.popleft()

            if sha in visited:
                continue

            visited.add(sha)

            self._logger.info(f"Processing {sha}")

            commit = metadata[sha]
            parents = commit["parents"]

            # Enqueue parent commits.
            for parent in parents:
                queue.append(parent)

            # Skip merge commits (more than one parent).
            if self._skip_merge_commits and len(parents) > 1:
                self._logger.info(f"Skipping merge commit {sha}")
                continue

            modified_files = self._mine_modified_files(
                sha,
                parents,
            )

            commits.append(
                Commit(
                    sha=sha,
                    author_name=commit["author_name"],
                    author_email=commit["author_email"],
                    committer_name=commit["committer_name"],
                    committer_email=commit["committer_email"],
                    commit_date=commit["commit_date"],
                    modified_files=modified_files,
                )
            )

        self._logger.info("Finished mining commits.")

        return commits