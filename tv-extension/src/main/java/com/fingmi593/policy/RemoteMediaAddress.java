package com.fingmi593.policy;

import java.net.Inet6Address;
import java.net.InetAddress;
import java.util.Locale;

/** Defensive URL-host gate, not DNS resolution. Xray separately checks the resolved destination. */
public final class RemoteMediaAddress {
    private RemoteMediaAddress() {}

    public static boolean isPublicTarget(String host) {
        if (host == null) return false;
        String name = host.toLowerCase(Locale.ROOT);
        if (name.endsWith(".")) name = name.substring(0, name.length() - 1);
        if (name.indexOf(':') >= 0) return globalIpv6(name);
        if (name.matches("[0-9.]+")) return globalIpv4(name);
        if (!name.matches("[a-z0-9-]+(\\.[a-z0-9-]+)+")) return false;
        return !(name.endsWith(".localhost") || name.endsWith(".local") || name.endsWith(".internal") ||
                name.endsWith(".lan") || name.endsWith(".intranet") || name.endsWith(".home") ||
                name.endsWith(".home.arpa") || name.endsWith(".test") ||
                name.endsWith(".example") || name.endsWith(".invalid") || name.endsWith(".onion"));
    }

    private static boolean globalIpv4(String name) {
        String[] parts = name.split("\\.", -1);
        if (parts.length != 4) return false;
        int[] ip = new int[4];
        for (int n=0;n<parts.length;n++) {
            if (parts[n].isEmpty() || parts[n].length()>3 || (parts[n].length()>1 && parts[n].charAt(0)=='0')) return false;
            ip[n]=Integer.parseInt(parts[n]); // the caller accepted ASCII digits only
            if (ip[n]>255) return false;
        }
        int a=ip[0], b=ip[1], c=ip[2];
        return !(a==0 || a==10 || a==127 || a>=224 ||
                a==100 && b>=64 && b<=127 || a==169 && b==254 ||
                a==172 && b>=16 && b<=31 ||
                a==192 && (b==168 || b==0 && (c==0 || c==2) || b==88 && c==99) ||
                a==198 && (b==18 || b==19 || b==51 && c==100) ||
                a==203 && b==0 && c==113);
    }

    private static boolean globalIpv6(String name) {
        if (!name.matches("[0-9a-f:.]+")) return false; // no scope or DNS name passed to this literal parser
        try {
            if (!(InetAddress.getByName(name) instanceof Inet6Address v6)) return false; // includes mapped IPv4
            byte[] ip = v6.getAddress();
            int a=ip[0]&255, b=ip[1]&255, c=ip[2]&255, d=ip[3]&255;
            return (a&0xe0)==0x20 && // global unicast only
                    !(a==0x20 && (b==0x02 || b==0x01 && (c<0x02 || (c==0x0d && d==0xb8))));
        } catch (Exception malformed) {
            return false;
        }
    }
}
