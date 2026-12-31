// SPDX-License-Identifier: GPL-3.0-only
package android.net;
public record RouteInfo(boolean isDefaultRoute,IpPrefix getDestination,java.net.InetAddress getGateway) {}
