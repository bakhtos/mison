import copy

from mison.miner import Commit

from collections.abc import Mapping
from typing import Callable, Iterable, final
from abc import ABC, abstractmethod

import networkx as nx
from pydriller import ModificationType

__all__ = ['DevComponentMapping', 'DevFileMapping']



class Node(ABC):

    @classmethod
    @abstractmethod
    def NX_TYPE(cls) -> str:
        ...

    def __init__(self, identity):
        self._identity = identity
        self._aliases = set()

    @property
    @final
    def identity(self):
        return self._identity

    @property
    @final
    def aliases(self):
        return sorted(self._aliases)

    @final
    def add_alias(self, alias):
        if alias != self.identity and alias not in self._aliases:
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
    def __hash__(self):
        return hash((type(self), self._identity))


class Component(Node):

    @classmethod
    def NX_TYPE(cls):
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
    absorb = Node.absorb

    def as_component(self) -> Component:
        new_comp = Component(self._identity)
        new_comp.absorb(self)
        return new_comp


class Developer(Node):
    @classmethod
    def NX_TYPE(cls):
        return "dev"


class DevMappingABC(ABC):

    def __init__(self):
        self._network = nx.Graph()
        self._nodes: dict[Node, Node] = {}

    def _canonical_node(self, node: Node) -> Node:
        canonical = self._nodes.get(node)
        if canonical is not None:
            canonical.absorb(node)
            return canonical
        self._nodes[node] = node
        return node

    @property
    def nodes(self) -> set[Node]:
        return {
            node for node in self._nodes.values()
        }

    def add_node(self, node: Node):
        node = self._canonical_node(node)
        self._network.add_node(node, type=node.NX_TYPE())

    def remove_node(self, node: Node):
        self._network.remove_node(node)
        self._nodes.pop(node, None)

    @property
    def devs(self) -> set[Developer]:
        return {
            node for node in self._nodes.values()
            if isinstance(node, Developer)
        }

    def add_dev(self, dev: Developer):
        self.add_node(dev)

    def remove_dev(self, dev: Developer):
        self.remove_node(dev)

    @property
    def components(self) -> set[Component]:
        return {
            node for node in self._nodes.values()
            if isinstance(node, Component)
        }

    def add_component(self, component: Component):
        self.add_node(component)

    def remove_component(self, component: Component):
        self.remove_node(component)

    def _map_nodes(
            self,
            node_mapping: Mapping[Node, Node | None],
            keep_null: bool = True,
    ):
        replacements = {}
        removals = set()

        for old_node, new_node in node_mapping.items():
            if new_node is None:
                if not keep_null:
                    removals.add(old_node)
                continue

            if not (type(old_node) is type(new_node)
                    or (isinstance(old_node, File) and type(new_node) is Component)):
                raise TypeError("Cannot map nodes of incompatible types")

            if old_node == new_node:
                canonical = self._nodes.get(old_node)
                if canonical is not None:
                    canonical.absorb(new_node)
            else:
                replacements[old_node] = new_node

        # Resolve canonical source objects before removing anything.
        canonical_sources = {
            old_node: self._nodes.get(old_node, old_node)
            for old_node in replacements
        }

        # Resolve canonical destinations before removing anything.
        canonical_destinations = {
            old_node: self._canonical_node(new_node)
            for old_node, new_node in replacements.items()
        }

        # Snapshot source edges.
        original_edges = {
            old_node: [
                (neighbor, list(data["commits"]))
                for neighbor, data in self._network.edges(
                    canonical_sources[old_node], data=True
                )
            ]
            for old_node in replacements
            if canonical_sources[old_node] in self._network
        }

        # Remove nodes mapped to None.
        for node in removals:
            canonical = self._nodes.get(node)
            if canonical is not None:
                if canonical in self._network:
                    self._network.remove_node(canonical)
                self._nodes.pop(canonical, None)

        # Remove nodes being replaced.
        for source in canonical_sources.values():
            if source in self._network:
                self._network.remove_node(source)

            self._nodes.pop(source, None)

        # Merge aliases and transfer edges.
        for old_node, destination in canonical_destinations.items():
            source = canonical_sources[old_node]

            destination.absorb(source)

            self._network.add_node(destination, type=destination.NX_TYPE())

            for neighbor, commits in original_edges.get(old_node, []):
                if self._network.has_edge(destination, neighbor):
                    self._network[destination][neighbor]["commits"].extend(commits)
                else:
                    self._network.add_edge(
                        destination,
                        neighbor,
                        commits=commits,
                    )

    def map_developers(self, developer_mapping: Mapping[Developer,Developer|None] | Callable[[Developer],Developer|None],
                       keep_null: bool = True) -> None:
        """
        Remap developers in a DevComponentMapping.

        This function updates the DevComponentMapping by replacing developers
        according to the provided `developer_mapping`. Each occurrence of an old developer
        is replaced with a new developer, while preserving and reconnecting the links accordingly.

        If multiple developers are mapped to the same new developer, their links to components
        are merged under the new developer.

        ### Developer Mapping Options:
        - **Dictionary (`dict[old_dev, new_dev]`)**: Maps specific developers to new ones.
        - **Function (`Callable[[old_dev], new_dev]`)**: A function that takes a developer and returns the
          new developer.

        If the mapping returns the same developer, it remains unchanged.
        If the mapping returns None, the behavior is controlled by keep_null: if True, the developer is kept unchanged,
        if False - the developer is removed.

        :param developer_mapping: A dictionary or function mapping old developers to new ones.
        :param keep_null: Whether to retain developer mapped to None
        """

        if callable(developer_mapping):
            get_new_dev = developer_mapping
        elif isinstance(developer_mapping, Mapping):
            get_new_dev = lambda dev: developer_mapping.get(
                dev, dev if keep_null else None
            )

        else:
            raise ValueError(
                "developer_mapping must be a Mapping or Callable"
            )

        node_mapping = {}

        for dev in self.devs:
            new_dev = get_new_dev(dev)

            if new_dev is not None and not isinstance(new_dev, Developer):
                raise TypeError(
                    "Developer mapping must return Developer or None"
                )

            node_mapping[dev] = new_dev

        self._map_nodes(node_mapping, keep_null=keep_null)


class DevComponentMapping(DevMappingABC):

    def __init__(self):
        super().__init__()

    def map_components(self, component_mapping: Mapping[Component,Component|None] | Callable[[Component],Component|None],
                       keep_null: bool = True) -> None:
        """
        Remap components in a DevComponentMapping.

        This function updates the DevComponentMapping by replacing components
        according to the provided `component_mapping`. Each occurrence of an old component
        is replaced with a new component, while preserving and reconnecting the links accordingly.

        If multiple components are mapped to the same new component, their links to developers
        are merged under the new component.

        ### Component Mapping Options:
        - **Dictionary (`dict[old_comp, new_comp]`)**: Maps specific components to new ones.
        - **Function (`Callable[[old_comp], new_comp]`)**: A function that takes a component and returns the
          new component.

        If the mapping returns the same component, it remains unchanged.
        If the mapping returns None, the behavior is controlled by keep_null: if True, the component is kept unchanged,
        if False - the component is removed.

        :param component_mapping: A dictionary or function mapping old components to new ones.
        :param keep_null: Whether to retain components mapped to None
        """

        if callable(component_mapping):
            get_new_comp = component_mapping
        elif isinstance(component_mapping, Mapping):
            get_new_comp = lambda comp: component_mapping.get(
                comp, comp if keep_null else None
            )

        else:
            raise ValueError(
                "component_mapping must be a Mapping or Callable"
            )

        node_mapping = {}

        for comp in self.components:
            new_comp = get_new_comp(comp)

            if new_comp is not None and not isinstance(new_comp, Component):
                raise TypeError(
                    "Component mapping must return Component or None"
                )

            node_mapping[comp] = new_comp

        self._map_nodes(node_mapping, keep_null=keep_null)


class DevFileMapping(DevMappingABC):

    def __init__(self, *commits: Commit | Iterable[Commit]):
        """
        Construct a mapping of developers committing to files.

        This function generates a NetworkX graph (`DevFileMapping`) that represents the relationship between
        developers and the files they have modified. The resulting graph consists of two types of nodes:

        - **Developers** (`type="dev"`)
        - **Files** (`type="file"`)

        Edges between developers and files indicate that a developer has modified a particular file in at least
        one commit. Each edge includes a `"commits"` attribute, which is a list of `mison.miner.Commit` objects
        representing the commits where the developer changed the file.

        ### Graph Properties:
        - **Nodes**: Each node has a `"type"` attribute set to either `"dev"` (developer) or `"component"` (file).
        - **Edges**: An edge exists between a developer and a file if the developer has modified that file.
          The `"commits"` attribute on the edge contains the list of related commits.

        :param commits: An Iterable, list of positional argument or a single instance of mison.miner.Commit objects
        """
        super().__init__()

        self._commits_locked = False
        self._files_chained = False
        if len(commits) > 0:
            self.add_commits(*commits)

    def add_commits(self, *commits):
        if self._commits_locked:
            raise ValueError("Commits are locked, cannot add more commits!")
        # If only one argument is passed
        if len(commits) == 1:
            obj = commits[0]
            if isinstance(obj, Iterable) and not isinstance(obj, (str, bytes)):
                # Single iterable provided (but not a string or bytes)
                for item in obj:
                    self.add_commit(item)
            elif isinstance(obj, Commit):
                # Single non-iterable object
                self.add_commit(obj)
        else:
            # Multiple positional arguments provided
            for obj in commits:
                self.add_commit(obj)

    def add_commit(self, commit: Commit):
        if self._commits_locked:
            raise ValueError("Commits are locked, cannot add more commits!")
        dev = self._canonical_node(Developer(commit.author_email))
        self._network.add_node(dev, type=dev.NX_TYPE())
        for file in commit.modified_files:
            file = self._canonical_node(File(file.path))
            self._network.add_node(file, type=file.NX_TYPE())
            if self._network.has_edge(dev, file):
                self._network[dev][file]['commits'] += [commit]
            else:
                self._network.add_edge(dev, file, commits=[commit])

    def add_node(self, node: Node):
        if not isinstance(node, (Developer, File)):
            raise TypeError(
                "DevFileMapping only accepts Developer and File nodes"
            )
        super().add_node(node)

    @property
    def files(self) -> set[File]:
        return {
            node for node in self._nodes.values()
            if isinstance(node, File)
        }

    def add_file(self, file: File):
        self.add_node(file)

    def remove_file(self, file: File):
        self.remove_node(file)

    def map_renamed_files(self):
        """
        Map renamed files in a `DevFileMapping` graph to their latest filenames.

        This function updates a `DevFileMapping` graph by tracking file renames across commits and
        ensuring that all references to old filenames are mapped to their latest version.

        ### How It Works:
        - Resolve each file's latest name by scanning the commit history for file renames
            (`ModificationType.RENAME`) and records rename chains.
        - Updates the graph:
          - If an old filename has a newer version, it is **replaced** with the latest filename.
          - Merge edges from the old file node to the new file node while preserving commit data.
          - Store the list of old filenames as the aliases of the latest filename.

        ### Graph Updates:
        - **Nodes**: Old filenames are removed, and their data is merged into the latest filename node.
        - **Edges**: Developers previously linked to an old filename are reconnected to the latest filename.
        """
        if self._files_chained:
            raise ValueError("Renamed files have already been mapped!")
        file_to_chain = dict()
        commits = set()
        for _, _, data in self._network.edges.data(data="commits"):
            commits.update(data)
        commits = sorted(commits, key=lambda x: x.commit_date)
        for commit in commits:
            for modified_file in commit.modified_files:
                if modified_file.modification_type == ModificationType.RENAME:
                    old = File(modified_file.old_path)
                    new = File(modified_file.new_path)

                    if old in file_to_chain:
                        # Continue an existing chain
                        chain = file_to_chain[old]
                        chain.append(new)

                        # Update the mapping for the new file
                        file_to_chain[new] = chain
                    else:
                        # Start a new chain
                        chain = [old, new]
                        file_to_chain[new] = chain
                        file_to_chain[old] = chain  # Reference old name too
        # Construct pairwise mappings to final filenames.
        node_mapping = {}
        processed_chains = set()

        for chain in file_to_chain.values():
            chain_id = id(chain)
            if chain_id in processed_chains:
                continue
            processed_chains.add(chain_id)

            newest_file = chain[-1]

            for old_file in chain[:-1]:
                node_mapping[old_file] = newest_file

        self._map_nodes(node_mapping)
        self._commits_locked = True
        if len(file_to_chain) != 0:
            self._files_chained = True

    def map_files(self, file_mapping: Mapping[File, File | None] | Callable[[File], File | None],
                       keep_null: bool = True) -> None:
        """
        Remap files in a DevFileMapping.

        This function updates the DevFileMapping by replacing files
        according to the provided `file_mapping`. Each occurrence of an old file
        is replaced with a new file, while preserving and reconnecting the links accordingly.

        If multiple files are mapped to the same new file, their links to developers
        are merged under the new file.

        ### File Mapping Options:
        - **Dictionary (`dict[old_file, new_file]`)**: Maps specific files to new ones.
        - **Function (`Callable[[old_file], new_file]`)**: A function that takes a file and returns the new file.

        If the mapping returns the same file, it remains unchanged.
        If the mapping returns None, the behavior is controlled by keep_null: if True, the file is kept unchanged,
        if False - the file is removed.

        :param file_mapping: A dictionary or function mapping old files to new ones.
        :param keep_null: Whether to retain files mapped to None
        """

        if callable(file_mapping):
            get_new_file = file_mapping
        elif isinstance(file_mapping, Mapping):
            get_new_file = lambda file: file_mapping.get(
                file, file if keep_null else None
            )

        else:
            raise ValueError(
                "file_mapping must be a Mapping or Callable"
            )

        node_mapping = {}

        for file in self.files:
            new_file = get_new_file(file)

            if new_file is not None and not isinstance(new_file, File):
                raise TypeError(
                    "File mapping must return File or None"
                )

            node_mapping[file] = new_file

        self._map_nodes(node_mapping, keep_null=keep_null)
        self._commits_locked = True


    def create_component_mapping(self, component_mapping: Mapping[File,Component|None] | Callable[[File],Component|None],
                                keep_null: bool = True) -> DevComponentMapping:

        network = DevComponentMapping()
        network._network, network._nodes = copy.deepcopy(
            (self._network, self._nodes)
        )

        if callable(component_mapping):
            get_new_comp = component_mapping
        elif isinstance(component_mapping, Mapping):
            get_new_comp = lambda comp: component_mapping.get(
                comp, comp if keep_null else None
            )

        else:
            raise ValueError(
                "component_mapping must be a Mapping or Callable"
            )

        node_mapping = {}

        for file in self.files:
            new_comp = get_new_comp(file)
            if new_comp is not None and not isinstance(new_comp, Component):
                raise TypeError(
                    "Component mapping must return Component or None"
                )

            if isinstance(new_comp, File):
                new_comp = new_comp.as_component()

            elif new_comp is None and keep_null:
                new_comp = file.as_component()

            node_mapping[file] = new_comp

        network._map_nodes(node_mapping, keep_null=False)
        return network
