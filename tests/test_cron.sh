#!/usr/bin/env bash
# No system crontab is accessed. Only the fixture below is visible as crontab.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir "$tmp/one" "$tmp/two's files"
export CRON_FIXTURE="$tmp/schedule"
export PATH="$tmp:$PATH"
cat > "$tmp/crontab" <<'MOCK'
#!/usr/bin/env bash
case "$1" in
  -l) [[ -z ${FAIL_READ:-} ]] || { echo "read error" >&2; exit 1; }
      cat "$CRON_FIXTURE" ;;
  -)  [[ -z ${FAIL_WRITE:-} ]] || exit 1
      cat > "$CRON_FIXTURE" ;;
  *)  exit 1 ;;
esac
MOCK
chmod +x "$tmp/crontab"
[[ $(command -v crontab) == "$tmp/crontab" ]]
echo '15 10 * * * echo unrelated' > "$CRON_FIXTURE"
run() { bash "$root/datei_sortieren.sh" "$@" --json; }
run "$tmp/one" --cronjob 08:09
run "$tmp/two's files" --cronjob 12:15
run "$tmp/one" --cronjob 09:08
[[ $(wc -l < "$CRON_FIXTURE") == 3 ]]
grep -Fq '08 09 * * *' "$CRON_FIXTURE"
grep -Fq "'\\''s files'" "$CRON_FIXTURE"
listing=$(run --cronjob-list)
[[ $listing == *'09:08 Uhr'* && $listing == *'12:15 Uhr'* && $listing == *'"event":"cronjob"'* ]]
before=$(cat "$CRON_FIXTURE")
if FAIL_READ=yes run --cronjob-remove; then exit 1; fi
if FAIL_WRITE=yes run "$tmp/one" --cronjob 10:00; then exit 1; fi
[[ $(cat "$CRON_FIXTURE") == "$before" ]]
run --cronjob-remove
[[ $(cat "$CRON_FIXTURE") == '15 10 * * * echo unrelated' ]]
echo "Cron tests passed."
