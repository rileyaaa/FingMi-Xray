package com.github.catvod.net;

import androidx.annotation.NonNull;

import com.github.catvod.bean.Doh;
import com.github.catvod.utils.Util;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Supplier;
import java.util.stream.Collectors;

import okhttp3.Dns;
import okhttp3.HttpUrl;
import okhttp3.OkHttpClient;
import okhttp3.dnsoverhttps.DnsOverHttps;

public class OkDns implements Dns {

    private final ConcurrentHashMap<String, String> map;
    private volatile Supplier<Doh> supplier;
    private volatile DnsOverHttps doh;
    private Supplier<DnsOverHttps> transport;
    private volatile boolean renewPending;

    public OkDns() {
        this.map = new ConcurrentHashMap<>();
    }

    public synchronized void setDoh(Doh item) {
        HttpUrl url = HttpUrl.parse(item.getUrl());
        List<InetAddress> hosts = url == null ? null : item.getHosts();
        Supplier<DnsOverHttps> factory = url == null ? null : () -> new DnsOverHttps.Builder()
                .client(new OkHttpClient()).url(url).bootstrapDnsHosts(hosts).build();
        this.doh = factory == null ? null : factory.get();
        this.transport = factory;
        this.renewPending = false;
        this.supplier = null;
    }

    // Rebuild only the transport. Map entries are configured aliases, not a
    // response cache. Never force Startup's lazy provider or host lookup on UI.
    void renewTransport() {
        renewPending = true;
    }

    public synchronized void setDoh(Supplier<Doh> supplier) {
        this.supplier = supplier;
    }

    public void clear() {
        map.clear();
    }

    public void addAll(List<String> hosts) {
        map.putAll(hosts.stream().filter(Objects::nonNull).map(host -> host.split("=", 2)).filter(splits -> splits.length == 2).collect(Collectors.toMap(s -> s[0].trim(), s -> s[1].trim(), (oldHost, newHost) -> newHost)));
    }

    private String get(String hostname) {
        String target = map.get(hostname);
        if (target != null) return target;
        for (Map.Entry<String, String> entry : map.entrySet()) if (Util.containOrMatch(hostname, entry.getKey())) return entry.getValue();
        return hostname;
    }

    @NonNull
    @Override
    public List<InetAddress> lookup(@NonNull String hostname) throws UnknownHostException {
        if (supplier != null || renewPending) initDoh();
        Dns resolver = doh;
        return (resolver != null ? resolver : Dns.SYSTEM).lookup(get(hostname));
    }

    private synchronized void initDoh() {
        if (supplier != null) setDoh(supplier.get());
        else if (renewPending) {
            if (transport != null) doh = transport.get();
            renewPending = false;
        }
    }
}
