#!/bin/bash
set -euo pipefail
umask 077
if [ "$#" -ne 2 ]; then exit 2; fi
ref=$(cd -- "$1" && pwd -P)
sdk=$2
here=$(cd -- "$(dirname -- "$0")" && pwd -P)
test "$(sha256sum "$sdk" | cut -d' ' -f1)" = 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977
test "$(sha256sum "$ref/P05-input.mkv" | cut -d' ' -f1)" = 76c8677936fb2065b68946bb03000706a1e43c343a5a031afe5dda8be2f3e41f
python3 -I -B "$here/test-observe.py" "$ref"
cls=$(mktemp -d "${TMPDIR:-/tmp}/p05-class.XXXXXXXX")
trap 'rm -rf -- "$cls"' EXIT
python3 -I -B -c 'import sys,runpy; p=runpy.run_path(sys.argv[1]); result=p["stage"](sys.argv[2],sys.argv[3],scope=p["SCOPE"]); print("P05_EXACT_HELPER_SOURCE_TREE",len(result),"only WholeProof changed + exact P05 sources; original manifest same")'   "$here/project.py" "$ref/helper" "$cls/projected"
java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:all,-classfile,-options,-serial -Werror -cp "$sdk" -d "$cls" \
 "$cls/projected/"*.java "$here/P05Checks.java" "$here/PublicInfoJourneyHost.java" "$here/VisiblePlayerInfoHost.java"
java -cp "$cls:$sdk" org.fingmi593.wholeproof.P05Checks model
java -cp "$cls:$sdk" org.fingmi593.wholeproof.PublicInfoJourneyHost
java -cp "$cls:$sdk" org.fingmi593.wholeproof.VisiblePlayerInfoHost
/usr/bin/ffmpeg -hide_banner -loglevel error -threads 1 -i "$ref/P05-input.mkv" -an -f rawvideo -pix_fmt rgb24 - \
 | java -cp "$cls:$sdk" org.fingmi593.wholeproof.P05Checks h264
printf '%s\n' 'P05_ANDROID_REFERENCE API34 compiled public calls, API30 ART/build-tools/sign/install NOT_RUN'
