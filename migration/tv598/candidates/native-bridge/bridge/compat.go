// SPDX-License-Identifier: GPL-3.0-only
// Package bridge validates and adapts single share links for the TV application.
// It does not accept remote subscriptions, arbitrary Core configurations or public listeners.
package bridge

import (
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net"
	"net/url"
	"strconv"
	"strings"
	"unicode"

	"github.com/xtls/libxray/share"
)

type doc map[string]any

var (
	invalidLink  = errors.New("INVALID_LINK")
	unsupported  = errors.New("UNSUPPORTED_LINK")
	trustNeeded  = errors.New("CERTIFICATE_TRUST_REQUIRED")
	invalidTrust = errors.New("INVALID_CERTIFICATE_PIN")
)

func b64(text string) ([]byte, error) {
	for _, enc := range []*base64.Encoding{base64.RawStdEncoding, base64.RawURLEncoding, base64.StdEncoding, base64.URLEncoding} {
		if b, err := enc.DecodeString(text); err == nil {
			return b, nil
		}
	}
	return nil, invalidLink
}

func trueFlag(s string) (bool, bool) {
	switch strings.ToLower(s) {
	case "", "0", "false":
		return false, true
	case "1", "true":
		return true, true
	default:
		return false, false
	}
}

func verifyPin(pin string) bool {
	p, err := hex.DecodeString(pin)
	return err == nil && len(p) == 32
}

type legacyKCP struct{ header, seed string }

func vmessURI(raw string) (string, error) {
	// QR exports predating the URI format contain Base64'd JSON. No arbitrary
	// Xray config is accepted; the known scalar settings are selected explicitly.
	body := strings.TrimPrefix(raw, "vmess://")
	if strings.Contains(body, "@") {
		return raw, nil
	}
	data, err := b64(body)
	if err != nil {
		return "", invalidLink
	}
	var fields map[string]json.RawMessage
	if json.Unmarshal(data, &fields) != nil {
		return "", invalidLink
	}
	prop := func(k string) string {
		value := fields[k]
		var text string
		if json.Unmarshal(value, &text) == nil {
			return text
		}
		var number json.Number
		if json.Unmarshal(value, &number) == nil {
			return string(number)
		}
		return ""
	}
	if aid := prop("aid"); aid != "" && aid != "0" {
		return "", unsupported
	}
	port, err := strconv.ParseUint(prop("port"), 10, 16)
	if err != nil || port == 0 || prop("id") == "" || prop("add") == "" {
		return "", invalidLink
	}
	candidate := &url.URL{Scheme: "vmess", User: url.User(prop("id")), Host: net.JoinHostPort(strings.Trim(prop("add"), "[]"), strconv.FormatUint(port, 10))}
	q := url.Values{}
	set := func(key, value string) {
		if value != "" {
			q.Set(key, value)
		}
	}
	netw := strings.ToLower(prop("net"))
	set("type", netw)
	set("encryption", prop("scy"))
	set("security", prop("tls"))
	set("sni", prop("sni"))
	set("fp", prop("fp"))
	set("alpn", prop("alpn"))
	set("headerType", prop("type"))
	switch netw {
	case "kcp", "mkcp":
		set("seed", prop("path"))
	case "grpc":
		set("serviceName", prop("path"))
		set("authority", prop("host"))
	default:
		set("host", prop("host"))
		set("path", prop("path"))
	}
	candidate.RawQuery = q.Encode()
	return candidate.String(), nil
}

func oldShadowsocks(raw string) (string, error) {
	text := strings.TrimPrefix(raw, "ss://")
	payload, suffix, fragment := text, "", ""
	if i := strings.Index(payload, "#"); i >= 0 {
		fragment = payload[i:]
		payload = payload[:i]
	}
	if i := strings.Index(payload, "?"); i >= 0 {
		suffix = payload[i:]
		payload = payload[:i]
	}
	if !strings.Contains(payload, "@") {
		decoded, err := b64(payload)
		if err != nil {
			return "", invalidLink
		}
		// The legacy full Base64 URI leaves '@' in the password unescaped.
		// Only the last '@' delimits the endpoint, as in legacy readers.
		authority := string(decoded)
		at := strings.LastIndexByte(authority, '@')
		if at < 0 {
			return "", invalidLink
		}
		method, password, sep := strings.Cut(authority[:at], ":")
		host := authority[at+1:]
		if !sep || method == "" || password == "" || host == "" {
			return "", invalidLink
		}
		normalized := &url.URL{Scheme: "ss", User: url.UserPassword(method, password), Host: host}
		raw = normalized.String() + suffix + fragment
	}
	return raw, nil
}

func convertLink(in, pin string, schemaOnly bool) (doc, error) {
	in = strings.TrimSpace(in)
	if in == "" || len(in) > 16384 || strings.IndexFunc(in, unicode.IsControl) >= 0 {
		return nil, invalidLink
	}
	var err error
	if strings.HasPrefix(in, "vmess://") {
		in, err = vmessURI(in)
	}
	if strings.HasPrefix(in, "ss://") {
		in, err = oldShadowsocks(in)
	}
	if err != nil {
		return nil, err
	}

	i := strings.Index(in, "://")
	if i <= 0 {
		return nil, invalidLink
	}
	scheme, body := strings.ToLower(in[:i]), in[i+3:]
	switch scheme {
	case "vmess", "vless", "trojan", "hy2", "hysteria2", "ss":
	default:
		return nil, unsupported
	}
	// Hysteria URI permits a comma-delimited authority port list. Keep that
	// part for the official converter, and manipulate only its query.
	body, _, _ = strings.Cut(body, "#") // a display label is not used in generated settings.
	authority, rawQ, _ := strings.Cut(body, "?")
	q, err := url.ParseQuery(rawQ)
	if err != nil {
		return nil, invalidLink
	}
	for _, values := range q {
		if len(values) != 1 {
			return nil, invalidLink
		}
	}
	network := strings.ToLower(q.Get("type"))
	tlsMode := q.Get("security")
	if tlsMode == "" && (scheme == "trojan" || scheme == "hy2" || scheme == "hysteria2") {
		tlsMode = "tls"
		q.Set("security", tlsMode)
	}
	needsPin := false
	for _, flag := range []string{"allowInsecure", "insecure", "skip-cert-verify", "skipCertVerify"} {
		on, valid := trueFlag(q.Get(flag))
		if !valid {
			return nil, invalidLink
		}
		needsPin = needsPin || on
		q.Del(flag)
	}
	if needsPin && tlsMode != "tls" {
		return nil, invalidTrust
	}
	whenMissing := q.Get("pcs") == ""
	if q.Get("pcs") != "" && !verifyPin(q.Get("pcs")) {
		return nil, invalidTrust
	}
	if needsPin && whenMissing {
		if schemaOnly && pin == "" {
			pin = strings.Repeat("ab", 32)
		}
		if pin == "" {
			return nil, trustNeeded
		}
		if !verifyPin(pin) {
			return nil, invalidTrust
		}
		q.Set("pcs", strings.ToLower(pin))
	} else if pin != "" && whenMissing && tlsMode == "tls" {
		if !verifyPin(pin) {
			return nil, invalidTrust
		}
		q.Set("pcs", strings.ToLower(pin))
	}
	if scheme != "hy2" && scheme != "hysteria2" {
		u, e := url.Parse(scheme + "://" + authority)
		if e != nil || u.User == nil || u.Hostname() == "" || u.User.Username() == "" {
			return nil, invalidLink
		}
		port, e := strconv.ParseUint(u.Port(), 10, 16)
		if e != nil || port == 0 {
			return nil, invalidLink
		}
	}
	legacy := legacyKCP{}
	if network == "kcp" || network == "mkcp" {
		legacy = legacyKCP{strings.ToLower(q.Get("headerType")), q.Get("seed")}
		if legacy.header == "wechat-video" {
			legacy.header = "wechat"
		}
		if legacy.header == "none" {
			legacy.header = ""
		}
		if q.Has("fm") && (q.Has("headerType") || q.Has("seed")) {
			return nil, unsupported
		}
	}
	if scheme == "ss" && q.Has("plugin") {
		parts := strings.Split(q.Get("plugin"), ";")
		if network != "" || len(parts) < 2 || parts[0] != "v2ray-plugin" {
			return nil, unsupported
		}
		for _, option := range parts[1:] {
			key, value, _ := strings.Cut(option, "=")
			switch key {
			case "mode":
				if value != "websocket" {
					return nil, unsupported
				}
			case "tls":
				q.Set("security", "tls")
			case "host", "path":
				q.Set(key, value)
			case "":
				continue
			default:
				return nil, unsupported
			}
		}
		q.Del("plugin")
		q.Set("type", "ws")
	}
	converted, err := share.ConvertShareLinksToXrayJson(scheme+"://"+authority+"?"+q.Encode(), "")
	if err != nil {
		return nil, invalidLink
	}
	var output struct{ Outbounds []doc }
	if json.Unmarshal(converted, &output) != nil || len(output.Outbounds) != 1 {
		return nil, invalidLink
	}
	outbound := output.Outbounds[0]
	stream, _ := outbound["streamSettings"].(map[string]any)
	if (network == "kcp" || network == "mkcp") && !q.Has("fm") {
		if stream == nil {
			return nil, invalidLink
		}
		if err := applyLegacyKCP(stream, legacy, q.Get("mtu")); err != nil {
			return nil, err
		}
	}
	if scheme == "trojan" { // Preserve one decoding step, including literal '+'.
		uri, e := url.Parse(scheme + "://" + authority)
		settings, ok := outbound["settings"].(map[string]any)
		if e != nil || uri.User == nil || !ok {
			return nil, invalidLink
		}
		auth := uri.User.Username()
		if p, ok := uri.User.Password(); ok {
			auth += ":" + p
		}
		if auth == "" {
			return nil, invalidLink
		}
		settings["password"] = auth
	}
	return outbound, nil
}

func applyLegacyKCP(stream doc, legacy legacyKCP, mtuValue string) error {
	// A paired legacy server expects payload masking before the old header.
	// Values are from the existing project acceptance cases, not made up defaults.
	sizes := map[string]int{"": 0, "srtp": 4, "utp": 4, "wireguard": 4, "dtls": 13, "wechat": 13}
	size, known := sizes[legacy.header]
	if !known {
		return unsupported
	}
	overhead := 6
	if legacy.seed != "" {
		overhead = 16
	}
	mtu := 1350
	if mtuValue != "" {
		var err error
		mtu, err = strconv.Atoi(mtuValue)
		if err != nil {
			return invalidLink
		}
	}
	mtu -= size + overhead
	if mtu < 576 {
		return invalidLink
	}
	mask := func(h, v string) doc { return doc{"type": "mkcp-legacy", "settings": doc{"header": h, "value": v}} }
	masks := []doc{mask("", legacy.seed)}
	if legacy.header != "" {
		masks = append(masks, mask(legacy.header, ""))
	}
	stream["finalmask"] = doc{"udp": masks}
	kcp, _ := stream["kcpSettings"].(map[string]any)
	if kcp == nil {
		kcp = doc{}
	}
	kcp["mtu"] = mtu
	stream["kcpSettings"] = kcp
	return nil
}
