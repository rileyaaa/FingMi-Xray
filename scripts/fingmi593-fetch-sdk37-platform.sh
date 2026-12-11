#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
    printf 'Usage: %s <bootstrap-staging-directory>\n' "${0##*/}" >&2
    exit 2
fi

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
manifest="$script_dir/fingmi593-public-bootstrap.sha256"
relative_path=sdk/platform-37.0_r02.zip
destination="$1/$relative_path"
url='https://dl.google.com/android/repository/platform-37.0_r02.zip'
checksum=$(awk -v path="$relative_path" '
    $2 == path { print $1; matches++ }
    END { if (matches != 1) exit 1 }
' "$manifest")
[[ $checksum =~ ^[a-f0-9]{64}$ ]]

verify() {
    local actual
    actual=$(sha256sum < "$1") || return
    [[ ${actual%% *} == "$checksum" ]]
}

if [[ -f $destination ]] && verify "$destination"; then
    printf 'Verified %s\n' "$destination"
    exit 0
fi

mkdir -p -- "$(dirname -- "$destination")"
temporary=$(mktemp -- "${destination}.part.XXXXXXXX")
trap 'rm -f -- "$temporary"' EXIT

curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --connect-timeout 15 --max-time 180 --output "$temporary" -- "$url"
if ! verify "$temporary"; then
    printf 'SHA-256 mismatch for %s\n' "$relative_path" >&2
    exit 1
fi

mv -fT -- "$temporary" "$destination"
printf 'Downloaded and verified %s\n' "$destination"
