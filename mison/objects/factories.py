from abc import ABC, abstractmethod
from .objects import Developer
from .objects import Commit

__all__ = ["DeveloperFactory", "AuthorFactory", "AuthorNameFactory",
           "AuthorCommitterFactory", "AuthorEmailFactory", "CommitterFactory",
           "CommitterNameFactory", "CommitterEmailFactory"]



class DeveloperFactory(ABC):
    """Class that produces developers from commits."""

    @abstractmethod
    def get_developer(self, commit: Commit) -> Developer:
        """Identify the Developer identity assigned to the given Commit."""
        ...


class AuthorEmailFactory(DeveloperFactory):
    """Developers are identified by author_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.author_email)


class AuthorNameFactory(DeveloperFactory):
    """Developers are identified by author_name."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.author_name)


class CommitterEmailFactory(DeveloperFactory):
    """Developers are identified by committer_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.committer_email)


class CommitterNameFactory(DeveloperFactory):
    """Developers are identified by committer_name."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.committer_name)


class AuthorFactory(DeveloperFactory):
    """Developers are identified by author_name and author_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.author_name, commit.author_email))


class CommitterFactory(DeveloperFactory):
    """Developers are identified by committer_name and committer_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.committer_name, commit.committer_email))


class AuthorCommitterFactory(DeveloperFactory):
    """Developers are identified by author_name, author_email, committer_name, and committer_email."""
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.author_name, commit.author_email,
                          commit.committer_name, commit.committer_email))
