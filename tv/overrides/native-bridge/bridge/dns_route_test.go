// SPDX-License-Identifier: GPL-3.0-only
package bridge

import (
	"encoding/json"
	"reflect"
	"strings"
	"testing"

	"github.com/xtls/xray-core/core"
)

// Configuration-only contracts. They never start Core, open a listener or
// contact a resolver, node or media destination.
func TestPlaybackDNSOwnership(t *testing.T) {
	const share = "vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@example.com:443?security=tls&sni=example.com&type=tcp"
	for _, opts := range []profile{{}, {login: "synthetic-local-user", password: "synthetic-local-password-123", httpPort: 20481, udp: true}} {
		body, err := withProfile(share, "", 20480, false, opts)
		if err != nil { t.Fatal(err) }
		if _, err = core.LoadConfig("json", strings.NewReader(body)); err != nil {
			t.Fatalf("offline Core schema rejected generated fixture: %v", err)
		}
		var cfg doc
		if json.Unmarshal([]byte(body), &cfg) != nil { t.Fatal("invalid JSON") }
		dns := object(cfg["dns"])
		if text(dns["tag"]) != dnsTag || text(dns["queryStrategy"]) != "UseIP" || dns["enableParallelQuery"] != true {
			t.Fatal("missing playback DNS identity")
		}
		servers := items(dns["servers"])
		want := []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query", "tcp://1.1.1.1:53", "tcp://8.8.8.8:53"}
		if len(servers) != len(want) { t.Fatal("resolver set changed") }
		rules := items(object(cfg["routing"])["rules"])
		if len(rules) != 4 { t.Fatal("routing order changed") }
		first := object(rules[0])
		if text(first["outboundTag"]) != session || !reflect.DeepEqual(items(first["inboundTag"]), []any{dnsTag}) {
			t.Fatal("DNS left the selected proxy")
		}
		block := items(object(rules[2])["ip"])
		for i, server := range servers {
			d := object(server)
			if text(d["address"]) != want[i] || !reflect.DeepEqual(items(d["unexpectedIPs"]), block) || len(block) < 20 {
				t.Fatal("resolver answer policy not bound to destination policy")
			}
		}
		for _, index := range []int{1, 2} {
			rule := object(rules[index])
			if text(rule["outboundTag"]) != deny || !reflect.DeepEqual(items(rule["inboundTag"]), []any{"fingmi-local", "fingmi-http"}) {
				t.Fatal("SOCKS/HTTP route lacks the same destination guard")
			}
		}
		last := object(rules[3])
		if text(last["network"]) != "tcp,udp" || text(last["outboundTag"]) != session {
			t.Fatal("media route changed")
		}
		for _, outbound := range items(cfg["outbounds"]) {
			if text(object(outbound)["protocol"]) == "freedom" { t.Fatal("direct fallback added") }
		}
	}
}
