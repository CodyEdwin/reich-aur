#!/bin/sh
# Install reich-aur into $PREFIX (default /usr/local).
set -eu
prefix=${PREFIX:-/usr/local}
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

install -d "$prefix/lib" "$prefix/bin"
rm -rf "$prefix/lib/reich_aur"
cp -R "$here/reich_aur" "$prefix/lib/reich_aur"
install -Dm755 "$here/bin/reich-aur" "$prefix/bin/reich-aur"

echo "installed reich-aur -> $prefix/bin/reich-aur"
echo "first run: reich-aur update   (needs python-ijson)"
