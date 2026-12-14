package androidx.media3.datasource;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Random;

public final class DiscVolumeCheck {
    private static int seeks;

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        Path base = Path.of(args[1]);
        for (String kind : new String[]{"bd", "dvd"}) {
            byte[] image = Files.readAllBytes(base.resolve(kind + ".iso"));
            byte[] full = Files.readAllBytes(base.resolve("full." + kind));
            byte[] small = Files.readAllBytes(base.resolve("small." + kind));
            check(image, -1, 2, full);
            check(image, 1, 1, small);
            check(image, 2, 2, full);
            rejected(image, 3);
            rejected(Files.readAllBytes(base.resolve("flag-" + kind + ".iso")), 1);
        }
        rejected(Files.readAllBytes(base.resolve("marker.iso")), 2);
        System.out.println("OPEN_DISC_UDF 6 real selections; full ordered bytes and " + seeks
                + " random reads; 5 unavailable/marked titles refused");
    }

    private static DiscVolume open(byte[] image, int select) throws IOException {
        return DiscVolume.open((at, dst, length) -> System.arraycopy(image, Math.toIntExact(at), dst, 0, length),
                image.length, select);
    }

    private static void rejected(byte[] image, int select) {
        byte[] output = new byte[16384];
        try (DiscVolume disc = open(image, select)) {
            disc.read(0, output, 0, output.length);
            throw new AssertionError("Invalid input accepted");
        } catch (IOException expected) {
            if (!Arrays.equals(output, new byte[output.length])) throw new AssertionError();
        }
    }

    private static void check(byte[] image, int selected, int expected, byte[] bytes) throws Exception {
        try (DiscVolume disc = open(image, selected)) {
            var menu = disc.editions();
            if (menu.size() != 2 || !menu.get(expected - 1).selected || menu.get(2 - expected).selected
                    || disc.size() != bytes.length) throw new AssertionError();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[4617];
            int n;
            while ((n = disc.read(out.size(), buf, 3, buf.length - 3)) != -1) out.write(buf, 3, n);
            if (!Arrays.equals(out.toByteArray(), bytes)) throw new AssertionError("Not the authored track");
            Random random = new Random(593);
            for (int i = 0; i < 500; i++) {
                int pos = random.nextInt(bytes.length);
                n = disc.read(pos, buf, 0, buf.length);
                if (n <= 0 || !Arrays.equals(buf, 0, n, bytes, pos, pos + n)) throw new AssertionError();
                seeks++;
            }
        }
    }
}
