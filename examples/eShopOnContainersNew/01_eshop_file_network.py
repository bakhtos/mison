import json
from mison.objects.json import CommitJSONDecoder

## Load already mined commits (requires CommitJSONDecoder)
with open("eshop_commits.json", 'r') as f:
    data = json.load(f, cls=CommitJSONDecoder)


## Make the Dev to File network
from mison.networks import DevFileMapping
file_network = DevFileMapping(data)


## Map developers
from mison.objects import Developer
with open("eshop_email_map.json", 'r') as f:
    email_map = json.load(f)

developer_map = {Developer(K): Developer(V) for K,V in email_map.items()}
file_network.map_developers(developer_map, keep_null=True)


## Traces the renaming of files across commits (WARNING: experimental, can cause an infinite loop)
file_network.map_renamed_files()


## Compute developer collaboration on file level (can also be done on components)
from mison.networks.collaboration import CountCollaboration, CosineCollaboration


# Count collaboration (Li et al.)
count_collaboration_files = CountCollaboration(file_network)
count_collaboration_files.to_json("eshop_file_collab_count.json")
count_collaboration_files.to_csv("eshop_file_collab_count.csv")


# Cosine similarity (Jermakovich et al.)
cosine_collaboration_files = CosineCollaboration(file_network)
cosine_collaboration_files.to_json("eshop_file_collab_cosine.json")
cosine_collaboration_files.to_csv("eshop_file_collab_cosine.csv")



