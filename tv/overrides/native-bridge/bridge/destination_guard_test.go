// SPDX-License-Identifier: GPL-3.0-only
package bridge

import (
 "encoding/json"
 "net/netip"
 "testing"
)

// Mirror the current Java URL-literal boundary for DNS-returned destinations.
// This is a configuration-only test: no DNS resolution or listener is started.
func TestResolvedDestinationMatchesPublicURLBoundary(t *testing.T) {
 body, err := withProfile("vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:443?security=tls&sni=example.com&type=tcp", "", 20480, false, profile{})
 if err != nil { t.Fatal(err) }
 var cfg doc
 if err := json.Unmarshal([]byte(body), &cfg); err != nil { t.Fatal(err) }
 rules := items(object(cfg["routing"])["rules"])
 var blocked []netip.Prefix
 for _, entry := range items(object(rules[2])["ip"]) {
  p, err := netip.ParsePrefix(text(entry)); if err != nil { t.Fatal(err) }; blocked=append(blocked,p)
 }
 allowed := func(s string) bool {
  ip:=netip.MustParseAddr(s)
  for _, p:=range blocked { if p.Contains(ip) { return false } }
  return true
 }
 for _, address := range []string{
  "0.0.0.0","10.0.0.1","100.64.0.1","100.127.255.255","127.0.0.1","169.254.0.1","172.16.0.1","172.31.255.255",
  "192.0.0.1","192.0.2.1","192.88.99.1","192.168.1.1","198.18.0.1","198.19.255.255","198.51.100.1","203.0.113.1","224.0.0.1","255.255.255.255",
  "::","::1","::ffff:127.0.0.1","64:ff9b::1","100::1","1fff:ffff::1","2001::1","2001:1ff:ffff::1","2001:db8::1","2002::1","2002:ffff::1","4000::1","8000::1","fc00::1","fec0::1","fe80::1","ff02::1",
 } {
  if allowed(address) { t.Errorf("reserved address not blocked: %s",address) }
 }
 for _, address := range []string{
  "1.1.1.1","8.8.8.8","100.63.255.255","100.128.0.0","172.15.255.255","172.32.0.0","192.0.1.1","192.0.3.1","192.88.98.255","192.88.100.0","198.17.255.255","198.20.0.0","223.255.255.255",
  "2000::1","2001:200::1","2001:4860:4860::8888","2003::1","2606:4700:4700::1111","3fff:ffff::1",
 } {
  if !allowed(address) { t.Errorf("current public URL policy unexpectedly blocked: %s",address) }
 }
}
