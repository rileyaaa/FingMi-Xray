"""Serialize the pinned synthetic shares for the actual TV draft contract."""
import base64
import json
from pathlib import Path

with Path("native-bridge/bridge/testdata/shares.json").open(encoding="utf-8") as fixture:
    cases=json.load(fixture)
seen=set()
for index, case in enumerate(cases, 1):
    if case["id"] in seen:
        raise ValueError("duplicate synthetic fixture")
    seen.add(case["id"])
    print(f"case-{index}", base64.b64encode(case["link"].encode("utf-8")).decode("ascii"), sep="\t")
