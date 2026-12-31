// SPDX-License-Identifier: GPL-3.0-only
// Package bridge validates and adapts single share links for the TV application.
// It does not accept remote subscriptions, arbitrary Core configurations or public listeners.
package bridge

import (
	"bytes"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"net"
	"net/url"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"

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

// Known client formats are normalized into the same single-node URI path. These
// adapters never fetch subscriptions or reinterpret arbitrary JSON Core configs.
func singleQuery(raw string) (url.Values, error) {
	q, err := url.ParseQuery(raw)
	if err != nil {
		return nil, invalidLink
	}
	for key, values := range q {
		if len(values) != 1 || !utf8.ValidString(key) || !utf8.ValidString(values[0]) ||
			strings.IndexFunc(key+values[0], unicode.IsControl) >= 0 {
			return nil, invalidLink
		}
	}
	return q, nil
}

func vmessURI(raw string) (string, error) {
	body, _, _ := strings.Cut(strings.TrimPrefix(raw, "vmess://"), "#")
	payload, rawQ, hasQuery := strings.Cut(body, "?")
	if strings.Contains(payload, "@") {
		return raw, nil
	}
	data, err := b64(payload)
	if err != nil || !utf8.Valid(data) {
		return "", invalidLink
	}
	if !strings.HasPrefix(strings.TrimSpace(string(data)), "{") {
		return rocketVmessURI(string(data), rawQ)
	}
	if hasQuery {
		return "", invalidLink
	} // No two conflicting sources of options.
	// JSON duplicate keys and malformed scalar fields must not silently drop TLS
	// restrictions, transport mode, or endpoint identity.
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return "", invalidLink
	}
	fields := map[string]json.RawMessage{}
	for decoder.More() {
		token, err = decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok {
			return "", invalidLink
		}
		if _, exists := fields[key]; exists {
			return "", invalidLink
		}
		var value json.RawMessage
		if decoder.Decode(&value) != nil {
			return "", invalidLink
		}
		fields[key] = value
	}
	token, err = decoder.Token()
	if err != nil || token != json.Delim('}') {
		return "", invalidLink
	}
	if _, err = decoder.Token(); err != io.EOF {
		return "", invalidLink
	}
	bad := false
	prop := func(k string) string {
		value, present := fields[k]
		if !present || bytes.Equal(value, []byte("null")) {
			return ""
		}
		var text string
		if json.Unmarshal(value, &text) == nil {
			if strings.IndexFunc(text, unicode.IsControl) >= 0 {
				bad = true
			}
			return text
		}
		var number json.Number
		if json.Unmarshal(value, &number) == nil && len(number) > 0 {
			return string(number)
		}
		if k == "insecure" {
			var flag bool
			if json.Unmarshal(value, &flag) == nil {
				return strconv.FormatBool(flag)
			}
		}
		bad = true
		return ""
	}
	if aid := prop("aid"); aid != "" && aid != "0" {
		return "", unsupported
	}
	port, err := strconv.ParseUint(prop("port"), 10, 16)
	id, host := prop("id"), prop("add")
	if err != nil || port == 0 || id == "" || host == "" {
		return "", invalidLink
	}
	candidate := &url.URL{Scheme: "vmess", User: url.User(id), Host: net.JoinHostPort(strings.Trim(host, "[]"), strconv.FormatUint(port, 10))}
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
	for _, key := range []string{"sni", "fp", "alpn", "insecure", "pcs", "vcn"} {
		set(key, prop(key))
	}
	switch netw {
	case "kcp", "mkcp":
		set("headerType", prop("type"))
		set("seed", prop("path"))
	case "grpc":
		mode := prop("type")
		if mode != "" && mode != "none" {
			set("mode", mode)
		}
		set("serviceName", prop("path"))
		set("authority", prop("host"))
	case "xhttp", "splithttp":
		mode := prop("type")
		if mode != "" && mode != "none" {
			set("mode", mode)
		}
		set("host", prop("host"))
		set("path", prop("path"))
	default:
		set("headerType", prop("type"))
		set("host", prop("host"))
		set("path", prop("path"))
	}
	if bad {
		return "", invalidLink
	}
	candidate.RawQuery = q.Encode()
	return candidate.String(), nil
}

func rocketVmessURI(decoded, rawQuery string) (string, error) {
	// Legacy Shadowrocket form: Base64(method:UUID@host:port)?obfs=... .
	// Only the documented interoperable raw / websocket variants are accepted.
	if strings.IndexFunc(decoded, unicode.IsControl) >= 0 {
		return "", invalidLink
	}
	credential, endpoint, ok := strings.Cut(decoded, "@")
	method, id, hasMethod := strings.Cut(credential, ":")
	host, port, err := net.SplitHostPort(endpoint)
	if !ok || !hasMethod || method == "" || id == "" || host == "" || err != nil {
		return "", invalidLink
	}
	number, err := strconv.ParseUint(port, 10, 16)
	if err != nil || number == 0 {
		return "", invalidLink
	}
	q, err := singleQuery(rawQuery)
	if err != nil {
		return "", err
	}
	for key := range q {
		switch key {
		case "remarks", "obfs", "obfsParam", "path", "tls", "peer", "sni", "fp", "alpn", "pcs", "vcn", "insecure", "allowInsecure", "skip-cert-verify", "skipCertVerify":
		default:
			return "", unsupported
		}
	}
	out := url.Values{"encryption": {method}}
	switch q.Get("obfs") {
	case "", "none":
		out.Set("type", "tcp")
		if q.Get("path") != "" || q.Get("obfsParam") != "" {
			return "", unsupported
		}
	case "websocket":
		out.Set("type", "ws")
		out.Set("host", q.Get("obfsParam"))
		out.Set("path", q.Get("path"))
	default:
		return "", unsupported
	}
	tls, valid := trueFlag(q.Get("tls"))
	if !valid {
		return "", invalidLink
	}
	if tls {
		out.Set("security", "tls")
	}
	if q.Get("peer") != "" && q.Get("sni") != "" && q.Get("peer") != q.Get("sni") {
		return "", invalidLink
	}
	sni := q.Get("sni")
	if sni == "" {
		sni = q.Get("peer")
	}
	if sni != "" {
		out.Set("sni", sni)
	}
	for _, key := range []string{"fp", "alpn", "pcs", "vcn", "insecure", "allowInsecure", "skip-cert-verify", "skipCertVerify"} {
		if q.Has(key) {
			out.Set(key, q.Get(key))
		}
	}
	uri := &url.URL{Scheme: "vmess", User: url.User(id), Host: net.JoinHostPort(host, strconv.FormatUint(number, 10)), RawQuery: out.Encode()}
	return uri.String(), nil
}

func normalizeSSPlugin(q url.Values) error {
	if !q.Has("plugin") {
		return nil
	}
	parts := strings.Split(q.Get("plugin"), ";")
	if q.Get("type") != "" || len(parts) < 2 || parts[0] != "v2ray-plugin" {
		return unsupported
	}
	seen := map[string]bool{}
	for _, option := range parts[1:] {
		if option == "" {
			continue
		}
		key, encoded, hasValue := strings.Cut(option, "=")
		if seen[key] {
			return invalidLink
		}
		seen[key] = true
		var value strings.Builder
		for i := 0; i < len(encoded); i++ {
			if encoded[i] == '\\' {
				i++
				if i >= len(encoded) || !strings.ContainsRune("\\=,", rune(encoded[i])) {
					return invalidLink
				}
			}
			value.WriteByte(encoded[i])
		}
		v := value.String()
		set := func(name, v string) error {
			if q.Has(name) && q.Get(name) != v {
				return invalidLink
			}
			q.Set(name, v)
			return nil
		}
		switch key {
		case "mode":
			if !hasValue || v != "websocket" {
				return unsupported
			}
		case "tls":
			if hasValue {
				return invalidLink
			}
			if err := set("security", "tls"); err != nil {
				return err
			}
		case "host", "path":
			if !hasValue {
				return invalidLink
			}
			if err := set(key, v); err != nil {
				return err
			}
		case "mux":
			if !hasValue || v != "0" {
				return unsupported
			} // exporter disables multiplexing
		default:
			return unsupported // e.g. custom CA and obfs-local need different implementations
		}
	}
	q.Del("plugin")
	q.Set("type", "ws")
	return nil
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
	q, err := singleQuery(rawQ)
	if err != nil {
		return nil, err
	}
	if scheme == "ss" {
		if err := normalizeSSPlugin(q); err != nil {
			return nil, err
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
