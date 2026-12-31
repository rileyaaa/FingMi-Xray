#!/usr/bin/env python3
"""Exact three-generation alias fixture and real current immutable selection policy."""
from pathlib import Path
import base64,json,re,subprocess,tempfile
ROOT=Path(__file__).resolve().parents[2]
fixture=json.loads((ROOT/"tv/history/live-rule-catalog.json").read_text())
assert set(fixture["sources"])=={"563","590","593"}
assert all(s["names"]==300 for s in fixture["sources"].values())
assert len(fixture["aliases"])==len(set(fixture["aliases"]))==300
source=ROOT/"tv/overrides/tv-extension/src/main/java/com/fingmi593/policy"
current={name for row in re.findall(r'station\("([^"\n]+)"', (source/"BuiltInStations.java").read_text()) for name in row.split("|")}
assert current==set(fixture["aliases"]),"Historical catalog changed without explicit parity review"
with tempfile.TemporaryDirectory(prefix="tv598-rules-history-") as temp:
    work=Path(temp);harness=work/"LiveRulesHistoryContract.java"
    harness.write_text((ROOT/"scripts/tv598/LiveRulesHistoryContract.java.in").read_text())
    subprocess.run(["javac","--release","17","-encoding","UTF-8","-d",str(work),str(source/"ChannelRules.java"),str(source/"BuiltInStations.java"),str(harness)],check=True)
    payload="".join(base64.b64encode(s.encode()).decode()+"\n" for s in fixture["aliases"])
    subprocess.run(["java","-cp",str(work),"com.fingmi593.policy.LiveRulesHistoryContract"],input=payload,text=True,check=True)
