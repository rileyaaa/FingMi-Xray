import io.antmedia.rtmp_client.RTMPMuxer;
import io.antmedia.rtmp_client.RtmpClient;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;

class RtmpIdleCheck {
    public static void main(String[] args) throws Exception {
        for (int n = 0; n < 100; n++) {
            var item = new RtmpClient();
            if (item.isConnected()) throw new AssertionError();
            item.close();
            item.close();
            if (item.isConnected()) throw new AssertionError();
        }
        var mux = new RTMPMuxer();
        for (int flags : new int[]{0, 1, 4, 5}) {
            Path path = Files.createTempFile(Path.of("."), "local-", ".flv");
            mux.file_open(path.toString());
            try {
                mux.write_flv_header((flags & 4) != 0, (flags & 1) != 0);
            } finally {
                mux.file_close();
            }
            if (!Arrays.equals(Files.readAllBytes(path),
                    new byte[]{'F', 'L', 'V', 1, (byte) flags, 0, 0, 0, 9, 0, 0, 0, 0})) throw new AssertionError();
        }
        System.out.println("RTMP_IDLE native loader and repeated close 100/100; real FLV headers 4/4; no URL or socket");
    }
}
