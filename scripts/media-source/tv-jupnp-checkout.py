"""Read exactly the reviewed publisher inputs; no download fallback."""
from io import BytesIO
import hashlib
import os
from pathlib import Path
import stat
from zipfile import BadZipFile, ZipFile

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
OKHTTP_COORD = "com/squareup/okhttp3/okhttp-jvm/5.5.1/okhttp-jvm-5.5.1.jar"
DOH_COORD = "com/squareup/okhttp3/okhttp-dnsoverhttps/5.5.1/okhttp-dnsoverhttps-5.5.1.jar"
LOGGING_COORD = "com/squareup/okhttp3/logging-interceptor/5.5.1/logging-interceptor-5.5.1.jar"
OKIO_COORD = "com/squareup/okio/okio-jvm/3.18.1/okio-jvm-3.18.1.jar"
KOTLIN_COORD = "org/jetbrains/kotlin/kotlin-stdlib/2.1.21/kotlin-stdlib-2.1.21.jar"
COMMONS_IO_COORD = "commons-io/commons-io/2.16.1/commons-io-2.16.1.jar"
ISTACK_COORD = "com/sun/istack/istack-commons-runtime/3.0.8/istack-commons-runtime-3.0.8.jar"
ACTIVATION_COORD = "jakarta/activation/jakarta.activation-api/1.2.1/jakarta.activation-api-1.2.1.jar"
JAXB_API_COORD = "jakarta/xml/bind/jakarta.xml.bind-api/2.3.2/jakarta.xml.bind-api-2.3.2.jar"
JAXB_API_POM = "jakarta/xml/bind/jakarta.xml.bind-api/2.3.2/jakarta.xml.bind-api-2.3.2.pom"
JAXB_RUNTIME_COORD = "org/glassfish/jaxb/jaxb-runtime/2.3.2/jaxb-runtime-2.3.2.jar"
JAXB_RUNTIME_POM = "org/glassfish/jaxb/jaxb-runtime/2.3.2/jaxb-runtime-2.3.2.pom"
GUAVA_COORD = "com/google/guava/guava/33.4.0-jre/guava-33.4.0-jre.jar"
JAVAPOET_COORD = "com/squareup/javapoet/1.13.0/javapoet-1.13.0.jar"
JUNIVERSALCHARDET_COORD = "com/googlecode/juniversalchardet/juniversalchardet/1.0.3/juniversalchardet-1.0.3.jar"
MAVEN_ONLY = {
    JAXB_RUNTIME_POM: ("jaxb-runtime-2.3.2.pom", 5573, "9448a5ad7fa68a6083dfbe4f42c8c83e082b9202a105401fc68e944c26548b34"),
    JAXB_API_POM: ("jakarta.xml.bind-api-2.3.2.pom", 15997, "b537b388dbab4cc0690b9d2fb0c74124d672531734567acf6e53130eab131ad6"),
    "org/slf4j/slf4j-api/2.0.18/slf4j-api-2.0.18.pom":
        ("slf4j-api-2.0.18.pom", 2826, "6c2c7f2c02774cc2b7b619fbd2df7873cdad29718926e44754b87f70d1eb43cb"),
    "org/slf4j/slf4j-parent/2.0.18/slf4j-parent-2.0.18.pom":
        ("slf4j-parent-2.0.18.pom", 13366, "0b3896bedad2c9ed9697edcbea1da0c54cd238a723583a81358a83bfb782e9fa"),
    "org/slf4j/slf4j-bom/2.0.18/slf4j-bom-2.0.18.pom":
        ("slf4j-bom-2.0.18.pom", 7874, "9219aab601575126c4e66e1331eb2b0c6c17a330ac4d5a07e3cd11d580a0c12d"),
}
CHECKOUT = {
    JUNIVERSALCHARDET_COORD: ("juniversalchardet-1.0.3.jar", 220813,
                            "757bfe906193b8b651e79dc26cd67d6b55d0770a2cdfb0381591504f779d4a76"),
    JAVAPOET_COORD: ("javapoet-1.13.0.jar", 106068,
                    "4c7517e848a71b36d069d12bb3bf46a70fd4cda3105d822b0ed2e19c00b69291"),
    JAXB_RUNTIME_COORD: ("jaxb-runtime-2.3.2.jar", 1013367, "e6e0a1e89fb6ff786279e6a0082d5cef52dc2ebe67053d041800737652b4fd1b"),
    JAXB_API_COORD: ("jakarta.xml.bind-api-2.3.2.jar", 115498, "69156304079bdeed9fc0ae3b39389f19b3cc4ba4443bc80508995394ead742ea"),
    ACTIVATION_COORD: ("jakarta.activation-api-1.2.1.jar", 44399,
                       "8b0a0f52fa8b05c5431921a063ed866efaa41dadf2e3a7ee3e1961f2b0d9645b"),
    ISTACK_COORD: ("istack-commons-runtime-3.0.8.jar", 27156,
                   "4ffabb06be454a05e4398e20c77fa2b6308d4b88dfbef7ca30a76b5b7d5505ef"),
    GUAVA_COORD: ("guava-33.4.0-jre.jar", 3080298,
                  "b918c98a7e44dbe94ebd9fe3e40cddaadb5a93e6a78eb6008b42df237241e538"),
    COMMONS_IO_COORD: ("commons-io-2.16.1.jar", 508826,
                       "f41f7baacd716896447ace9758621f62c1c6b0a91d89acee488da26fc477c84f"),
    KOTLIN_COORD: ("kotlin-stdlib-2.1.21.jar", 1724058,
                   "263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8"),
    OKIO_COORD: ("okio-jvm-3.18.1.jar", 392463,
                 "b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be"),
    LOGGING_COORD: ("logging-interceptor-5.5.1.jar", 19667,
                    "26e45873bfead71a617cf75f8672938721608b39785140eb7e4a4bb9fb353b07"),
    DOH_COORD: ("okhttp-dnsoverhttps-5.5.1.jar", 21659,
                "10ee7118a490e3b602fdbb2b07786b82a2c62d45bf315f5961bc3f1a6dfeb9ae"),
    OKHTTP_COORD: ("okhttp-jvm-5.5.1.jar", 963622,
                    "4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047"),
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


OKHTTP_RIGHTS = {
    "LICENSE.txt": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "NOTICE": (223, "362ad8b05fc7042f86ac08a5747452052fe422d35cd19a36a28da3f42efffa01"),
    "MPL-2.0.txt": (16726, "3f3d9e0024b1921b067d6f7f88deb4a60cbe7a78e76c64e3f1d7fc3b779b9d04"),
    "THIRD-PARTY.md": (1041, "8d45ce235462285435763c554cffef8dbccd2e81719f9ff5d17c972eb27fb6dd"),
}


DOH_RIGHTS = {
    "LICENSE.txt": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "THIRD-PARTY.md": (630, "57c6245eea1185d0cdbbe62914f0382939ea771241190dae01219f57a7cadf5a"),
}


LOGGING_RIGHTS = {
    'LICENSE.txt': (11358, 'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30'),
    'THIRD-PARTY.md': (684, 'dda5414751505029a284f3817278292c7f828c857e93c5f31df04597cddb8157'),
}


OKIO_RIGHTS = {
    "LICENSE.txt": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "THIRD-PARTY.md": (630, '3e57cbacfaf7a8975371628f8452e4b69602324071e5b9313afb487474b17a51'),
}


KOTLIN_RIGHTS = {
    "LICENSE.txt": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "NOTICE.txt": (482, "0b09a83d3ef7795c7dec65e815866597c066c53898f2852a76599b8f5552941a"),
    "THIRD-PARTY.md": (649, '54f2fe6a6b2d42fa5fac1e69b7535719036b5ab311c57a3164a031b1f065b54a'),
}


GUAVA_RIGHTS = {
    "LICENSE.txt": (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"),
    "THIRD-PARTY.md": (658, "726d1f36fee705a1f75407952970d369e483f8bd960778386715073f86adc419"),
}


ISTACK_RIGHTS = {
    "LICENSE.md": (1638, "525447f3da8d1e96f48760714de8b27fbc5c5452b5283c9d74dfde810d95f30a"),
    "NOTICE.md": (4629, "f0d964e3984ac60b0aedefe518860f559f1c4b63b0a0cb010f95834ee2d6dc3b"),
    "THIRD-PARTY.md": (703, "8869b176054c98798aeea10cbcf4a19d7faa21bf6aeb2c1fdae01d3123bfc496"),
}


JAXB_API_RIGHTS = {
    "LICENSE.md": (1644, "dcbbdbb512a272b5f1e01e82225a23eba92406ec28f7b36e490057478d8d1570"),
    "NOTICE.md": (1366, "d3ccd50faa835bf6326bb3a093b050892ffe38e5b32c2eba0fb3ee599df073cb"),
    "THIRD-PARTY.md": (1008, "56f8da34d9289d2d423ee4eb4aea256f416144a8f1361b2f11767376c5f654d0"),
}

JAXB_RUNTIME_RIGHTS = {
    "LICENSE.md": (1529, "c56e52168c596cb8ca8dca3a648886f19924461928eb8102f5eb31710aee9e31"),
    "NOTICE.md": (4630, "757d97415f437b8e48ee96694425bbcf25330a2b355348272494fdf57950391a"),
    "THIRD-PARTY.md": (1005, "0b7a7d6e2b9ea61f1ab3b0d53108d17a4431cb733d86e35976bf0e4f7c290623"),
}
JAXB_RIGHTS = {
    JAXB_API_COORD: JAXB_API_RIGHTS,
    JAXB_API_POM: JAXB_API_RIGHTS,
    JAXB_RUNTIME_COORD: JAXB_RUNTIME_RIGHTS,
    JAXB_RUNTIME_POM: JAXB_RUNTIME_RIGHTS,
}

JAVAPOET_LICENSE = (11358, "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30")


JUNIVERSALCHARDET_LICENSE = (25755, "53692a2ed6c6a2c6ec9b32dd0b820dfae91e0a1fcdf625ca9ed0bdf8705fcc4f")
JUNIVERSALCHARDET_SOURCE = (375425, "3ef0e115548ca24c5a61945ba84078e2b8aa5eac5933c0af0f601fcc2be6e1ae")


class Refused(ValueError):
    pass


def verify_notices(folder, notices, refused):
    # Each independent binary has its own package-specific notice closure.
    # Never substitute the okhttp-jvm public-suffix notices for DoH.
    for name, (size, pin) in notices.items():
        path=folder/name
        try:
            if path.resolve() != path:
                raise Refused(refused)
            fd=os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
            with os.fdopen(fd,"rb") as f:
                info=os.fstat(f.fileno())
                if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= 32768 or info.st_size != size:
                    raise Refused(refused)
                body=f.read(info.st_size+1)
            if len(body)!=info.st_size or hashlib.sha256(body).hexdigest()!=pin:
                raise Refused(refused)
        except OSError:
            raise Refused(refused) from None


def juniversalchardet_rights(folder):
    reason = "JUNIVERSALCHARDET_CHECKOUT_SOURCE_OR_LICENSE_REFUSED"
    verify_notices(folder, {"LICENSE.txt":JUNIVERSALCHARDET_LICENSE}, reason)
    path = folder / "juniversalchardet-1.0.3-source.tar.gz"
    size, pin = JUNIVERSALCHARDET_SOURCE
    try:
        if path.resolve() != path:
            raise Refused(reason)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as f:
            info = os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                raise Refused(reason)
            data = f.read(size + 1)
        if len(data) != size or hashlib.sha256(data).hexdigest() != pin:
            raise Refused(reason)
    except (OSError, RuntimeError):
        raise Refused(reason) from None


def javapoet_notices(folder, data):
    # Check the exact publisher Apache license and any original archive notice;
    # the fixed artifact pin is checked by read_checkout before this function.
    reason="JAVAPOET_CHECKOUT_NOTICE_REFUSED"
    expected={"LICENSE.txt":JAVAPOET_LICENSE}
    try:
        with ZipFile(BytesIO(data)) as z:
            paths=z.namelist()
            for kind in ("LICENSE","NOTICE"):
                candidates=[name for name in paths if name in ("META-INF/"+kind,"META-INF/"+kind+".txt")]
                if len(candidates)>1:
                    raise Refused(reason)
                if not candidates:
                    continue
                info=z.getinfo(candidates[0])
                if info.is_dir() or not 1<=info.file_size<=32768:
                    raise Refused(reason)
                with z.open(info) as member:
                    b=member.read(info.file_size+1)
                if len(b)!=info.file_size:
                    raise Refused(reason)
                found=(len(b),hashlib.sha256(b).hexdigest())
                if kind=="LICENSE" and found!=JAVAPOET_LICENSE:
                    raise Refused(reason)
                expected[kind+".txt"]=found
        verify_notices(folder,expected,reason)
    except (OSError,RuntimeError,ValueError,KeyError,BadZipFile):
        raise Refused(reason) from None


def commons_io_notices(folder, data):
    # The exact pinned publisher payload anchors its original legal bytes.
    # No independent sidecar substitution, unpacking, evaluation or fallback.
    names=("LICENSE.txt","NOTICE.txt")
    reason="COMMONS_IO_CHECKOUT_NOTICE_REFUSED"
    try:
        checked={}
        with ZipFile(BytesIO(data)) as blob:
            entries=blob.namelist()
            for name in names:
                inner="META-INF/"+name
                if entries.count(inner)!=1:
                    raise Refused(reason)
                info=blob.getinfo(inner)
                if info.is_dir() or not 1<=info.file_size<=32768:
                    raise Refused(reason)
                with blob.open(info) as handle:
                    body=handle.read(info.file_size+1)
                if len(body)!=info.file_size or b"Apache" not in body or (name=="LICENSE.txt" and b"Version 2.0" not in body):
                    raise Refused(reason)
                checked[name]=(len(body),hashlib.sha256(body).hexdigest())
        verify_notices(folder,checked,reason)
    except (ValueError,RuntimeError,KeyError,OSError,BadZipFile):
        raise Refused(reason) from None


def activation_api_notices(folder,data):
    # Exact notices from the publisher API archive, not another component.
    # The checked binary SHA guards the archive before we reach this check.
    reason="ACTIVATION_CHECKOUT_NOTICE_REFUSED"
    expected = {
        "LICENSE.md": (1638,"87eba02f8a415f1a25de6ca3ac6b5c77eb33f33f00ae5a5f9d6ee963147f7956"),
        "NOTICE.md": (896,"68876f7ca9d96cf89d45b067844ed727e0d1c19a2b0b05e1a5ca83dd0b5f12b2"),
    }
    try:
        with ZipFile(BytesIO(data)) as blob:
            for name,(size,pin) in expected.items():
                inner="META-INF/"+name
                if blob.namelist().count(inner)!=1:raise Refused(reason)
                z=blob.getinfo(inner)
                if z.is_dir() or z.file_size!=size:raise Refused(reason)
                with blob.open(z) as f:body=f.read(size+1)
                if len(body)!=size or hashlib.sha256(body).hexdigest()!=pin:raise Refused(reason)
        verify_notices(folder,expected,reason)
    except (ValueError,RuntimeError,KeyError,OSError,BadZipFile):
        raise Refused(reason) from None


def jaxb_notices(folder, data, coordinate):
    reason = "JAXB_CHECKOUT_NOTICE_REFUSED"
    expected = JAXB_RIGHTS[coordinate]
    try:
        if coordinate not in MAVEN_ONLY:
            with ZipFile(BytesIO(data)) as blob:
                for leaf in ("LICENSE.md", "NOTICE.md"):
                    size, pin = expected[leaf]
                    name = "META-INF/" + leaf
                    if blob.namelist().count(name) != 1:
                        raise Refused(reason)
                    info = blob.getinfo(name)
                    if info.is_dir() or info.file_size != size:
                        raise Refused(reason)
                    with blob.open(info) as handle:
                        body = handle.read(size + 1)
                    if len(body) != size or hashlib.sha256(body).hexdigest() != pin:
                        raise Refused(reason)
        verify_notices(folder, expected, reason)
    except (ValueError, RuntimeError, KeyError, OSError, BadZipFile):
        raise Refused(reason) from None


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
        if coordinate == OKHTTP_COORD:
            verify_notices(path.parent, OKHTTP_RIGHTS, "OKHTTP_CHECKOUT_NOTICE_REFUSED")
        if coordinate == DOH_COORD:
            verify_notices(path.parent, DOH_RIGHTS, "DOH_CHECKOUT_NOTICE_REFUSED")
        if coordinate == LOGGING_COORD:
            verify_notices(path.parent, LOGGING_RIGHTS, "LOGGING_CHECKOUT_NOTICE_REFUSED")
        if coordinate == OKIO_COORD:
            verify_notices(path.parent, OKIO_RIGHTS, "OKIO_CHECKOUT_NOTICE_REFUSED")
        if coordinate == KOTLIN_COORD:
            verify_notices(path.parent, KOTLIN_RIGHTS, "KOTLIN_CHECKOUT_NOTICE_REFUSED")
        if coordinate == GUAVA_COORD:
            verify_notices(path.parent, GUAVA_RIGHTS, "GUAVA_CHECKOUT_NOTICE_REFUSED")
        if coordinate == ACTIVATION_COORD:
            activation_api_notices(path.parent,data)
        if coordinate in JAXB_RIGHTS:
            jaxb_notices(path.parent,data,coordinate)
        if coordinate == ISTACK_COORD:
            verify_notices(path.parent, ISTACK_RIGHTS, "ISTACK_CHECKOUT_NOTICE_REFUSED")
        if coordinate == JUNIVERSALCHARDET_COORD:
            juniversalchardet_rights(path.parent)
        if coordinate == JAVAPOET_COORD:
            javapoet_notices(path.parent,data)
        if coordinate == COMMONS_IO_COORD:
            commons_io_notices(path.parent,data)
        return data
    except FileNotFoundError:
        raise Refused("JUPNP_CHECKOUT_REQUIRED") from None
    except (OSError, RuntimeError):
        raise Refused("JUPNP_CHECKOUT_PATH_REFUSED") from None
