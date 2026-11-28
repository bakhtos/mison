# Mine commits corresponding to v3.0.0 of eShopOnContainers
from mison.miner import PydrillerMiner
from mison.objects.json import CommitJSONEncoder
import json

miner = PydrillerMiner(repo="https://github.com/M3SOulu/ECSA2024-eShopOnContainers")
data = miner.mine_commits()
with open("eshop_commits.json", 'w') as f:
    json.dump(data, f, cls=CommitJSONEncoder, indent=4)

# CLI equivalent:
# mison commit --backend pydriller --repo https://github.com/M3SOulu/ECSA2024-eShopOnContainers
# --commit_json eshop_commits.json

