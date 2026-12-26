// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.DataInputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;

/** Fixed synthetic RTSP peer. No media URL, user input, or remote connection. */
public final class TvRtspStreamCheck {
    private static void require(boolean valid) {
        if (!valid) throw new AssertionError("Unexpected fixture response");
    }

    private static void exchange(DataInputStream input, OutputStream output, String method,
                                 int seq, String extra) throws Exception {
        String track = seq == 3 ? "/trackID=0" : "";
        String command = method + " rtsp://media.invalid:8554/atlas-rtsp" + track
                + " RTSP/1.0\r\nCSeq: " + seq + "\r\n" + extra + "\r\n";
        output.write(command.getBytes(StandardCharsets.US_ASCII));
        output.flush();
        StringBuilder response = new StringBuilder();
        while (!response.toString().endsWith("\r\n\r\n")) {
            require(response.length() < 4096);
            response.append((char) input.readUnsignedByte());
        }
        require(response.toString().startsWith("RTSP/1.0 200 OK\r\nCSeq: " + seq + "\r\n"));
        if (seq == 2) {
            int start = response.indexOf("Content-Length: ");
            require(start >= 0);
            int size = Integer.parseInt(response.substring(start + 16, response.indexOf("\r\n", start)));
            require(size > 0 && size < 4096);
            byte[] body = new byte[size];
            input.readFully(body);
            require(new String(body, StandardCharsets.US_ASCII).contains("a=control:trackID=0"));
        }
    }

    public static void main(String[] args) throws Exception {
        try (var lease = new TvRtspLease(Integer.parseInt(args[0]),"Basic dHY6dHY=",()->true)) {
            var factory = lease.forItem(args[1]+"://media.invalid:8554/atlas-rtsp");
            try (var stream = factory.createSocket("media.invalid",8554)) {
                stream.setSoTimeout(3000);
                var input = new DataInputStream(stream.getInputStream());
                var out = stream.getOutputStream();
                exchange(input,out,"OPTIONS",1,"");
                exchange(input,out,"DESCRIBE",2,"Accept: application/sdp\r\n");
                exchange(input,out,"SETUP",3,"Transport: RTP/AVP/TCP;unicast;interleaved=0-1\r\n");
                exchange(input,out,"PLAY",4,"Session: 593001\r\n");
                int seq=1024, frames=0;
                while (frames < 24) {
                    require(input.readUnsignedShort()==0x2400);
                    int length=input.readUnsignedShort();
                    require(length>12 && length<=1400 && input.readUnsignedByte()==128);
                    int payload=input.readUnsignedByte();
                    require((payload&127)==96 && input.readUnsignedShort()==seq++);
                    require(input.readInt()==90000+frames*7500 && input.readInt()==0x593FA001);
                    byte[] nal=new byte[length-12];
                    input.readFully(nal);
                    if ((nal[0]&31)==28) {
                        if ((nal[1]&128)!=0) {
                            System.out.write(new byte[]{0,0,0,1});
                            System.out.write((nal[0]&224)|(nal[1]&31));
                        }
                        System.out.write(nal,2,nal.length-2);
                    } else {
                        System.out.write(new byte[]{0,0,0,1});
                        System.out.write(nal);
                    }
                    if ((payload&128)!=0) frames++;
                }
                System.out.flush();
                lease.close();
                require(stream.isClosed());
            }
        }
    }
}
