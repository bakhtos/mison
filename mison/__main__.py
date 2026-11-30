from .miner import GitMiner, GithubMiner, PydrillerMiner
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
            raise ValueError("--developer_mapping must be a .py or .json file")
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
            raise ValueError("--component_mapping must be a .py or .json file")
    G = DevFileMapping(data)
    savefile = Path(args.commit_json).with_suffix("")
    if args.rename_mapping:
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
        if "norm_organizational" in args.coupling:
            D = D.normalize()
            D.to_json(f"{savefile}_coupling_organizational_norm.json")
    elif "norm_organizational" in args.coupling:
        D = NormalizedOrganizationalCoupling(G)
        D.to_json(f"{savefile}_coupling_organizational_norm.json")
    if "logical" in args.coupling:
        D = LogicalCoupling(G)
        D.to_json(f"{savefile}_coupling_logical.json")


def main():

    if len(sys.argv) == 1:
            sys.argv.append('-h')

    # Main parser
    parser = argparse.ArgumentParser(description='MiSON - MicroService Organisational Network miner',
                                     prog="MiSON")

    # Common commit parameters
    commit = argparse.ArgumentParser(description='Mine commits of a repository with PyDriller', add_help=False)
    commit.add_argument('--repo', type=str, required=True, help='Path to the repository (local path or URL)')
    commit.add_argument('--backend', choices=['git', 'pydriller', 'github'], required=True, help='Available backends for commit mining')
    commit.add_argument('--out', type=str, required=True,
                            help='Output path for the JSON file of mined commits')

    # Parameters for git miner
    git = commit.add_argument_group('Git backend parameters', 'Parameters for mining commits with GitPython backend')
    git.add_argument('--start_commit', required=False, type=str,
                     help="Start traversing history from this commit towards its parents recursively")
    git.add_argument('--skip_merge_commits', action='store_true',
                     help="If set, git miner will ignore merge commits (commits with more than 1 parent)")

    # Filters for PyDriller
    pydriller = commit.add_argument_group('PyDriller backend parameters', 'Parameters for mining commits with PyDriller backend')
    # FROM
    pydriller.add_argument('--since', required=False, type=datetime.datetime.fromisoformat,
                        help='Only commits after this date (ISO format) will be analyzed (converted to datetime object)')
    pydriller.add_argument('--from_commit', required=False, type=str,
                        help='Only commits after this commit hash will be analyzed')
    pydriller.add_argument('--from_tag', required=False, type=str, help='Only commits after this commit tag will be analyzed')
    # TO
    pydriller.add_argument('--to', required=False, type=datetime.datetime.fromisoformat,
                      help='Only commits up to this date (ISO format) will be analyzed (converted to datetime object)')
    pydriller.add_argument('--to_commit', required=False, type=str, help='Only commits up to this commit hash will be analyzed')
    pydriller.add_argument('--to_tag', required=False, type=str, help='Only commits up to this commit tag will be analyzed')
    # Filters
    pydriller.add_argument('--order', required=False, choices=['date-order', 'author-date-order', 'topo-order', 'reverse'])
    pydriller.add_argument('--only_in_branch', required=False, type=str,
                           help='Only analyses commits that belong to this branch')
    pydriller.add_argument('--only_no_merge', required=False, action='store_true',
                           help='Only analyses commits that are not merge commits')
    pydriller.add_argument('--only_authors', required=False, nargs='*',
                           help='Only analyses commits that are made by these authors')
    pydriller.add_argument('--only_commits', required=False, nargs='*', help='Only these commits will be analyzed')
    pydriller.add_argument('--only_releases', required=False, action='store_true',
                           help='Only commits that are tagged (“release” is a term of GitHub, does not actually exist in Git)')
    pydriller.add_argument('--filepath', required=False, type=str,
                           help='Only commits that modified this file will be analyzed')
    pydriller.add_argument('--only_modifications_with_file_types', required=False, nargs='*',
                           help='Only analyses commits in which at least one modification was done in that file type')

    # Parameters for GitHub API
    github = commit.add_argument_group('GitHub backend parameters', 'Parameters for mining commits with GitHub backend')
    github.add_argument('--github_token', default=None, required=False, help='GitHub API token for mining data.'
                                                                             'Can also be provided as env. GITHUB_TOKEN')
    github.add_argument('--per_page', type=int, default=100, help='How many commits per page request from GitHub API')

    # Network parameters
    network = argparse.ArgumentParser(description='Construct a developer network from a commit table', add_help=False)
    network.add_argument('commit_json', type=str, help='Path to the JSON file of mined commits')
    network.add_argument('--rename_mapping', action='store_true', help='If set, merge renamed files to the newest file name')
    network.add_argument('--developer_mapping', type=str, required=False,
                        help='File to import developer mapping from. Can be a .py file which defines '
                             "a top-level function 'developer_mapping'"
                             "or a .json file with a dictionary whose keys and values are passed to Developer() constructor")
    network.add_argument('--component_mapping', type=str, required=False,
                         help='File to import component mapping from. Can be a .py file which defines '
                              "a top-level function 'component_mapping'"
                              "or a .json file with a dictionary whose keys are passed to File() constructor and values to Component() constructor")
    network.add_argument('--collaboration', choices=['count', 'cosine'], nargs='+', default=[], required=False, help='Compute the developer collaboration')
    network.add_argument('--coupling', choices=['organizational', 'logical', 'norm_organizational'], nargs='+', default=[], required=False, help='Compute the component coupling')
    network.add_argument(
        "--dev_keep_null",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Whether to retain unmapped developers"
    )

    network.add_argument(
        "--comp_keep_null",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Whether to retain unmapped files"
    )

    # Sub-commands for main
    subparsers = parser.add_subparsers(required=True)

    # Commit command
    commit_sub = subparsers.add_parser('miner', parents=[commit], help='Mine commits of a repository',
                                       conflict_handler='resolve')
    commit_sub.set_defaults(func=main_commit)

    # Network command
    network_sub = subparsers.add_parser('analyzer', parents=[network],
                                        help='Construct a developer network from a commit file and analyze it for collaboration/coupling',
                                        conflict_handler='resolve')
    network_sub.set_defaults(func=main_network)

    # Parse the arguments
    args = parser.parse_args()

    if args.func is main_network:
        if args.developer_mapping is not None and args.dev_keep_null is None:
            parser.error(
                "--developer_mapping requires either "
                "--dev_keep_null or --no-dev_keep_null"
            )

        if args.component_mapping is not None and args.comp_keep_null is None:
            parser.error(
                "--component_mapping requires either "
                "--comp_keep_null or --no-comp_keep_null"
            )

    args.func(args)


if __name__ == '__main__':
    main()
