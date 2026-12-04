#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
engine="$root/datei_sortieren.sh"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
d="$tmp/undo"
mkdir -p "$d/Behalten/Leer"
printf one > "$d/one.jpg"
bash "$engine" "$d" >/dev/null
printf two > "$d/two.jpg"
bash "$engine" "$d" >/dev/null
bash "$engine" "$d" >/dev/null
bash "$engine" "$d" --undo >/dev/null
[[ -f "$d/two.jpg" && -f "$d/Bilder/one.jpg" && -d "$d/Behalten/Leer" ]]
bash "$engine" "$d" --undo >/dev/null
[[ -f "$d/one.jpg" && -d "$d/Behalten/Leer" ]]
printf pending > "$d/.sortier_log.txt.pending"
bash "$engine" "$d" --dry-run >/dev/null
[[ $(cat "$d/.sortier_log.txt.pending") == pending ]]
d="$tmp/duplicate"
mkdir -p "$d/a" "$d/b" "$d/Duplikate"
printf equal > "$d/a/photo 1.jpg"
printf equal > "$d/b/photo 1.jpg"
printf keep > "$d/Duplikate/photo 1.jpg"
printf '3\n' | bash "$engine" "$d" --duplikate --dry-run >/dev/null
[[ -f "$d/a/photo 1.jpg" && -f "$d/b/photo 1.jpg" ]]
printf '3\n' | bash "$engine" "$d" --duplikate
[[ $(cat "$d/Duplikate/photo 1.jpg") == keep ]]
[[ $(find "$d/Duplikate" -type f | wc -l) -eq 2 ]]
[[ $(find "$d/a" "$d/b" -type f | wc -l) -eq 1 ]]
d="$tmp/retry"
mkdir "$d"
printf first > "$d/a.jpg"
printf second > "$d/b.jpg"
bash "$engine" "$d" >/dev/null
printf conflict > "$d/a.jpg"
if bash "$engine" "$d" --undo >/dev/null; then exit 1; fi
[[ $(cat "$d/a.jpg") == conflict && $(cat "$d/b.jpg") == second ]]
mv "$d/a.jpg" "$d/conflict.jpg"
bash "$engine" "$d" --undo >/dev/null
[[ $(cat "$d/a.jpg") == first && $(cat "$d/conflict.jpg") == conflict ]]
echo "Undo, preview and duplicate tests passed."
