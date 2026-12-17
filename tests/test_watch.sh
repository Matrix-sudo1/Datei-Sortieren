#!/usr/bin/env bash
# Simulate inotify events, then a new file arriving during the polling fallback.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
d="$tmp/data"
mkdir -p "$tmp/bin" "$d/input" "$d/.git" "$d/Bilder"
printf existing > "$d/Bilder/done.jpg"
printf keep > "$d/input/existing.txt"
printf hidden > "$d/.git/index"
printf photo > "$d/input/photo.jpg"

cat > "$tmp/bin/inotifywait" <<'MOCK'
#!/usr/bin/env bash
folder="${@: -1}"
printf '%s|CLOSE_WRITE\n' "$folder/input/photo.jpg" "$folder/.git/index" "$folder/Bilder/done.jpg"
MOCK
cat > "$tmp/bin/sleep" <<'MOCK'
#!/usr/bin/env bash
if [[ ! -e $FIXTURE/sent ]]; then
  printf poll > "$FIXTURE/data/input/poll.pdf"
  touch "$FIXTURE/sent"
fi
exec /usr/bin/sleep "$@"
MOCK
chmod +x "$tmp/bin/"*
status=0
FIXTURE="$tmp" PATH="$tmp/bin:$PATH" timeout -k 2 6 bash "$root/datei_sortieren.sh" \
    "$d" --watch --unterordner --watch-interval 1 > "$tmp/log" 2>&1 || status=$?
[[ $status == 124 ]] || { cat "$tmp/log"; exit 1; }
[[ $(cat "$d/Bilder/photo.jpg") == photo ]]
[[ $(cat "$d/Dokumente/poll.pdf") == poll ]]
[[ $(cat "$d/.git/index") == hidden && $(cat "$d/input/existing.txt") == keep ]]
[[ $(cat "$d/Bilder/done.jpg") == existing ]]
bash "$root/datei_sortieren.sh" "$d" --undo >/dev/null
[[ -f $d/input/photo.jpg && -f $d/input/poll.pdf ]]

# Request cancellation after the first move is journalled.
cat > "$tmp/bin/sync" <<'MOCK'
#!/usr/bin/env bash
touch "$DATEI_SORTIERER_STOP"
MOCK
chmod +x "$tmp/bin/sync"
mkdir "$tmp/stop"
touch "$tmp/stop/1.txt" "$tmp/stop/2.txt"
status=0
DATEI_SORTIERER_STOP="$tmp/request" PATH="$tmp/bin:$PATH" bash "$root/datei_sortieren.sh" \
    "$tmp/stop" --json > "$tmp/result" || status=$?
[[ $status == 130 && -f $tmp/stop/Dokumente/1.txt && -f $tmp/stop/2.txt ]]
grep -q '"status":"cancelled"' "$tmp/result"
bash "$root/datei_sortieren.sh" "$tmp/stop" --undo >/dev/null
[[ -f $tmp/stop/1.txt && -f $tmp/stop/2.txt ]]
echo "Recursive watch, polling, cancellation and undo passed."
