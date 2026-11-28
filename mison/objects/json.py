from datetime import datetime
from json import JSONEncoder, JSONDecoder

from pydriller import ModificationType

from .objects import Developer, File, Component, Commit, ModifiedFile


class NodeJSONEncoder(JSONEncoder):
    """JSON encoder for Node objects."""

    def default(self, o):
        if isinstance(o, (Developer, File)):
            return {
                "identity": o.identity,
                "type": o.NODE_TYPE,
                "aliases": o.aliases
            }
        elif isinstance(o, Component):
            return {
                "identity": o.identity,
                "type": o.NODE_TYPE,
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
                node = Developer(obj["identity"])
                node._aliases = set(obj["aliases"])
                return node

            case "file":
                node = File(obj["identity"])
                node._aliases = set(obj["aliases"])
                return node

            case "component":
                node = Component(obj["identity"])
                node._aliases = set(obj["files"])
                return node

            case _:
                return obj


class CommitJSONEncoder(JSONEncoder):
    def default(self, o):
        if isinstance(o, Commit):
            d = {k: v for k, v in o.__dict__.items() if k != "modified_files"}
            d["modified_files"] = [obj.__dict__ for obj in o.__dict__["modified_files"]]
            return d
        elif isinstance(o, datetime):
            return o.isoformat()
        elif isinstance(o, ModificationType):
            match o:
                case ModificationType.ADD:
                    return "add"
                case ModificationType.DELETE:
                    return "delete"
                case ModificationType.RENAME:
                    return "rename"
                case ModificationType.COPY:
                    return "copy"
                case ModificationType.MODIFY:
                    return "modify"
                case ModificationType.UNKNOWN:
                    return "unknown"
        elif isinstance(o, set):
            return list(o)
        else:
            return super().default(o)


class CommitJSONDecoder(JSONDecoder):
    def __init__(self, *args, **kwargs):
        super().__init__(object_hook=self.object_hook, *args, **kwargs)

    def object_hook(self, obj):
        if isinstance(obj, dict):
            if "new_path" in obj:
                match obj["modification_type"]:
                    case "add":
                        obj["modification_type"] = ModificationType.ADD
                    case "delete":
                        obj["modification_type"] = ModificationType.DELETE
                    case "copy":
                        obj["modification_type"] = ModificationType.COPY
                    case "rename":
                        obj["modification_type"] = ModificationType.RENAME
                    case "modify":
                        obj["modification_type"] = ModificationType.MODIFY
                    case "unknown":
                        obj["modification_type"] = ModificationType.UNKNOWN
                return ModifiedFile(**obj)
            elif "sha" in obj and "author_email" in obj:
                obj["commit_date"] = datetime.fromisoformat(obj["commit_date"])
                modified_files = [self.object_hook(item) for item in obj["modified_files"]]
                obj["modified_files"] = modified_files
                return Commit(**obj)
            else:
                return {key: self.object_hook(value) for key, value in obj.items()}
        elif isinstance(obj, list):
            return [self.object_hook(item) for item in obj]
        return obj
