#!/bin/bash
# No runner or signing path in this host rehearsal.
set -euo pipefail
umask 077
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
local_classes=$(mktemp -d "${TMPDIR:-/tmp}/l05-facts.XXXXXXXX")
trap 'rm -rf -- "$local_classes"' EXIT
java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -encoding UTF-8 \
  -Xlint:all,-options -Werror -d "$local_classes" "$here/L05Facts.java" "$here/FactsTest.java"
java -cp "$local_classes" org.fingmi593.l05proof.FactsTest
python3 -I -B -u "$here/test-activation.py"
for name in release stock-ops journey hosted; do
  python3 -I -B -u "$here/test-$name.py"
done
