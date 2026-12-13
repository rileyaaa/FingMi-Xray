// SPDX-License-Identifier: GPL-3.0-only
package android.net;
import java.net.InetAddress;
import java.util.List;
public record LinkProperties(List<InetAddress> getDnsServers,List<RouteInfo> getRoutes,String getInterfaceName,
                             List<LinkAddress> getLinkAddresses) {
    public LinkProperties(List<InetAddress> dns, List<RouteInfo> routes, String iface) {
        this(dns, routes, iface, List.of());
    }
}
