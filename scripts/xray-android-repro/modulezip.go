// SPDX-License-Identifier: GPL-3.0-only

// Generate the file-proxy entry for the approved project source snapshot.
// Third-party modules are never packaged here.
package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"golang.org/x/mod/module"
	"golang.org/x/mod/sumdb/dirhash"
	modzip "golang.org/x/mod/zip"
)

const project = "github.com/rileyaaa/fingmi593/native-bridge"
const version = "v0.0.0-20261209144147-390e5b5056fe"

func must(err error) {
	if err != nil {
		panic(err)
	}
}

func main() {
	if len(os.Args) != 3 {
		panic("usage: modulezip verified-native-source local-file-proxy")
	}
	src, proxy := os.Args[1], os.Args[2]
	stamp, err := module.PseudoVersionTime(version)
	must(err)
	ep, err := module.EscapePath(project)
	must(err)
	ev, err := module.EscapeVersion(version)
	must(err)
	mod, err := os.ReadFile(filepath.Join(src, "go.mod"))
	must(err)
	if !strings.HasPrefix(string(mod), "module "+project+"\n") {
		panic("unexpected native source module")
	}
	dir := filepath.Join(proxy, ep, "@v")
	must(os.MkdirAll(dir, 0700))
	prefix := filepath.Join(dir, ev)
	w, err := os.OpenFile(prefix+".zip", os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
	must(err)
	must(modzip.CreateFromDir(w, module.Version{Path: project, Version: version}, src))
	must(w.Close())
	must(os.WriteFile(prefix+".mod", mod, 0600))
	b, err := json.Marshal(struct {
		Version string
		Time    time.Time
	}{version, stamp})
	must(err)
	must(os.WriteFile(prefix+".info", b, 0600))
	must(os.WriteFile(filepath.Join(dir, "list"), []byte(version+"\n"), 0600))
	zh, err := dirhash.HashZip(prefix+".zip", dirhash.Hash1)
	must(err)
	mh, err := dirhash.Hash1([]string{"go.mod"}, func(string) (io.ReadCloser, error) {
		return os.Open(prefix + ".mod")
	})
	must(err)
	fmt.Printf("%s %s %s\n%s %s/go.mod %s\n", project, version, zh, project, version, mh)
}
