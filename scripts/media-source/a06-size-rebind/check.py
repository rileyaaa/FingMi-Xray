"""Run exact TV size/owner method projections with real normal localhost catalogues."""
import argparse
import hashlib
import pathlib
import re
import subprocess
import tempfile

PINS = {
    "HomeActivity.java": "091c35e6d60e20dc84f165d45e29c750bfbd010b",
    "SettingActivity.java": "4b607e2ce15bf2f625cec974fbf00e315b68342f",
    "VodPresenter.java": "b544e56f1e99cce48e330b3e0b94fdc89fda88d4",
    "SiteViewModel.java": "9e435e3fbe9cd56684aec0e5dcf756f185933f6a",
    "Product.java": "a978c390920cd7e2cafd5cc8bff1e5c889fa66b8",
}
TV_HOME = "app/src/leanback/java/com/fongmi/android/tv/ui/activity/HomeActivity.java"


def read_pinned(refs, name):
    data = (refs / name).read_bytes()
    raw = b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    if hashlib.sha1(raw).hexdigest() != PINS[name]:
        raise ValueError(f"Unexpected reference: {name}")
    return data.decode("utf-8")


def method(source, name, start=None):
    match = re.search(start or r"^    (?:public|private) [\w<>\[\]]+ " + name + r"\(", source, re.M)
    if match is None:
        raise ValueError(f"Missing exact method: {name}")
    opening = source.index("{", match.start())
    ends = [m.start() for m in re.finditer(r"^    \}$", source[opening:], re.M)]
    if not ends:
        raise ValueError(f"Missing exact method end: {name}")
    return source[match.start() : opening + ends[0] + len("    }")]


def methods(source, names):
    return "\n".join(method(source, name) for name in names)


def project(refs, tree, before):
    original = read_pinned(refs, "HomeActivity.java")
    activity = original if before else (tree / TV_HOME).read_text()
    act = ("onResult getVideo clearRecommendations addVideo addGrid createVideoRow "
           "getRecommendIndex getHistoryIndex getHistory getHome onRefreshEvent recommendationSite").split()
    full = (methods(activity, act) + "\n"
            + method(activity, "getHistory", r"^    private void getHistory\(boolean renew\)") + "\n")
    if not before:
        full += methods(activity, ("currentRecommendationSource", "resizeRecommendations"))
    vm_names = "homeContent refreshHomeContent loadHomeContent currentHome hasCurrentHomeResult onHomeContent ownsHome handleHomeError".split()
    vm = methods(read_pinned(refs, "SiteViewModel.java"), vm_names).replace(
        "MutableLiveData<Result> output", "Value output")
    assert vm.count("RefreshEvent.homeContentLoaded(profile, site, value)") == 1
    code = (pathlib.Path(__file__).with_name("SizeRebind.java.in")).read_text()
    presenter = read_pinned(refs, "VodPresenter.java")
    prod = read_pinned(refs, "Product.java")
    projected = {
        "ACTIVITY": full,
        "VM": vm,
        "PRESENTER": method(presenter, "VodPresenter", r"^    public VodPresenter\(OnClickListener listener, Style style\)")
            + "\n" + method(presenter, "matches"),
        "PRODUCT": prod.split("public class Product {\n", 1)[1].rsplit("}", 1)[0],
        "SETTING": method(read_pinned(refs, "SettingActivity.java"), "setSize"),
    }
    for name, body in projected.items():
        key = f"/*{name}*/"
        if code.count(key) != 1:
            raise ValueError("Template scope")
        code = code.replace(key, body)
    return code


def main():
    p = argparse.ArgumentParser()
    p.add_argument("refs", type=pathlib.Path)
    p.add_argument("tree", type=pathlib.Path)
    p.add_argument("--before", action="store_true")
    args = p.parse_args()
    with tempfile.TemporaryDirectory(prefix="tv-size-rebind-") as name:
        entry = pathlib.Path(name, "SizeRebind.java")
        entry.write_text(project(args.refs, args.tree, args.before))
        subprocess.run(["java", str(entry), *(["--before"] if args.before else [])],
                       check=True, timeout=20)


if __name__ == "__main__":
    main()
