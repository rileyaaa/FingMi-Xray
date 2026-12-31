"""Independent evidence for real media session snapshots; contains no device calls or credentials."""
from dataclasses import dataclass, field
import math
import re

PKG = "com.fongmi.android.tv"
LABELS = {"AtlasMKVProof", "AtlasAdaptiveH", "AtlasAdaptiveD", "AtlasStandby", "AtlasNetwork", "Atlas593", "Atlas Series 593", "AtlasCueWindowProof", "Atlas Watched North", "Atlas Watched South"}
STATES = {0: "NONE", 1: "STOPPED", 2: "PAUSED", 3: "PLAYING", 4: "FORWARDING", 5: "REWINDING",
          6: "BUFFERING", 7: "ERROR", 8: "CONNECTING", 9: "NEXT", 10: "PREV", 11: "QUEUE"}
MAX_RATE = 5.0  # The current app's SpeedSetting maximum.
PROGRESS_JITTER_MS = 1000  # Conservative slack for publication/ADB snapshot jitter.
PACKAGE_LINE = re.compile(r"(?m)^[ \t]*package=([^\r\n]*)\r?$")
ACTIVE_LINE = re.compile(r"(?m)^[ \t]*active=([^\r\n]*)\r?$")
OWNER_LINE = re.compile(r"[ \t]*ownerPid=([1-9][0-9]{0,9}), ownerUid=([1-9][0-9]{0,9}), userId=([0-9]{1,10})")
STATE_LINE = re.compile(r"(?m)^[ \t]*state=PlaybackState \{([^\r\n]*)\}[ \t]*\r?$")
POSITION = re.compile(r"state=(?:([A-Z_]+)\(([0-9]{1,2})\)|([0-9]{1,2})),[ \t]*position=(-?[0-9]{1,12})(?=,|$)")
RATE_FIELD = re.compile(r"(?:^|,)[ \t]*speed=([^,}]*)")
PUBLICATION = re.compile(r"(?:^|,)[ \t]*updated=([^,}]*)")
CLOCK_FIELD = re.compile(r"[1-9][0-9]{0,11}")
NUMBER = re.compile(r"[+-]?[0-9]{1,5}(?:\.[0-9]{1,9})?(?:[Ee][+-]?[0-9]{1,2})?")


@dataclass(frozen=True)
class Read:
    title: str
    status: str
    position: int | None
    speed: float | None = None
    updated: int | None = None
    owner: tuple[int, int, int] | None = field(default=None, repr=False)
    active: bool | None = None
    button_route: bool = False
    record_tag: str | None = field(default=None, repr=False)


def record_identity(raw, package_line, owner):
    if owner is None:
        return None, -1
    # MediaSessionRecord.dump puts "<tag> <package>/<tag> (userId=N)"
    # immediately before ownerPid. Keep the exact tag in memory only.
    owner_stop = raw.rfind("\n", 0, package_line.start())
    record_stop = raw.rfind("\n", 0, owner_stop)
    record_start = raw.rfind("\n", 0, record_stop) + 1
    if not 0 <= record_start < record_stop:
        return None, -1
    declaration = raw[record_start:record_stop].removesuffix("\r")
    if not declaration.startswith("    "):
        return None, -1
    tag, separator, record = declaration[4:].partition(" " + PKG + "/")
    if not separator or not 1 <= len(tag) <= 128 or record != f"{tag} (userId={owner[2]})":
        return None, -1
    return tag, record_start


def default_button_route(raw, owner, active, tag, record_start):
    # API 30 stock runner: the full-user media button route may differ from
    # the active session in the app. Only accept the exact unique user-0 record,
    # with no global priority session or user media key listener.
    if owner is None or owner[2] != 0 or active is not True or tag is None:
        return False
    def unique(pattern):
        found = list(re.finditer(pattern, raw, re.M))
        return found[0] if len(found) == 1 else None

    global_priority = unique(r"^Global priority session is ([^\r\n]*)\r?$")
    users = unique(r"^User Records:\r?$")
    full_user = unique(r"^Record for full_user=([^\r\n]*)\r?$")
    listener = unique(r"^  Media key listener: ([^\r\n]*)\r?$")
    target = unique(r"^  Media button session is ([^\r\n]*)\r?$")
    stack = unique(r"^  Sessions Stack - have [1-9][0-9]{0,3} sessions:\r?$")
    if not all((global_priority, users, full_user, listener, target, stack)):
        return False
    if global_priority[1] != "null" or full_user[1] != "0" or listener[1] != "null":
        return False

    if not global_priority.start() < users.start() < full_user.start() < listener.start() < target.start() < stack.start() < record_start:
        return False
    if re.search(r"(?m)^[^ \t\r\n]", raw[full_user.end():record_start]):
        return False
    return target[1] == f"{PKG}/{tag} (userId=0)"


def parse(raw, expected):
    if expected not in LABELS:
        return Read("UNSCOPED_TITLE", "UNKNOWN", None)
    return _parse_scoped(raw, expected)


def parse_l06_live_fixture(raw, expected):
    # The owned two-logo test keeps Fixture0 playing throughout ordinary
    # drawer navigation. Do not admit its fixture to other playback lanes.
    if expected != "Fixture0":
        return Read("UNSCOPED_TITLE", "UNKNOWN", None)
    return _parse_scoped(raw, "Fixture0")


def _parse_scoped(raw, expected):
    packages = list(PACKAGE_LINE.finditer(raw))
    matching = [i for i, line in enumerate(packages) if line[1].strip() == PKG]
    if len(matching) != 1:
        return Read("TITLE_UNVERIFIED", "SESSION_MISSING" if not matching else "SESSION_AMBIGUOUS", None)
    index, = matching
    line = packages[index]
    limit = packages[index+1].start() if index+1 < len(packages) else len(raw)
    block = raw[line.end():limit]
    # API 30 MediaSessionRecord.dump prints the owner immediately before
    # package=. Do not take an owner from another record or export its values.
    end = line.start()-1
    preceding = raw[raw.rfind("\n",0,end)+1:end].removesuffix("\r") if end >= 0 else ""
    match = OWNER_LINE.fullmatch(preceding)
    owner = tuple(map(int,match.groups())) if match else None
    if owner is not None and any(x > 2147483647 for x in owner):
        owner = None
    active_fields = ACTIVE_LINE.findall(block)
    active = {"true": True, "false": False}.get(active_fields[0]) if len(active_fields) == 1 else None
    lines = re.findall(r"(?m)^[ \t]*metadata: [^\n]*?\bdescription=([^\n]*)$", block)
    if not lines or lines == ["null"]:
        title = "TITLE_MISSING"
    elif len(lines) != 1:
        title = "TITLE_AMBIGUOUS"
    else:
        title = "TITLE_MATCH" if lines[0].split(",", 1)[0].strip() == expected else "TITLE_OTHER"
    tag, record_start = record_identity(raw, line, owner)
    found = STATE_LINE.findall(block)
    if len(found) != 1:
        return Read(title, "STATE_MISSING" if not found else "STATE_AMBIGUOUS", None,
                    owner=owner, active=active, record_tag=tag)
    state_line = found[0]
    data = POSITION.match(state_line)
    if not data:
        return Read(title, "STATE_UNKNOWN", None, owner=owner, active=active, record_tag=tag)
    name, labelled, plain, position = data.groups()
    state = STATES.get(int(labelled or plain), "STATE_UNKNOWN")
    if name and name != state:
        return Read(title, "STATE_UNKNOWN", None, owner=owner, active=active, record_tag=tag)
    number = int(position)
    rates = RATE_FIELD.findall(state_line)
    speed = None
    if len(rates) == 1 and NUMBER.fullmatch(rates[0].strip()):
        rate = float(rates[0])
        if math.isfinite(rate) and 0 < rate <= MAX_RATE:
            speed = rate
    stamps = PUBLICATION.findall(state_line)
    updated = int(stamps[0]) if len(stamps) == 1 and CLOCK_FIELD.fullmatch(stamps[0].strip()) else None
    route = default_button_route(raw, owner, active, tag, record_start)
    return Read(title, state, number if 0 <= number < 12 * 60 * 60 * 1000 else None, speed, updated, owner, active, route, tag)


def progress_pair(a, b, elapsed):
    if not 0.2 <= elapsed <= 15:
        return "SAMPLE_TIME_INVALID"
    if a.status != "PLAYING" or b.status != "PLAYING":
        return "PLAYING_PAIR_ABSENT"
    if a.title != "TITLE_MATCH" or b.title != "TITLE_MATCH":
        return "TITLE_PAIR_UNCONFIRMED"
    if a.position is None or b.position is None:
        return "POSITION_UNAVAILABLE"
    delta = b.position - a.position
    if delta < 0:
        return "POSITION_MOVED_BACK"
    if a.speed is None or b.speed is None:
        return "POSITION_NOT_CONFIRMED"
    # A jump can come from a seek, a new session, or a stale read. Even with
    # the exact title and delivered bytes it is not evidence of timed progress.
    maximum = math.ceil(elapsed * 1000 * max(a.speed, b.speed)) + PROGRESS_JITTER_MS
    return "POSITION_ADVANCED" if 250 <= delta <= maximum else "POSITION_NOT_CONFIRMED"


def publication_pair(a, b, observed_elapsed, *, anchored=False):
    if not 0.2 <= observed_elapsed <= 12:
        return "SAMPLE_TIME_INVALID"
    if a.status != "PLAYING" or b.status != "PLAYING":
        return "PLAYING_PAIR_ABSENT"
    if a.title != "TITLE_MATCH" or b.title != "TITLE_MATCH":
        return "TITLE_PAIR_UNCONFIRMED"
    if a.position is None or b.position is None:
        return "POSITION_UNAVAILABLE"
    if a.speed is None or b.speed is None:
        return "POSITION_RATE_UNUSABLE"
    if a.updated is None or b.updated is None:
        return "POSITION_PUBLICATION_UNAVAILABLE"
    publication_ms = b.updated - a.updated
    if publication_ms == 0:
        return ("POSITION_PUBLICATION_STALE" if (b.position, b.speed) == (a.position, a.speed) else
                "POSITION_PUBLICATION_INVALID")
    if a.speed != b.speed:
        return "POSITION_RATE_CHANGED"
    # Use publisher time rather than pretending repeated dumpsys output is new
    # evidence. API 30 reports the stored sample; Media3 publishes periodically
    # (normally every 3000 ms). Bound delayed/skipped publications separately.
    if not 200 <= publication_ms <= 6000:
        return "POSITION_PUBLICATION_INVALID"
    # Once both publications were first seen while monitoring, their sampling
    # lag difference is at most a poll interval plus scheduling tolerance.
    if anchored and abs(publication_ms - round(observed_elapsed * 1000)) > 1800:
        return "POSITION_PUBLICATION_INVALID"
    delta = b.position - a.position
    if delta < 0:
        return "POSITION_MOVED_BACK"
    minimum = max(250, math.floor(publication_ms * a.speed) - 1200) if anchored else 250
    if delta < minimum:
        return "POSITION_PROGRESS_TOO_SMALL"
    if progress_pair(a, b, publication_ms / 1000) != "POSITION_ADVANCED":
        return "POSITION_JUMP_IMPLAUSIBLE"
    return "POSITION_ADVANCED"


def invalid_publication_class(a,b,observed_elapsed,*,anchored):
    # Only finite subreasons; never expose the timestamps, positions or owner.
    delta=b.updated-a.updated if a.updated is not None and b.updated is not None else None
    if delta is None:
        return "STAMP_UNAVAILABLE"
    if delta==0:
        return "SAME_STAMP_DIFFERENT_SAMPLE"
    if not 200<=delta<=6000:
        return "PUBLISHER_INTERVAL_OUTSIDE_BOUND"
    if anchored and abs(delta-round(observed_elapsed*1000))>1800:
        return "OBSERVATION_CLOCK_DRIFT"
    return "UNCLASSIFIED"


def same_control_target(proof):
    return proof.title == "TITLE_MATCH" and proof.status == "PLAYING" and proof.speed is not None


def pause_edge(before, paused, elapsed):
    return (same_control_target(before) and paused.title == "TITLE_MATCH" and paused.status == "PAUSED"
            and before.position is not None and before.position >= 500 and paused.position is not None
            and before.updated is not None and paused.updated is not None
            and 0.2 <= elapsed <= 8 and 0 < paused.updated - before.updated <= math.ceil(elapsed * 1000) + 2500
            and 0 <= paused.position - before.position <= math.ceil(elapsed * 1000 * before.speed) + PROGRESS_JITTER_MS)


def paused_consistent(a, b):
    return (all(x.title == "TITLE_MATCH" and x.status == "PAUSED" and x.position is not None
                and x.updated is not None for x in (a, b)) and b.updated >= a.updated
            and (b.updated != a.updated or b.position == a.position))


def paused_hold(a, b, elapsed):
    # A paused MediaSession need not publish periodically, but two reads of
    # the same publication cannot disagree on its stored position.
    return 0.8 <= elapsed <= 3 and paused_consistent(a, b) and abs(b.position - a.position) <= 60


def resume_edge(paused, playing, elapsed):
    return (paused.title == "TITLE_MATCH" and paused.status == "PAUSED" and same_control_target(playing)
            and paused.position is not None and playing.position is not None
            and paused.updated is not None and playing.updated is not None
            and 0.2 <= elapsed <= 9 and 0 < playing.updated - paused.updated <= math.ceil(elapsed * 1000) + 2500
            and 0 <= playing.position - paused.position <= math.ceil(elapsed * 1000 * playing.speed) + PROGRESS_JITTER_MS)
