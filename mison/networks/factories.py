from abc import ABC, abstractmethod
from typing import final
from json import JSONEncoder, JSONDecoder

from mison.miner import Commit

__all__ = ["Node", "Developer", "File", "Component", "NodeJSONDecoder",
           "NodeJSONEncoder", "DeveloperFactory", "AuthorFactory", "AuthorNameFactory",
           "AuthorCommitterFactory", "AuthorEmailFactory", "CommitterFactory",
           "CommitterNameFactory", "CommitterEmailFactory"]


class Node(ABC):

    @classmethod
    @abstractmethod
    def NX_TYPE(cls) -> str:
        ...

    def __init__(self, identity):
        self._identity: str = str(identity)
        self._aliases: set[str] = set()

    @property
    @final
    def identity(self) -> str:
        return self._identity

    @property
    @final
    def aliases(self) -> list[str]:
        return sorted(self._aliases)

    @final
    def add_alias(self, alias):
        alias = str(alias)
        if alias != self.identity:
            self._aliases.add(alias)

    def absorb(self, other):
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


class Component(Node):

    @classmethod
    def NX_TYPE(cls) -> str:
        return "component"

    def absorb(self, other):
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

    @classmethod
    def NX_TYPE(cls) -> str:
        return "file"

    absorb = Node.absorb

    def as_component(self) -> Component:
        new_comp = Component(self._identity)
        new_comp.absorb(self)
        return new_comp


class Developer(Node):
    @classmethod
    def NX_TYPE(cls) -> str:
        return "dev"


class NodeJSONEncoder(JSONEncoder):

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

    @abstractmethod
    def get_developer(self, commit: Commit) -> Developer:
        ...


class AuthorEmailFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.author_email)


class AuthorNameFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.author_name)


class CommitterEmailFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.committer_email)


class CommitterNameFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer(commit.committer_name)


class AuthorFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.author_name, commit.author_email))


class CommitterFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.committer_name, commit.committer_email))


class AuthorCommitterFactory(DeveloperFactory):
    def get_developer(self, commit: Commit) -> Developer:
        return Developer((commit.author_name, commit.author_email,
                          commit.committer_name, commit.committer_email))
