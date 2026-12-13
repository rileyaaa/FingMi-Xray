// SPDX-License-Identifier: GPL-3.0-only
// Staged beside the locked bridge tests in a temporary Go-only module.
package bridge

import (
	"encoding/json"
	"os"
	"reflect"
	"strings"
	"testing"
)

func TestTVClipboard(t *testing.T) {
	golden, err := os.ReadFile("testdata/shares.json")
	var cases []shareCase
	if err != nil || json.Unmarshal(golden, &cases) != nil || len(cases) != 44 {
		t.Fatal("expected locked synthetic table")
	}
	expected := make(map[string]bool)
	for _, entry := range cases {
		if strings.HasPrefix(entry.Link, "vmess://") || entry.Id == "trojan-transport-ws" ||
			entry.Id == "trojan-password-fake%252Bpassword" || entry.Id == "vless-transport-grpc" {
			expected[entry.Link] = true
		}
	}
	rows, err := os.ReadFile("testdata/clipboard.tsv")
	if err != nil || len(expected) != 11 {
		t.Fatal("expected 11 handoff pairs")
	}
	qr, encoded := 0, 0
	for i, row := range strings.Split(strings.TrimSuffix(string(rows), "\n"), "\n") {
		original, wire, ok := strings.Cut(row, "\t")
		if !ok || !expected[original] {
			t.Fatalf("missing or duplicate fixture at row %d", i)
		}
		delete(expected, original)
		if strings.HasPrefix(original, "vmess://") && !strings.Contains(original, "@") {
			qr++
			if wire != original {
				t.Fatalf("changed Base64 payload at row %d", i)
			}
		} else {
			encoded++
			if !strings.Contains(original, "%") || wire != original+"#客廳 電視 📺 @ Taipei" {
				t.Fatalf("changed encoded URI at row %d", i)
			}
		}
		// Match the synthetic editor's pin and options. Nothing starts a Core.
		pin := strings.Repeat("ab", 32)
		if err := CheckOptions(wire, pin, false, true); err != nil {
			t.Fatalf("offline Core schema rejected handoff at row %d: %v", i, err)
		}
		if needs, err := NeedsCertificateTrust(wire, pin); err != nil || needs {
			t.Fatalf("unexpected trust receipt at row %d", i)
		}
		want, err := convertLink(original, pin, false)
		if err != nil {
			t.Fatalf("fixture conversion failed at row %d", i)
		}
		got, err := convertLink(wire, pin, false)
		if err != nil || !reflect.DeepEqual(got, want) {
			t.Fatalf("outbound mismatch at row %d", i)
		}
	}
	if qr != 7 || encoded != 4 || len(expected) != 0 {
		t.Fatal("incomplete handoff coverage")
	}
	t.Log("TV_GO_HANDOFF 11/11; QR=7 encoded=4; schema, trust and full outbound equality; no JNI or connection")
}
