from abc import ABC, abstractmethod
from typing import final
from json import JSONEncoder, JSONDecoder

from mison.miner import Commit

__all__ = ["Node", "Developer", "File", "Component", "NodeJSONDecoder",
           "NodeJSONEncoder", "DeveloperFactory", "AuthorFactory", "AuthorNameFactory",
           "AuthorCommitterFactory", "AuthorEmailFactory", "CommitterFactory",
           "CommitterNameFactory", "CommitterEmailFactory"]


class Node(ABC):
    """Abstract class representaing a node in developer-file and developer-component mappings."""

    @classmethod
    @abstractmethod
    def NX_TYPE(cls) -> str:
        """Return a str that must assign as node's 'type' in NetworkX objects."""
        ...

    def __init__(self, identity):
        """Construct a Node from identity.

        :param identity: The unique string representing the node, must be convertible with str() if not a sting itself.
        """
        self._identity: str = str(identity)
        self._aliases: set[str] = set()

    @property
    @final
    def identity(self) -> str:
        """A unique string representing the Node."""
        return self._identity

    @property
    @final
    def aliases(self) -> list[str]:
        """Other identities associated with the Node."""
        return sorted(self._aliases)

    @final
    def add_alias(self, alias):
        """Add another alias associated with this Node."""
        alias = str(alias)
        if alias != self.identity:
            self._aliases.add(alias)

    def absorb(self, other):
        """Add 'other' Node's identity and aliases to own aliases.
        Developers can only absorb Developers; Files can only absorb Files;
        Components can absorb Components and Files.
        """
        if type(self) is not type(other):
            raise TypeError("Cannot absorb nodes of different types")

        aliases = (
                self._aliases
                | other._aliases
                | {other.identity}
        )

        aliases.discard(self.identity)
        self._aliases = aliases


    @final
    def __eq__(self, other):
        return (
            type(self) is type(other)
            and self.identity == other.identity
        )

    @final
    def __lt__(self, other):
        if type(self) is not type(other):
            return NotImplemented

        return self.identity < other.identity

    @final
    def __hash__(self):
        return hash((type(self), self._identity))

    def __str__(self):
        return f"{self.NX_TYPE()}({self._identity})"


class Component(Node):
    """Node representing a software component."""

    @classmethod
    def NX_TYPE(cls) -> str:
        return "Component"

    def absorb(self, other):
        """When a Component absorbs a File, both the identity and all aliases are added to aliases.
        If another Component is absorbed, only its aliases are merged.
        """
        if isinstance(other, File):
            aliases = (
                    self._aliases
                    | other._aliases
                    | {other.identity}
            )
        elif isinstance(other, Component):
            aliases = self._aliases | other._aliases
        else:
            raise TypeError("Cannot absorb nodes of different types")

        self._aliases = aliases


class File(Component):
    """Node representing a file."""

    @classmethod
    def NX_TYPE(cls) -> str:
        return "File"

    absorb = Node.absorb

    def as_component(self) -> Component:
        """Return a Component object with the same identity and aliases consisting of all File's aliases and identity."""
        new_comp = Component(self._identity)
        new_comp.absorb(self)
        return new_comp


class Developer(Node):
    """Node representing a developer."""
    @classmethod
    def NX_TYPE(cls) -> str:
        return "Developer"


class NodeJSONEncoder(JSONEncoder):
    """JSON encoder for Node objects."""

    def default(self, o):
        if isinstance(o, (Developer, File)):
            return {
                "id": o.identity,
                "type": o.NX_TYPE(),
                "aliases": o.aliases
            }
        elif isinstance(o, Component):
            return {
                "id": o.identity,
                "type": o.NX_TYPE(),
                "files": o.aliases
            }
        return super().default(o)


class NodeJSONDecoder(JSONDecoder):
    """JSON decoder for Node objects."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, object_hook=self.object_hook, **kwargs)

    def object_hook(self, obj):
        match obj.get("type"):
            case "dev":
                node = Developer(obj["id"])
                node._aliases = set(obj["aliases"])
                return node

            case "file":
                node = File(obj["id"])
                node._aliases = set(obj["aliases"])
                return node

            case "component":
                node = Component(obj["id"])
                node._aliases = set(obj["files"])
                return node

            case _:
                return obj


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
