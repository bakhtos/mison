import json

import mison.networks
## Load already mined commits (requires CommitJSONDecoder)
from mison.miner import CommitJSONDecoder
with open("eshop_commits.json", 'r') as f:
    data = json.load(f, cls=CommitJSONDecoder)


## Make the Dev to File network
from mison.networks import DevFileMapping
from mison.networks.factories import Developer
file_network = DevFileMapping(data)


## Map developers
with open("eshop_email_map.json", 'r') as f:
    email_map = json.load(f)

developer_map = {Developer(K): Developer(V) for K,V in email_map.items()}

file_network.map_developers(developer_map, keep_null=True)


## Traces the renaming of files across commits (WARNING: experimental, can cause an infinite loop)
file_network.map_renamed_files()


from mison.networks.factories import Component
def eshop_component_mapping(filename):
    if filename is None:
        return None

    try:
        paths = str(filename).split("/")
        if paths[2] == 'Services' or paths[2] == 'Microservices':
            return Component(paths[3])
        return None
    except IndexError:
        return None


component_network = file_network.apply_component_mapping(eshop_component_mapping, keep_null=False)


## Compute developer collaboration on file level (can also be done on components)
from mison.networks.collaboration import CountCollaboration, CosineCollaboration

# Count collaboration (Li et al.)
count_collaboration = CountCollaboration(component_network)
count_collaboration.to_json("eshop_comp_collab_count.json")

# Cosine similarity (Jermakovich et al.)
cosine_collaboration = CosineCollaboration(component_network)
cosine_collaboration.to_json("eshop_comp_collab_cosine.json")


## Compute component coupling
from mison.networks.coupling import LogicalCoupling, OrganizationalCoupling, NormalizedOrganizationalCoupling

logical_coupling =  LogicalCoupling(component_network)
logical_coupling.to_json("eshop_comp_coupling_logical.json")
org_coupling = OrganizationalCoupling(component_network)
org_coupling.to_json("eshop_comp_coupling_organizatonal.json")

norm_org_coupling = NormalizedOrganizationalCoupling(org_coupling)
# Alternative:
# norm_org_coupling = org_coupling.normalize()
norm_org_coupling.to_json("eshop_comp_coupling_organizatonal_norm.json")

avg_logical = logical_coupling.average_coupling
with open("eshop_comp_coupling_logical_avg.json", "w") as f:
    json.dump(
        [
            {
                "component": component,
                "average_coupling": weight
            }
            for component, weight in avg_logical.items()
        ],
        f,
        cls=mison.networks.NodeJSONEncoder,
        indent=4
    )


avg_org = org_coupling.average_coupling
with open("eshop_comp_coupling_org_avg.json", "w") as f:
    json.dump(
        [
            {
                "component": component,
                "average_coupling": weight
            }
            for component, weight in avg_org.items()
        ],
        f,
        cls=mison.networks.NodeJSONEncoder,
        indent=4
    )


avg_org_norm = norm_org_coupling.average_coupling
with open("eshop_comp_coupling_org_norm_avg.json", "w") as f:
    json.dump(
        [
            {
                "component": component,
                "average_coupling": weight
            }
            for component, weight in avg_org_norm.items()
        ],
        f,
        cls=mison.networks.NodeJSONEncoder,
        indent=4
    )





