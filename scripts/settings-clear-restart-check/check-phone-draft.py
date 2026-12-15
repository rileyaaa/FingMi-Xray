# SPDX-License-Identifier: GPL-3.0-only
"""Offline TV phone drafts; not a test of a network, handset or pairing."""
import ast
from pathlib import Path
import os
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
tv = root / "app/src/leanback/java/com/fingmi593/tv"
policy = root / "tv-extension/src/main/java/com/fingmi593/policy"
editor = here.parent / "settings-trust-save-check"

# Borrow only the framework stubs. Do not run the separate live-source suite.
tree = ast.parse((here / "check-live-rules.py").read_text(encoding="utf-8"))
mapping, = [node.value for node in tree.body if isinstance(node, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "stubs" for t in node.targets)]

with tempfile.TemporaryDirectory(prefix="tv-phone-draft-") as scratch:
    work = Path(scratch)
    for name, stub in ast.literal_eval(mapping).items():
        package, _, cls = name.rpartition(".")
        (work / (cls + ".java")).write_text(f"package {package};\n{stub}\n", encoding="utf-8")
    subprocess.run([sys.executable, "-I", editor / "extract-methods.py", root,
                    work / "EditorProjection.java"], check=True)
    # Reuse real rollback/key paths with disposable in-memory Android services.
    witness = (here / "RestartWitness.java").read_text(encoding="utf-8")
    head, _ = witness.split("        switch (scenario) {")
    (work / "RestartWitness.java").write_text(head + """
        PhoneDraftWitness.run(store, owned.getFileName().toString(), scenario,
                () -> p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED)));
        check(p.outcomes.isEmpty(), "rollback not executed");
    }
}
""", encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-encoding", "UTF-8", "-proc:none", "-Xlint:all,-classfile,-options,-serial", "-Werror",
                    "-d", work, *sorted(work.glob("*.java")), here / "PhoneDraftWitness.java", tv / "TvXrayStore.java",
                    *(policy / (name + ".java") for name in ("DraftInput", "SettingWrites", "SettingsEpoch",
                                                            "PhoneDraft", "ChannelRules", "BuiltInStations"))],
                   check=True)
    env = dict(os.environ)
    env.pop("TV_XRAY_WITNESS_HOST_PROPERTIES", None)
    count = 0
    for cohort in ("share", "label", "rules", "group", "channel", "clear-groups", "clear-channels", "clear-both"):
        directory = work / cohort
        directory.mkdir()
        profile = directory / "fixture-preferences"
        for phase in ("seed", "review-only", "cancel", "close-during-save", "rollback", "save", "reopen"):
            child = subprocess.run(["java", "-cp", work, "com.fingmi593.tv.RestartWitness", phase, directory],
                                   capture_output=True, timeout=20, env=env)
            # Reject *any* stdout/stderr from the witness; never replay input on assertion failures.
            if child.returncode or child.stdout or child.stderr:
                raise AssertionError(f"unexpected result or output: {cohort}/{phase} exit={child.returncode}")
            if phase == "seed":
                original = profile.read_bytes()
            elif phase in ("review-only", "cancel", "close-during-save"):
                if profile.read_bytes() != original:
                    raise AssertionError("unexpected rewrite before explicit commit")
            count += 1
    print(f"TV_PHONE_DRAFT_PASS {count} JVMs; offer, TV confirmation, cancel, rollback, explicit save, restart. "
          "Offline framework and native-receipt substitutes; no transport/pairing claim.")
