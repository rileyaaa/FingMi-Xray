#!/usr/bin/env bash
# Exercise an already verified local SDK. Does not fetch or modify the SDK.
set -euo pipefail
if [[ $# != 2 || ! -x "$1/bin/javac" || ! -x "$1/bin/keytool" || ! -f "$1/lib/modules" || -e "$2" ]]; then
  echo 'usage: bash scripts/fingmi593-jbr21-smoke.sh <trusted-local-JBR-SDK> <fresh-output-dir>' >&2
  exit 2
fi
jdk=$(cd "$1" && pwd -P)
if ! grep -Fxq 'IMPLEMENTOR="JetBrains s.r.o."' "$jdk/release" || ! grep -Fxq 'JAVA_VERSION="21.0.13.1"' "$jdk/release"; then
  echo 'Wrong SDK for the source-built 21.0.13.1 checkpoint.' >&2
  exit 2
fi
mkdir -m 700 -- "$2"
out=$(cd "$2" && pwd -P)
cat > "$out/JbrSdkSmoke.java" <<'JAVA'
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import javax.imageio.ImageIO;

class JbrSdkSmoke {
    record RuntimeReceipt(int feature, String vendor) { }
    public static void main(String[] args) throws Exception {
        var runtime = new RuntimeReceipt(Runtime.version().feature(), System.getProperty("java.vendor"));
        if (!new RuntimeReceipt(21, "JetBrains s.r.o.").equals(runtime)) throw new AssertionError(runtime);
        var image = new BufferedImage(13, 7, BufferedImage.TYPE_INT_RGB);
        for (int y = 0; y < 7; y++) for (int x = 0; x < 13; x++)
            image.setRGB(x, y, x * 11 << 16 | y * 19 << 8 | 64);
        var encoded = new ByteArrayOutputStream();
        if (!ImageIO.write(image, "JPEG", encoded)) throw new AssertionError("JPEG writer unavailable");
        var decoded = ImageIO.read(new ByteArrayInputStream(encoded.toByteArray()));
        if (decoded == null || decoded.getWidth() != 13 || decoded.getHeight() != 7 || encoded.size() <= 100)
            throw new AssertionError("JPEG encode/decode failed");
        System.out.println(runtime + " | headless JPEG encode/decode: " + encoded.size() + " bytes, 13x7");
    }
}
JAVA
"$jdk/bin/javac" --release 21 -d "$out" "$out/JbrSdkSmoke.java"
"$jdk/bin/java" -Djava.awt.headless=true -cp "$out" JbrSdkSmoke
# Match only the public SDK default trust store; no project/system keys are read.
"$jdk/bin/keytool" -list -cacerts -storepass changeit > "$out/default-cacerts.txt"
if grep -Eiq 'emsign|comodoaaa' "$out/default-cacerts.txt"; then
  echo 'Default SDK trust store contains an alias from the JetBrains advisory.' >&2
  exit 1
fi
printf 'Default SDK trust store: public advisory alias check passed\n'
cd "$jdk"
sha256sum bin/java bin/javac release lib/modules lib/server/libjvm.so lib/libjavajpeg.so lib/security/cacerts
