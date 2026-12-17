"""Read exactly the reviewed publisher inputs; no download fallback."""
import hashlib
import os
from pathlib import Path
import stat

COORD = "org/jupnp/org.jupnp/3.0.6/org.jupnp-3.0.6.jar"
CENTRAL = "https://repo.maven.apache.org/maven2/"
URL = CENTRAL + COORD
NAME = "org.jupnp-3.0.6.jar"
SIZE = 709750
PIN = "0067d10854ddb0027b6cfa61ce960229093e5ea6f7f1699e1bf853f0d1b442ab"
ANDROID_COORD = "org/jupnp/org.jupnp.android/3.0.6/org.jupnp.android-3.0.6.jar"
SUPPORT_COORD = "org/jupnp/org.jupnp.support/3.0.6/org.jupnp.support-3.0.6.jar"
SLF4J_COORD = "org/slf4j/slf4j-api/2.0.18/slf4j-api-2.0.18.jar"
GSON_COORD = "com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"
MAVEN_ONLY = {
    "org/slf4j/slf4j-api/2.0.18/slf4j-api-2.0.18.pom":
        ("slf4j-api-2.0.18.pom", 2826, "6c2c7f2c02774cc2b7b619fbd2df7873cdad29718926e44754b87f70d1eb43cb"),
    "org/slf4j/slf4j-parent/2.0.18/slf4j-parent-2.0.18.pom":
        ("slf4j-parent-2.0.18.pom", 13366, "0b3896bedad2c9ed9697edcbea1da0c54cd238a723583a81358a83bfb782e9fa"),
    "org/slf4j/slf4j-bom/2.0.18/slf4j-bom-2.0.18.pom":
        ("slf4j-bom-2.0.18.pom", 7874, "9219aab601575126c4e66e1331eb2b0c6c17a330ac4d5a07e3cd11d580a0c12d"),
}
CHECKOUT = {
    GSON_COORD: ("gson-2.15.0.jar", 316396,
                 "96d3dd843dc2911de01cdabcd50064cb9e860353102a0a78c96fd833d396fc7d"),
    SLF4J_COORD: ("slf4j-api-2.0.18.jar", 69982,
                  "44508fd1576500688c790b190acdd16fec4f8c79a3e0b900afd70503cf055f55"),
    **MAVEN_ONLY,
    SUPPORT_COORD: ("org.jupnp.support-3.0.6.jar", 438254,
                    "d35bb3b15aff49b083a9630d5a6f72362dec661ea3307759f877e531ebcc8888"),
    COORD: (NAME, SIZE, PIN),
    ANDROID_COORD: ("org.jupnp.android-3.0.6.jar", 17506,
                    "cb83fa538cfe07908db5f53b45742dc8f61aed8c7432fb749ee994201d2bd9db"),
}
COORD_FOR_URL = {CENTRAL + coord: coord for coord in CHECKOUT if coord not in MAVEN_ONLY}
COORD_FOR_NAME = {name: coord for coord, (name, _, _) in CHECKOUT.items()}


class Refused(ValueError):
    pass


def compiler_coordinate(name, url):
    coord = COORD_FOR_URL.get(url)
    named = COORD_FOR_NAME.get(name)
    if named != coord:
        raise Refused("JUPNP_LOCK_NAME_MISMATCH" if coord is not None else "JUPNP_LOCK_ORIGIN_MISMATCH")
    return coord


def maven_coordinate(path, origin):
    coord = COORD_FOR_NAME.get(path.rsplit("/", 1)[-1])
    if coord is not None and (path != coord or origin != "central"):
        raise Refused("JUPNP_LOCK_ORIGIN_MISMATCH")
    return coord


def check_pin(pin, size=None, *, coordinate=COORD):
    expected = CHECKOUT.get(coordinate)
    if expected is None or pin != expected[2] or (size is not None and size != expected[1]):
        raise Refused("JUPNP_LOCK_FINGERPRINT_MISMATCH")


def read_checkout(root, pin, size=None, *, coordinate=COORD):
    check_pin(pin, size, coordinate=coordinate)
    _, exact, fingerprint = CHECKOUT[coordinate]
    root = Path(root)
    path = root / "m2" / coordinate
    try:
        if path.resolve() != path:
            raise Refused("JUPNP_CHECKOUT_PATH_REFUSED")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != exact:
                raise Refused("JUPNP_CHECKOUT_SIZE_MISMATCH")
            data = stream.read(exact + 1)
        if len(data) != exact:
            raise Refused("JUPNP_CHECKOUT_SIZE_MISMATCH")
        if hashlib.sha256(data).hexdigest() != fingerprint:
            raise Refused("JUPNP_CHECKOUT_SHA256_MISMATCH")
        return data
    except FileNotFoundError:
        raise Refused("JUPNP_CHECKOUT_REQUIRED") from None
    except (OSError, RuntimeError):
        raise Refused("JUPNP_CHECKOUT_PATH_REFUSED") from None
