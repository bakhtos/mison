from abc import ABC, abstractmethod
from .objects import Developer
from .objects import Commit

__all__ = ["DeveloperFactory", "AuthorFactory", "AuthorNameFactory",
           "AuthorCommitterFactory", "AuthorEmailFactory", "CommitterFactory",
           "CommitterNameFactory", "CommitterEmailFactory"]



class DeveloperFactory(ABC):
    """Class that produces developers from commits."""

    @abstractmethod
    def get_developer(self, commit: Commit) -> Developer | None:
        """Identify the Developer identity assigned to the given Commit.
        Return None if the developer cannot be identified or commit should be ingnored."""
        ...


class AuthorEmailFactory(DeveloperFactory):
    """Developers are identified by author_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.author_email) if commit.author_email is not None else None


class AuthorNameFactory(DeveloperFactory):
    """Developers are identified by author_name."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.author_name) if commit.author_name is not None else None


class CommitterEmailFactory(DeveloperFactory):
    """Developers are identified by committer_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.committer_email) if commit.committer_email is not None else None


class CommitterNameFactory(DeveloperFactory):
    """Developers are identified by committer_name."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.committer_name) if commit.committer_name is not None else None


class AuthorFactory(DeveloperFactory):
    """Developers are identified by author_name and author_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.author_name, commit.author_email)) if not (commit.author_name is None and commit.author_email is None) else None


class CommitterFactory(DeveloperFactory):
    """Developers are identified by committer_name and committer_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.committer_name, commit.committer_email)) if not (commit.committer_name is None and commit.committer_email is None) else None


class AuthorCommitterFactory(DeveloperFactory):
    """Developers are identified by author_name, author_email, committer_name, and committer_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.author_name, commit.author_email,
                          commit.committer_name, commit.committer_email)) if not (commit.author_name is None
                                                                                  and commit.author_email is None
                                                                                  and commit.committer_name is None
                                                                                  and commit.committer_email is None) else None
