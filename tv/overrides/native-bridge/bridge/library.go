// SPDX-License-Identifier: GPL-3.0-only
package bridge

import (
	"encoding/json"
	"errors"
	"strings"
	"sync"

	"github.com/xtls/libxray/xray"
	"github.com/xtls/xray-core/core"
)

const session = "fingmi-tv-session"
const deny = "fingmi-tv-deny"
const dnsTag = "fingmi-tv-dns"

var guard sync.Mutex
var currentOwner int64

type profile struct {
	udp, fragment   bool
	login, password string
	httpPort        int
}

func configuration(link, pin string, port int, schemaOnly bool) (string, error) {
	return withProfile(link, pin, port, schemaOnly, profile{})
}

func withProfile(link, pin string, port int, schemaOnly bool, opts profile) (string, error) {
	if port < 1024 || port > 65535 {
		return "", errors.New("INVALID_LOCAL_PORT")
	}
	selected, err := convertLink(link, pin, schemaOnly)
	if err != nil {
		return "", err
	}
	selected["tag"] = session
	selected["targetStrategy"] = "ForceIP"
	if stream, ok := selected["streamSettings"].(map[string]any); ok {
		if socket, ok := stream["sockopt"].(map[string]any); ok {
			socket["domainStrategy"] = "AsIs"
		}
	}
	// Match RemoteMediaAddress's literal gate after DNS resolution too.
	// In particular, non-global IPv6 and documentation/transition ranges must
	// not become reachable merely because the input was a hostname.
	denyLocal := []string{
		"0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
		"169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24",
		"192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24",
		"203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
		"::/3", "4000::/2", "8000::/1", // complement of global-unicast 2000::/3
		"2001::/23", "2001:db8::/32", "2002::/16",
	}
	if opts.fragment {
		tlsFragment(selected)
	}
	sock := doc{"udp": opts.udp}
	inbounds := []doc{{"tag": "fingmi-local", "listen": "127.0.0.1", "port": port, "protocol": "socks", "settings": sock}}
	if opts.login != "" && opts.password != "" {
		accounts := []doc{{"user": opts.login, "pass": opts.password}}
		sock["auth"] = "password"
		sock["accounts"] = accounts
		if opts.httpPort != 0 {
			if opts.httpPort < 1024 || opts.httpPort > 65535 || opts.httpPort == port {
				return "", errors.New("INVALID_LOCAL_PORT")
			}
			inbounds = append(inbounds, doc{"tag": "fingmi-http", "listen": "127.0.0.1", "port": opts.httpPort, "protocol": "http", "settings": doc{"accounts": accounts}})
		}
	}
	// Preserve the 563/590 playback-owned DNS route: no system/default
	// resolver fallback for proxied media. These fixed public resolver
	// addresses and rejected-answer ranges are inherited, not a new service.
	servers := []doc{}
	for _, address := range []string{"https://1.1.1.1/dns-query", "https://8.8.8.8/dns-query", "tcp://1.1.1.1:53", "tcp://8.8.8.8:53"} {
		servers = append(servers, doc{"address": address, "unexpectedIPs": denyLocal})
	}
	mediaTags := []string{"fingmi-local", "fingmi-http"}
	cfg := doc{
		"log":       doc{"loglevel": "none"},
		"inbounds":  inbounds,
		"outbounds": []doc{selected, {"tag": deny, "protocol": "blackhole"}},
		"dns": doc{"tag": dnsTag, "queryStrategy": "UseIP", "enableParallelQuery": true, "servers": servers},
		"routing": doc{"domainStrategy": "IPOnDemand", "rules": []doc{
			{"type": "field", "inboundTag": []string{dnsTag}, "outboundTag": session},
			{"type": "field", "inboundTag": mediaTags, "domain": []string{"localhost", "domain:localhost", "regexp:.*\\.localhost$", "regexp:.*\\.local$"}, "outboundTag": deny},
			{"type": "field", "inboundTag": mediaTags, "ip": denyLocal, "outboundTag": deny},
			{"type": "field", "inboundTag": mediaTags, "network": "tcp,udp", "outboundTag": session},
		}},
	}
	b, err := json.Marshal(cfg)
	if err != nil {
		return "", errors.New("CONFIG_ENCODING_FAILED")
	}
	return string(b), nil
}

// Check is offline and does not start a listener. The placeholder used to
// validate legacy trust settings is never used by Start.
func Check(link, verifiedPin string) error {
	return CheckOptions(link, verifiedPin, false, false)
}

func CheckOptions(link, verifiedPin string, udp, fragment bool) error {
	config, err := withProfile(link, verifiedPin, 20480, true, profile{udp: udp, fragment: fragment})
	if err != nil {
		return err
	}
	if _, err = core.LoadConfig("json", strings.NewReader(config)); err != nil {
		return errors.New("CONFIG_REJECTED")
	}
	return nil
}

// Start binds only loopback and only a validated single-link configuration.
func Start(owner int64, link, verifiedPin string, port, httpPort int, login, password string, udp, fragment bool) error {
	if len(login) < 16 || len(login) > 64 || len(password) < 24 || len(password) > 64 {
		return errors.New("LOCAL_SESSION_AUTH_REQUIRED")
	}
	guard.Lock()
	defer guard.Unlock()
	if owner <= 0 || currentOwner != 0 {
		return errors.New("STALE_OR_BUSY")
	}
	config, err := withProfile(link, verifiedPin, port, false, profile{udp: udp, fragment: fragment, login: login, password: password, httpPort: httpPort})
	if err != nil {
		return err
	}
	if xray.RunXray(config) != nil {
		return errors.New("CORE_START_FAILED")
	}
	currentOwner = owner
	return nil
}

func Stop(owner int64) error {
	guard.Lock()
	defer guard.Unlock()
	if owner == 0 || owner != currentOwner {
		return errors.New("STALE_OWNER")
	}
	err := xray.StopXray()
	currentOwner = 0
	if err != nil {
		return errors.New("CORE_STOP_FAILED")
	}
	return nil
}

// NeedsCertificateTrust distinguishes an accepted legacy draft from a runnable profile.
func NeedsCertificateTrust(link, verifiedPin string) (bool, error) {
	_, err := convertLink(link, verifiedPin, false)
	if errors.Is(err, trustNeeded) {
		return true, nil
	}
	return false, err
}

func Version() string { return xray.XrayVersion() }

func tlsFragment(selected doc) {
	stream, ok := selected["streamSettings"].(map[string]any)
	if !ok {
		return
	}
	security, _ := stream["security"].(string)
	if security != "tls" && security != "reality" {
		return
	}
	network, _ := stream["network"].(string)
	switch network {
	case "", "tcp", "raw", "ws", "websocket", "httpupgrade", "grpc":
	case "xhttp", "splithttp":
		if t, ok := stream["tlsSettings"].(map[string]any); ok {
			if proto, ok := t["alpn"].([]any); ok && len(proto) == 1 && proto[0] == "h3" {
				return
			}
		}
	default:
		return
	}
	mask, _ := stream["finalmask"].(map[string]any)
	if mask == nil {
		mask = doc{}
	}
	old, _ := mask["tcp"].([]any)
	for _, item := range old {
		if d, ok := item.(map[string]any); ok && d["type"] == "fragment" {
			return
		}
	}
	mask["tcp"] = append([]any{doc{"type": "fragment", "settings": doc{"packets": "tlshello", "length": "80-120", "delay": "5-10"}}}, old...)
	stream["finalmask"] = mask
}
