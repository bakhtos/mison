from .miner import GitMiner, GithubMiner, PydrillerMiner, GitPythonMiner
from .objects import Developer, File, Component
from .objects.json import CommitJSONEncoder, CommitJSONDecoder
from .networks import DevFileMapping
from .networks.collaboration import CountCollaboration, CosineCollaboration
from .networks.coupling import OrganizationalCoupling, LogicalCoupling, NormalizedOrganizationalCoupling

import argparse
import datetime
import importlib.util
import sys
import json
from pathlib import Path
from typing import Callable


def import_mapping(filename: str, funcname: str) -> Callable:
    path = Path(filename).resolve()

    if not path.is_file():
        raise FileNotFoundError(path)

    spec = importlib.util.spec_from_file_location(
        f"_mison_{funcname}", path
    )

    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot import mapping from {path}")

    module = importlib.util.module_from_spec(spec)

    original_sys_path = sys.path.copy()

    try:
        sys.path.insert(0, str(path.parent))
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = original_sys_path

    mapping = getattr(module, funcname, None)

    if not callable(mapping):
        raise TypeError(
            f"{path} must define a callable '{funcname}'"
        )

    return mapping


def main_commit(args):
    if args.backend == 'pydriller':
        pydriller_kwargs = {'since': args.since,
                            'from_commit': args.from_commit,
                            'from_tag': args.from_tag,
                            'to': args.to,
                            'to_commit': args.to_commit,
                            'to_tag': args.to_tag,
                            'order': args.order,
                            'only_in_branch': args.only_in_branch,
                            'only_no_merge': args.only_no_merge,
                            'only_authors': args.only_authors,
                            'only_commits': args.only_commits,
                            'only_releases': args.only_releases,
                            'filepath': args.filepath,
                            'only_modifications_with_file_types': args.only_modifications_with_file_types
                            }
        miner = PydrillerMiner(args.repo, **pydriller_kwargs)
    elif args.backend == 'github':
        miner = GithubMiner(repo=args.repo, github_token=args.github_token, per_page=args.per_page)
    elif args.backend == 'git':
        miner = GitMiner(repo=args.repo, start_commit=args.start_commit, skip_merge_commits=args.skip_merge_commits)
    elif args.backend == 'gitpython':
        miner = GitPythonMiner(repo=args.repo, start_commit=args.start_commit, skip_merge_commits=args.skip_merge_commits)
    data = miner.mine_commits()
    with open(args.out, 'w', encoding="utf-8") as f:
        json.dump(data, f, cls=CommitJSONEncoder, indent=4)

def main_network(args):
    with open(args.commit_json, 'r', encoding="utf-8") as f:
        data = json.load(f, cls=CommitJSONDecoder)
    if args.developer_mapping is not None:
        if args.developer_mapping.endswith(".py"):
            dev_mapping = import_mapping(args.developer_mapping, "developer_mapping")
        elif args.developer_mapping.endswith(".json"):
            with open(args.developer_mapping, 'r', encoding="utf-8") as f:
                dev_mapping = json.load(f)
                dev_mapping = {
                    Developer(k): Developer(v) if v is not None else None
                    for k, v in dev_mapping.items()
                }
        else:
            raise ValueError("--developer-mapping must be a .py or .json file")
    if args.component_mapping is not None:
        if args.component_mapping.endswith(".py"):
            comp_mapping = import_mapping(args.component_mapping, "component_mapping")
        elif args.component_mapping.endswith(".json"):
            with open(args.component_mapping, 'r', encoding="utf-8") as f:
                comp_mapping = json.load(f)
                comp_mapping = {
                    File(k): Component(v) if v is not None else None
                    for k, v in comp_mapping.items()
                }
        else:
            raise ValueError("--component-mapping must be a .py or .json file")
    G = DevFileMapping(data)
    savefile = Path(args.commit_json).with_suffix("")
    if args.track_rename:
        G.map_renamed_files()
    if args.developer_mapping is not None:
        G.map_developers(dev_mapping, keep_null=args.dev_keep_null)
    if args.component_mapping is not None:
        G = G.apply_component_mapping(comp_mapping, keep_null=args.comp_keep_null)
    if "count" in args.collaboration:
        D = CountCollaboration(G)
        D.to_json(f"{savefile}_collaboration_count.json")
    if "cosine" in args.collaboration:
        D = CosineCollaboration(G)
        D.to_json(f"{savefile}_collaboration_cosine.json")
    if "organizational" in args.coupling:
        D = OrganizationalCoupling(G)
        D.to_json(f"{savefile}_coupling_organizational.json")
        if "norm-organizational" in args.coupling:
            D = D.normalize()
            D.to_json(f"{savefile}_coupling_organizational_norm.json")
    elif "norm-organizational" in args.coupling:
        D = NormalizedOrganizationalCoupling(G)
        D.to_json(f"{savefile}_coupling_organizational_norm.json")
    if "logical" in args.coupling:
        D = LogicalCoupling(G)
        D.to_json(f"{savefile}_coupling_logical.json")

def configure_miner_parser(subparsers):

    miner = subparsers.add_parser(
        "miner",
        help="Mine commits of a repository"
    )

    backends = miner.add_subparsers(
        dest="backend",
        required=True,
        help="Available commit mining backends"
    )

    # Common parameters shared by all mining backends.
    common = argparse.ArgumentParser(add_help=False)

    common.add_argument(
        "--repo",
        metavar="REPOSITORY",
        required=True,
        help="Path to the repository (local path or URL)"
    )

    common.add_argument(
        "--out",
        metavar="OUTPUT JSON",
        required=True,
        help="Output path for the JSON file of mined commits"
    )

    # Git backend.
    git = backends.add_parser(
        "git",
        parents=[common],
        help="Mine commits using git"
    )

    git.add_argument(
        "--start-commit",
        metavar="COMMIT",
        help="Start traversing history from this commit "
             "towards its parents recursively"
    )

    git.add_argument(
        "--skip-merge-commits",
        action="store_true",
        help="Ignore commits with more than one parent"
    )

    git.set_defaults(func=main_commit)

    # GitPython backend
    gitpython = backends.add_parser(
        "gitpython",
        parents=[common],
        help="Mine commits using GitPython"
    )

    gitpython.add_argument(
        "--start-commit",
        metavar="COMMIT",
        help="Start traversing history from this commit "
             "towards its parents recursively"
    )

    gitpython.add_argument(
        "--skip-merge-commits",
        action="store_true",
        help="Ignore commits with more than one parent"
    )

    gitpython.set_defaults(func=main_commit)

    # PyDriller backend.
    pydriller = backends.add_parser(
        "pydriller",
        parents=[common],
        help="Mine commits using PyDriller"
    )

    pydriller.add_argument(
        "--from-date",
        metavar="ISO DATE",
        type=datetime.datetime.fromisoformat,
        help="Only analyze commits after this date (ISO format)"
    )

    pydriller.add_argument(
        "--from-commit",
        metavar="COMMIT",
        help="Only analyze commits after this commit hash"
    )

    pydriller.add_argument(
        "--from-tag",
        metavar="TAG",
        help="Only analyze commits after this commit tag"
    )

    pydriller.add_argument(
        "--to-date",
        metavar="ISO DATE",
        type=datetime.datetime.fromisoformat,
        help="Only analyze commits up to this date (ISO format)"
    )

    pydriller.add_argument(
        "--to-commit",
        metavar="COMMIT",
        help="Only analyze commits up to this commit hash"
    )

    pydriller.add_argument(
        "--to-tag",
        metavar="TAG",
        help="Only analyze commits up to this commit tag"
    )

    pydriller.add_argument(
        "--order",
        choices=[
            "date-order",
            "author-date-order",
            "topo-order",
            "reverse"
        ],
        help="PyDriller traversal order"
    )

    pydriller.add_argument(
        "--only-in-branch",
        metavar="BRANCH",
        help="Only analyze commits belonging to this branch"
    )

    pydriller.add_argument(
        "--only-no-merge",
        action="store_true",
        help="Exclude merge commits"
    )

    pydriller.add_argument(
        "--only-authors",
        metavar="AUTHOR",
        nargs="+",
        help="Only analyze commits made by these authors"
    )

    pydriller.add_argument(
        "--only-commits",
        metavar="COMMIT",
        nargs="+",
        help="Only analyze these commits"
    )

    pydriller.add_argument(
        "--only-releases",
        action="store_true",
        help="Only analyze tagged commits"
    )

    pydriller.add_argument(
        "--filepath",
        metavar="PATH",
        help="Only analyze commits that modified this file"
    )

    pydriller.add_argument(
        "--only-modifications-with-file-types",
        metavar="TYPE",
        nargs="+",
        help="Only analyze commits modifying these file types"
    )

    pydriller.set_defaults(func=main_commit)

    # GitHub backend.
    github = backends.add_parser(
        "github",
        parents=[common],
        help="Mine commits using the GitHub API"
    )

    github.add_argument(
        "--github-token",
        metavar="GITHUB TOKEN",
        default=None,
        help="GitHub API token. Can also be provided "
             "through the GITHUB_TOKEN environment variable"
    )

    github.add_argument(
        "--per-page",
        type=int,
        choices=range(1, 101),
        metavar="[1-100]",
        default=100,
        help="Number of commits per GitHub API page"
    )

    github.set_defaults(func=main_commit)


def configure_analyzer_parser(subparsers):

    network = subparsers.add_parser(
        "analyzer",
        help="Construct and analyze a developer network"
    )

    network.add_argument(
        "commit_json",
        help="Path to the JSON file of mined commits"
    )

    network.add_argument(
        "--track-rename",
        action="store_true",
        help="Merge renamed files to the newest filename"
    )

    network.add_argument(
        "--developer-mapping",
        help=(
            "Python file defining a developer_mapping function, "
            "or a JSON object mapping developer identities to "
            "developer identities or None"
        )
    )

    network.add_argument(
        "--dev-keep-null",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Whether to retain unmapped developers"
    )

    network.add_argument(
        "--component-mapping",
        help=(
            "Python file defining a component_mapping function, "
            "or a JSON object mapping file paths to "
            "component identities or None"
        )
    )

    network.add_argument(
        "--comp-keep-null",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Whether to retain unmapped files"
    )

    network.add_argument(
        "--collaboration",
        choices=["count", "cosine"],
        nargs="+",
        default=[],
        help="Compute developer collaboration"
    )

    network.add_argument(
        "--coupling",
        choices=[
            "organizational",
            "logical",
            "norm-organizational"
        ],
        nargs="+",
        default=[],
        help="Compute component coupling"
    )

    network.set_defaults(func=main_network)

def main(argv: list[str] | None = None):

    if argv is None:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser(
        description="MiSON - MicroService Organisational Network miner",
        prog="mison"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True
    )

    configure_miner_parser(subparsers)
    configure_analyzer_parser(subparsers)

    args = parser.parse_args(argv or ["--help"])

    if args.func is main_network:
        if args.developer_mapping is not None and args.dev_keep_null is None:
            parser.error(
                "--developer-mapping requires either "
                "--dev-keep-null or --no-dev-keep-null"
            )

        if args.component_mapping is not None and args.comp_keep_null is None:
            parser.error(
                "--component-mapping requires either "
                "--comp-keep-null or --no-comp-keep-null"
            )

    args.func(args)


if __name__ == '__main__':
    main()
