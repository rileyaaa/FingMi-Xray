"""Independent evidence for real media session snapshots; contains no device calls or credentials."""
from dataclasses import dataclass
import math
import re

PKG = "com.fongmi.android.tv"
LABELS = {"AtlasMKVProof", "AtlasAdaptiveH", "AtlasAdaptiveD", "AtlasStandby", "AtlasNetwork", "Atlas593"}
STATES = {0: "NONE", 1: "STOPPED", 2: "PAUSED", 3: "PLAYING", 4: "FORWARDING", 5: "REWINDING",
          6: "BUFFERING", 7: "ERROR", 8: "CONNECTING", 9: "NEXT", 10: "PREV", 11: "QUEUE"}
MAX_RATE = 5.0  # The current app's SpeedSetting maximum.
PROGRESS_JITTER_MS = 1000  # Conservative slack for publication/ADB snapshot jitter.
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


def parse(raw, expected):
    if expected not in LABELS:
        return Read("UNSCOPED_TITLE", "UNKNOWN", None)
    blocks = [part for part in re.split(r"(?m)^[ \t]*package=", raw)[1:]
              if part.splitlines() and part.splitlines()[0].strip() == PKG]
    if len(blocks) != 1:
        return Read("TITLE_UNVERIFIED", "SESSION_MISSING" if not blocks else "SESSION_AMBIGUOUS", None)
    (block,) = blocks
    lines = re.findall(r"(?m)^[ \t]*metadata: [^\n]*?\bdescription=([^\n]*)$", block)
    if not lines or lines == ["null"]:
        title = "TITLE_MISSING"
    elif len(lines) != 1:
        title = "TITLE_AMBIGUOUS"
    else:
        title = "TITLE_MATCH" if lines[0].split(",", 1)[0].strip() == expected else "TITLE_OTHER"
    found = STATE_LINE.findall(block)
    if len(found) != 1:
        return Read(title, "STATE_MISSING" if not found else "STATE_AMBIGUOUS", None)
    state_line = found[0]
    data = POSITION.match(state_line)
    if not data:
        return Read(title, "STATE_UNKNOWN", None)
    name, labelled, plain, position = data.groups()
    state = STATES.get(int(labelled or plain), "STATE_UNKNOWN")
    if name and name != state:
        return Read(title, "STATE_UNKNOWN", None)
    number = int(position)
    rates = RATE_FIELD.findall(state_line)
    speed = None
    if len(rates) == 1 and NUMBER.fullmatch(rates[0].strip()):
        rate = float(rates[0])
        if math.isfinite(rate) and 0 < rate <= MAX_RATE:
            speed = rate
    stamps = PUBLICATION.findall(state_line)
    updated = int(stamps[0]) if len(stamps) == 1 and CLOCK_FIELD.fullmatch(stamps[0].strip()) else None
    return Read(title, state, number if 0 <= number < 12 * 60 * 60 * 1000 else None, speed, updated)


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
