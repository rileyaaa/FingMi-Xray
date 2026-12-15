"""Read exactly the reviewed, unmodified jUPnP binary; there is no download fallback."""
import hashlib
import os
from pathlib import Path
import stat

COORD = "org/jupnp/org.jupnp/3.0.6/org.jupnp-3.0.6.jar"
URL = "https://repo.maven.apache.org/maven2/" + COORD
NAME = "org.jupnp-3.0.6.jar"
SIZE = 709750
PIN = "0067d10854ddb0027b6cfa61ce960229093e5ea6f7f1699e1bf853f0d1b442ab"


class Refused(ValueError):
    pass


def check_pin(pin, size=None):
    if pin != PIN or (size is not None and size != SIZE):
        raise Refused("JUPNP_LOCK_FINGERPRINT_MISMATCH")


def read_checkout(root, pin, size=None):
    check_pin(pin, size)
    root = Path(root)
    path = root / "m2" / COORD
    try:
        if path.resolve() != path:
            raise Refused("JUPNP_CHECKOUT_PATH_REFUSED")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != SIZE:
                raise Refused("JUPNP_CHECKOUT_SIZE_MISMATCH")
            data = stream.read(SIZE + 1)
        if len(data) != SIZE:
            raise Refused("JUPNP_CHECKOUT_SIZE_MISMATCH")
        if hashlib.sha256(data).hexdigest() != PIN:
            raise Refused("JUPNP_CHECKOUT_SHA256_MISMATCH")
        return data
    except FileNotFoundError:
        raise Refused("JUPNP_CHECKOUT_REQUIRED") from None
    except (OSError, RuntimeError):
        raise Refused("JUPNP_CHECKOUT_PATH_REFUSED") from None
