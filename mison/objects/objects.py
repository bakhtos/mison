from abc import ABC
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property
from typing import final, List

from pydriller import ModificationType


class Node(ABC):
    """Abstract class representaing a node in developer-file and developer-component mappings."""

    @cached_property
    def NODE_TYPE(self):
        return type(self).__name__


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
        return f"{self.NODE_TYPE}({self._identity})"


class Component(Node):
    """Node representing a software component."""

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

    absorb = Node.absorb

    def as_component(self) -> Component:
        """Return a Component object with the same identity and aliases consisting of all File's aliases and identity."""
        new_comp = Component(self._identity)
        new_comp.absorb(self)
        return new_comp


class Developer(Node):
    """Node representing a developer."""


@dataclass
class ModifiedFile:
    new_path: str
    old_path: str
    modification_type: ModificationType
    additions: int = 0
    deletions: int = 0
    path: str = None

    def __post_init__(self):
        if self.path is None:
            if self.modification_type == ModificationType.DELETE:
                self.path = self.old_path
            else:
                self.path = self.new_path
        if self.modification_type != ModificationType.RENAME:
            self.old_path = None
            self.new_path = None


@dataclass
class Commit:
    sha: str
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str
    commit_date: datetime
    modified_files: List[ModifiedFile]

    def __hash__(self):
        return hash(self.sha)
