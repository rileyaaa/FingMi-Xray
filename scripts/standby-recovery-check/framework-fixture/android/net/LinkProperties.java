// SPDX-License-Identifier: GPL-3.0-only
package android.net;
import java.net.InetAddress;
import java.util.List;
public record LinkProperties(List<InetAddress> getDnsServers,List<RouteInfo> getRoutes,String getInterfaceName) {}
