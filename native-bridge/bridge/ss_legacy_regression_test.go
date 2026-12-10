// SPDX-License-Identifier: GPL-3.0-only
package bridge

import (
	"encoding/base64"
	"errors"
	"net"
	"net/url"
	"strings"
	"testing"
)

func TestLegacySSLiteralDelimiter(t *testing.T) {
	for _, tc := range []struct {
		name, host, password string
	}{
		{"ipv4-basic", "192.0.2.31", "synthetic+:%41"},
		{"ipv4-embedded-at", "192.0.2.31", "synthetic@tag+:%41"},
		{"ipv6-multiple-at", "2001:db8::31", "@synthetic@tag+:%41@"},
		{"domain-unicode", "legacy.synthetic.invalid", "測試@synthetic+:%41"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			const method = "aes-128-gcm"
			ep := net.JoinHostPort(tc.host, "1443")
			old := "ss://" + base64.RawURLEncoding.EncodeToString([]byte(method+":"+tc.password+"@"+ep))
			user := base64.RawURLEncoding.EncodeToString([]byte(method + ":" + tc.password))
			modern := "ss://" + user + "@" + ep
			direct := (&url.URL{Scheme: "ss", Host: ep, User: url.UserPassword(method, tc.password)}).String()
			for _, test := range []struct{ name, suffix, pin string }{
				{"raw", "", ""},
				{"legacy-websocket-plugin-tls", "?" + url.Values{
					"plugin": {"v2ray-plugin;mode=websocket;tls;host=ws.synthetic.invalid;path=/old+stream"},
					"sni":    {"tls.synthetic.invalid"},
					"pcs":    {strings.Repeat("ab", 32)},
				}.Encode(), strings.Repeat("ab", 32)},
			} {
				t.Run(test.name, func(t *testing.T) {
					expected := ""
					for i, link := range []string{modern, direct, old} {
						uri := link + test.suffix + "#synthetic%3Fdisplay"
						got, e := convertLink(uri, "", false)
						if e != nil || Check(uri, "") != nil {
							t.Errorf("supported form %d rejected", i)
							continue
						}
						opts := object(got["settings"])
						if got["protocol"] != "shadowsocks" || text(opts["method"]) != method ||
							strings.Trim(text(opts["address"]), "[]") != tc.host || text(opts["password"]) != tc.password ||
							opts["port"] != float64(1443) {
							t.Error("authority, AEAD method or literal password changed")
						}
						stream := object(got["streamSettings"])
						if test.pin != "" {
							ws, tls := object(stream["wsSettings"]), object(stream["tlsSettings"])
							insecure, _ := tls["allowInsecure"].(bool)
							if text(stream["network"]) != "ws" || text(stream["security"]) != "tls" ||
								text(ws["host"]) != "ws.synthetic.invalid" || text(ws["path"]) != "/old+stream" ||
								text(tls["serverName"]) != "tls.synthetic.invalid" || text(tls["pinnedPeerCertSha256"]) != test.pin || insecure {
								t.Error("WebSocket/TLS plugin configuration or original verification flag changed")
							}
						}
						actual, e := configuration(uri, "", 20480, false)
						if e != nil {
							t.Fatalf("runtime configuration failed (%d)", i)
						}
						if i == 0 {
							expected = actual
						} else if actual != expected {
							t.Error("old and normalized forms differ in emitted native configuration")
						}
					}
				})
			}
		})
	}
}
func TestLegacySSMalformedAuthorityWithoutTLSChanges(t *testing.T) {
	for _, decoded := range []string{
		"aes-128-gcm:password", "aes-128-gcm:password@", "aes-128-gcm:@example.invalid:1443",
		"missing-colon@example.invalid:1443", ":password@example.invalid:1443",
		"aes-128-gcm:password@example.invalid:0", "aes-128-gcm:password@[2001:db8::31]",
		"aes-128-cfb:synthetic@example.invalid:1443",
	} {
		link := "ss://" + base64.RawURLEncoding.EncodeToString([]byte(decoded))
		if _, e := convertLink(link, "", false); !errors.Is(e, invalidLink) {
			t.Fatal("non-buildable old URI was not discarded")
		}
	}
}
