// SPDX-License-Identifier: GPL-3.0-only
package bridge

import (
	"encoding/json"
	"errors"
	"github.com/xtls/xray-core/core"
	"os"
	"reflect"
	"strings"
	"testing"
)

type shareCase struct {
	Id, Link, Protocol, Network, Security string
	Address, Fingerprint                  string
	GRPC, WS, Reality, Hysteria           map[string]any
	XHTTPFields                           map[string]any `json:"xhttp"`
	Password                              string
	MTU                                   int
	Headers                               []string `json:"kcp_headers"`
	Service                               string   `json:"service_name"`
	XHTTP                                 string   `json:"xhttp_mode"`
	Enroll                                bool     `json:"enrollment_required"`
}

func object(v any) doc {
	if d, ok := v.(doc); ok {
		return d
	}
	d, _ := v.(map[string]any)
	return d
}
func text(v any) string { s, _ := v.(string); return s }
func items(v any) []any { a, _ := v.([]any); return a }

func TestShares(t *testing.T) {
	b, err := os.ReadFile("testdata/shares.json")
	if err != nil {
		t.Fatal("missing table")
	}
	var cases []shareCase
	if json.Unmarshal(b, &cases) != nil || len(cases) != 44 {
		t.Fatal("expected historical sets (26 + 18) sanitized examples")
	}
	for _, c := range cases {
		t.Run(c.Id, func(t *testing.T) {
			// No test starts Core or contacts its fixture destination.
			if err := Check(c.Link, ""); err != nil {
				cfg, buildErr := configuration(c.Link, "", 20480, true)
				if buildErr == nil {
					_, detail := core.LoadConfig("json", strings.NewReader(cfg))
					t.Fatalf("core schema: %v; fixed synthetic-only detail: %v", err, detail)
				}
				t.Fatalf("core schema: %v", err)
			}
			pin := ""
			if c.Enroll {
				if _, err := convertLink(c.Link, "", false); !errors.Is(err, trustNeeded) {
					t.Fatal("runtime accepted unenrolled trust")
				}
				if needed, err := NeedsCertificateTrust(c.Link, ""); err != nil || !needed {
					t.Fatal("unenrolled draft not identified")
				}
				if Check(c.Link, "bad") == nil {
					t.Fatal("manually supplied invalid fingerprint hidden by synthetic validation pin")
				}
				pin = strings.Repeat("ab", 32)
			}
			ob, err := convertLink(c.Link, pin, false)
			if err != nil {
				t.Fatalf("compat projection: %v", err)
			}
			s := object(ob["streamSettings"])
			n, sec := text(s["network"]), text(s["security"])
			if n == "" {
				n = "raw"
			}
			if sec == "" {
				sec = "none"
			}
			if (n == "tcp" && c.Network == "raw") || (n == "mkcp" && c.Network == "kcp") || (n == "raw" && c.Network == "tcp") || (n == "xhttp" && c.Network == "splithttp") {
				n = c.Network
			}
			if ob["protocol"] != c.Protocol || n != c.Network || sec != c.Security {
				t.Fatalf("changed protocol / transport / security: %s/%s/%s", text(ob["protocol"]), n, sec)
			}
			if c.Address != "" && strings.Trim(text(object(ob["settings"])["address"]), "[]") != strings.Trim(c.Address, "[]") {
				t.Fatal("changed destination")
			}
			if c.Fingerprint != "" && text(object(s["tlsSettings"])["fingerprint"]) != c.Fingerprint {
				t.Fatal("changed TLS fingerprint selector")
			}
			for _, entry := range []struct {
				name        string
				expectation map[string]any
			}{
				{"grpcSettings", c.GRPC}, {"wsSettings", c.WS}, {"realitySettings", c.Reality}, {"hysteriaSettings", c.Hysteria}, {"xhttpSettings", c.XHTTPFields},
			} {
				got := object(s[entry.name])
				if got == nil && entry.name == "xhttpSettings" {
					got = object(s["splithttpSettings"])
				}
				for key, value := range entry.expectation {
					actual := got[key]
					// The official outbound marshaler omits protobuf's false
					// default for unary/gun gRPC; it is not multi-mode.
					if entry.name == "grpcSettings" && key == "multiMode" && actual == nil {
						actual = false
					}
					if !reflect.DeepEqual(actual, value) {
						t.Errorf("changed %s.%s", entry.name, key)
					}
				}
			}
			if c.Password != "" && text(object(ob["settings"])["password"]) != c.Password {
				t.Fatal("changed password quoting")
			}
			if c.Service != "" && text(object(s["grpcSettings"])["serviceName"]) != c.Service {
				t.Fatal("changed gRPC service")
			}
			if c.XHTTP != "" {
				mode := text(object(s["xhttpSettings"])["mode"])
				if mode == "" {
					mode = text(object(s["splithttpSettings"])["mode"])
				}
				if mode != c.XHTTP {
					t.Fatal("changed XHTTP mode")
				}
			}
			if c.MTU > 0 {
				v := object(s["kcpSettings"])["mtu"]
				switch q := v.(type) {
				case float64:
					v = int(q)
				}
				if v != c.MTU {
					t.Fatal("changed mKCP MTU")
				}
				var got []string
				if masks, ok := object(s["finalmask"])["udp"].([]doc); ok {
					for _, m := range masks {
						got = append(got, text(m["settings"].(doc)["header"]))
					}
				} else {
					for _, m := range items(object(s["finalmask"])["udp"]) {
						got = append(got, text(object(object(m)["settings"])["header"]))
					}
				}
				if !reflect.DeepEqual(got, c.Headers) {
					t.Fatal("changed mKCP masking order")
				}
			}
			if c.Enroll && (text(object(s["tlsSettings"])["pinnedPeerCertSha256"]) != pin || object(s["tlsSettings"])["allowInsecure"] == true) {
				t.Fatal("verified pin dropped or TLS weakened")
			}
		})
	}
}

func TestInvalid(t *testing.T) {
	for _, link := range []string{
		"", "https://example.invalid", "vmess://blank", "trojan://@example.invalid:0",
		"trojan://fake@example.invalid:443?insecure=maybe", "trojan://fake@example.invalid:443?pcs=123",
		"trojan://fake@example.invalid:443?type=kcp&headerType=undocumented",
		"trojan://fake@example.invalid:443?insecure=0&insecure=1", "ss://blank",
	} {
		if Check(link, "") == nil {
			t.Fatal("invalid fixture accepted")
		}
	}
}
