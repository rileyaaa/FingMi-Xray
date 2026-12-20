"""Fresh API30 synthetic dual-subtitle AVD geometry, with no guest writes."""
from pathlib import Path
import re
import stat

KEYS = ("hw.lcd.width", "hw.lcd.height", "hw.lcd.density")
NAMES = ("DUAL_DISPLAY_CONFIG_REFUSED", "DUAL_DISPLAY_DEFAULT_REFUSED",
         "DUAL_DISPLAY_PHYSICAL_SIZE_UNSUITABLE", "DUAL_DISPLAY_PHYSICAL_MISMATCH")
KEY = re.compile(r"^[ \t]*(hw\.lcd\.(?:width|height|density))(?=[ \t=]|$)")
DEFAULT_KEY = re.compile(r"^[ \t]*name[ \t]*=[ \t]*(\S+)[ \t]*$")
DEFAULT_VALUE = re.compile(r"^[ \t]*default[ \t]*=[ \t]*([0-9]+)[ \t]*$")
SIZE = re.compile(r"Physical size: ([0-9]{1,4})x([0-9]{1,4})")
DENSITY = re.compile(r"Physical density: ([0-9]{1,3})")


def refuse(i):
    raise ValueError(NAMES[i])


def number(value, reason):
    if not re.fullmatch(r"[1-9][0-9]{0,3}", value):
        refuse(reason)
    return int(value)


def config_values(body):
    remaining, found = [], {}
    for line in body.splitlines(keepends=True):
        plain = line.rstrip("\r\n")
        m = KEY.match(plain)
        if m is None:
            remaining.append(line)
            continue
        k = m[1]
        row = re.fullmatch(re.escape(k) + r"[ \t]*=[ \t]*([0-9]+)[ \t]*", plain.lstrip(" \t"))
        if k in found or row is None:
            refuse(0)
        found[k] = number(row[1], 0)
    return "".join(remaining), found


def sdk_defaults(body):
    found = {}
    seen = set()
    key = None
    for line in body.splitlines():
        row = DEFAULT_KEY.fullmatch(line)
        if row is not None:
            key = row[1] if row[1] in KEYS else None
            if key is not None:
                if key in seen:
                    refuse(1)
                seen.add(key)
        elif key is not None and re.match(r"^[ \t]*default[ \t]*=", line):
            row = DEFAULT_VALUE.fullmatch(line)
            if row is None or key in found:
                refuse(1)
            found[key] = number(row[1], 1)
    if found.keys() != set(KEYS):
        refuse(1)
    return found


def valid(values):
    w, h, d = values
    return 240 <= min(w, h) <= max(w, h) <= 1920 and w*h <= 2 * 1024**2 and 120 <= d <= 640


def suitable(values):
    # Room for real compositor insets and a 640x360 centred 16:9 proof.
    # This is headroom only, never a substitute for the actual player crop.
    w, h, _ = values
    return valid(values) and min(w, h) >= 432 and max(w, h) >= 704


def configure(content, load_defaults):
    other, local = config_values(content)
    if local.keys() != set(KEYS):
        local = sdk_defaults(load_defaults()) | local
    start = tuple(local[k] for k in KEYS)
    if not valid(start):
        refuse(2)
    desired = start if suitable(start) else tuple(n * 2 for n in start)
    if not suitable(desired) or (start != desired and desired[2] not in (240, 320)):
        refuse(2)  # Only scaled densities in the documented SDK enum.
    if other and not other.endswith(("\n", "\r")):
        other += "\n"
    return other + "".join(f"{k}={n}\n" for k, n in zip(KEYS, desired)), desired


def read_owned(root, name):
    # Exactly the new test AVD, never an existing outside profile or link.
    if not re.fullmatch(r"[a-z][a-z0-9]{0,15}", name):
        refuse(0)
    root = Path(root)
    config = root / "avd" / (name + ".avd") / "config.ini"
    for folder in (root, config.parent.parent, config.parent):
        if folder.is_symlink() or not folder.is_dir():
            refuse(0)
    st = config.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > 65536:
        refuse(0)
    return config, config.read_text(encoding="utf-8")


def verify(content, size, density):
    _, desired = config_values(content)
    if desired.keys() != set(KEYS):
        refuse(0)
    w, h, d = (desired[k] for k in KEYS)
    s, v = SIZE.fullmatch(size), DENSITY.fullmatch(density)
    if (not suitable((w, h, d)) or not s or not v
            or (int(s[1]), int(s[2])) not in ((w, h), (h, w)) or int(v[1]) != d):
        refuse(3)
    return int(s[1]), int(s[2]), int(v[1])
