#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
HOME=$tmp ./bin/reich-aur stats | grep -q "no database"
rm -rf "$tmp"
PYTHONPATH=. python3 -m unittest discover -s tests
echo "reich-aur smoke: ok"
