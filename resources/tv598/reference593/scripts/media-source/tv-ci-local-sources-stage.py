"""Only the scoped L04 job's temporary compiler/signing work and signed stock APK."""
import os
import re
from pathlib import Path
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
WORK = "tv-local-sources-work"
STAMP = ".owner.json"
PAIR = "pair"
LEAVES = {"arm64-v8a.apk", "signed-pair.json", "media-helper.apk", "media-helper.json"}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def exact(ci, temp, who):
    ci["exact_identity"](who)
    need(who["attempt"] == "1" and temp.is_dir() and temp.resolve() == temp,
         "L04_STAGE_SCOPE")
    return temp / WORK


def scratch(ci, temp, who):
    work = exact(ci, temp, who)
    work.mkdir(mode=0o700)
    with os.fdopen(os.open(work/STAMP, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600),
                   "wb") as f:
        f.write(ci["canonical"](who))
    return work


def own(ci, work, who):
    ci["exact_dir"](work)
    need(ci["read_fixed"](work/STAMP, 512) == ci["canonical"](who), "L04_STAGE_OWNER")


def verify(ci, pair, who, *, stock_only=False):
    work = exact(ci, pair.parent.parent, who)
    need(pair == work/PAIR, "L04_STAGE_PAIR")
    own(ci, work, who)
    apk, fingerprint = ci["staged_media"](pair, who, hls_only=stock_only)
    leaves = {"arm64-v8a.apk", "signed-pair.json"} if stock_only else LEAVES
    need({x.name for x in pair.iterdir()} == leaves, "L04_STAGE_HELPER")
    return apk, fingerprint


def no_mounts(work, mountinfo):
    for line in mountinfo:
        fields=line.split()
        need(len(fields)>=6,"L04_STAGE_MOUNTINFO")
        mount=Path(re.sub(r"\\([0-7]{3})",lambda m:chr(int(m[1],8)),fields[4]))
        need(mount.is_absolute() and not mount.is_relative_to(work),"L04_STAGE_CLEANUP_MOUNT")


def cleanup(ci, temp, who):
    work = exact(ci, temp, who)
    need(shutil.rmtree.avoids_symlink_attacks, "L04_STAGE_CLEANUP")
    if os.path.lexists(work):
        own(ci, work, who)
        with Path("/proc/self/mountinfo").open(encoding="utf-8",errors="surrogateescape") as entries:
            no_mounts(work,entries)
        shutil.rmtree(work)
        need(not os.path.lexists(work), "L04_STAGE_CLEANUP")


if __name__ == "__main__":
    lanes=runpy.run_path(str(HERE/"tv-ci-lane.py"))
    # The package commands and the cleanup must agree on exactly the
    # two scopes that allocate this owner-stamped workspace.
    folder=HERE.parents[1]
    need(len(sys.argv)==2 and sys.argv[1]=="cleanup" and os.environ.get("GITHUB_ACTIONS")=="true"
         and os.environ.get("GITHUB_JOB")=="android-test"
         and (lanes["tv_stock_with_helper_pack"](folder) or lanes["tv_stock_only_pack"](folder)),
         "L04_STAGE_SCOPE")
    ci=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
    cleanup(ci, Path(os.environ["RUNNER_TEMP"]).absolute(), ci["identity"](os.environ))
    print("L04_OWNED_SIGNATURE_AND_APK_WORKSPACE_CLEAN")
