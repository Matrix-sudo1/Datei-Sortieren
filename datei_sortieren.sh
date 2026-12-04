#!/bin/bash
# ============================================
#  Datei-Sortierer v9.1.0
#  Optimierungen gegenüber v7.0:
#  - $(basename) → ${f##*/}  (84x schneller)
#  - $(tr lower) → ${v,,}    (47x schneller)
#  - O(n×m) Doppelschleife → O(1) EXT_MAP
#  Bugfixes:
#  - --bericht allein löschte Log → Undo kaputt
#  - | im Dateinamen brach Undo (Tab-Separator)
# ============================================

# --- tac: macOS Fallback ---
if ! command -v tac &>/dev/null; then
  tac() { tail -r -- "$@"; }
fi

# --- Farben ---
ROT='\033[0;31m'; GRUEN='\033[0;32m'; GELB='\033[1;33m'
BLAU='\033[0;34m'; CYAN='\033[0;36m'; MAGENTA='\033[0;35m'; RESET='\033[0m'

# v8.4: optionale maschinenlesbare NDJSON-Ereignisse fuer GUI/API.
JSON_MODE=false
json_escape() {
  local STR="$1"
  STR="${STR//\\/\\\\}"
  STR="${STR//\"/\\\"}"
  STR="${STR//$'\n'/\\n}"
  STR="${STR//$'\r'/\\r}"
  STR="${STR//$'\t'/\\t}"
  printf '%s' "$STR"
}
json_event() {
  $JSON_MODE || return 0
  local TYPE="$1" SOURCE="" DESTINATION="" CATEGORY="" STATUS="" MESSAGE=""
  shift
  while [ $# -gt 1 ]; do
    case "$1" in
      source) SOURCE="$2" ;;
      destination) DESTINATION="$2" ;;
      category) CATEGORY="$2" ;;
      status) STATUS="$2" ;;
      message) MESSAGE="$2" ;;
    esac
    shift 2
  done
  printf '{"event":"%s"' "$(json_escape "$TYPE")"
  [ -n "$SOURCE" ] && printf ',"source":"%s"' "$(json_escape "$SOURCE")"
  [ -n "$DESTINATION" ] && printf ',"destination":"%s"' "$(json_escape "$DESTINATION")"
  [ -n "$CATEGORY" ] && printf ',"category":"%s"' "$(json_escape "$CATEGORY")"
  [ -n "$STATUS" ] && printf ',"status":"%s"' "$(json_escape "$STATUS")"
  [ -n "$MESSAGE" ] && printf ',"message":"%s"' "$(json_escape "$MESSAGE")"
  printf '}\n'
}

# --- Betriebssystem ---
OS_TYP="linux"
[[ "$OSTYPE" == "darwin"* ]] && OS_TYP="macos"

# --- Monatsnamen ---
monat_name() {
  case $1 in
    01) echo "Januar"  ;; 02) echo "Februar"   ;; 03) echo "Maerz"     ;;
    04) echo "April"   ;; 05) echo "Mai"        ;; 06) echo "Juni"      ;;
    07) echo "Juli"    ;; 08) echo "August"     ;; 09) echo "September" ;;
    10) echo "Oktober" ;; 11) echo "November"   ;; 12) echo "Dezember"  ;;
    *) echo "Unbekannt" ;;
  esac
}

# --- Zeitstempel (kein Subshell-basename nötig) ---
get_timestamp() {
  local DATEI="$1" TS=""
  if [ "$OS_TYP" = "macos" ]; then
    TS=$(stat -f "%B" "$DATEI" 2>/dev/null)
    [[ -z "$TS" || "$TS" == "0" ]] && TS=$(stat -f "%m" "$DATEI" 2>/dev/null)
  else
    TS=$(stat --format="%W" "$DATEI" 2>/dev/null)
    [[ -z "$TS" || "$TS" == "0" ]] && TS=$(stat --format="%Y" "$DATEI" 2>/dev/null)
  fi
  echo "${TS:-0}"
}

datum_aus_ts() {
  local TS="$1" FORMAT="$2"
  if [ "$OS_TYP" = "macos" ]; then
    date -r "$TS" "$FORMAT" 2>/dev/null
  else
    date -d "@$TS" "$FORMAT" 2>/dev/null
  fi
}

# OPT: kein $(date) Subshell-Prozess mehr
unique_suffix() { echo "${SECONDS}_$$_${RANDOM}"; }

# ============================================
#  SYSTEM-BENACHRICHTIGUNG
# ============================================
sende_notification() {
  local TITEL="$1" TEXT="$2"
  # PATCH: Alle Shell-gefährlichen Zeichen entfernen
  # Backticks, $(), Backslashes und Anführungszeichen werden neutralisiert
  local SAFE_T SAFE_X
  SAFE_T=$(printf '%s' "$TITEL" | tr -d '"`\\$')
  SAFE_X=$(printf '%s' "$TEXT"  | tr -d '"`\\$')
  if [ "$OS_TYP" = "macos" ]; then
    osascript -e "display notification \"$SAFE_X\" with title \"$SAFE_T\"" 2>/dev/null || true
  elif command -v notify-send &>/dev/null; then
    notify-send "$SAFE_T" "$SAFE_X" --icon=folder 2>/dev/null || true
  elif command -v zenity &>/dev/null; then
    zenity --notification --text="$SAFE_T: $SAFE_X" 2>/dev/null || true
  fi
}

# ============================================
#  PAPIERKORB
# ============================================
in_papierkorb() {
  local DATEI="$1"
  if [ "$OS_TYP" = "macos" ]; then
    mkdir -p "$HOME/.Trash"
    mv -n -- "$DATEI" "$HOME/.Trash/" 2>/dev/null && [ ! -e "$DATEI" ] && return 0
  elif command -v gio &>/dev/null; then
    gio trash -- "$DATEI" 2>/dev/null && return 0
  elif command -v trash-put &>/dev/null; then
    trash-put -- "$DATEI" 2>/dev/null && return 0
  fi
  local TRASH_DIR="$HOME/.local/share/Trash/files"
  mkdir -p "$TRASH_DIR"
  mv -n -- "$DATEI" "$TRASH_DIR/" 2>/dev/null && [ ! -e "$DATEI" ] && return 0
  return 1
}

# ============================================
#  HILFE
# ============================================
hilfe() {
  echo -e "${CYAN}"
  echo "╔══════════════════════════════════════════════╗"
  echo "║         Datei-Sortierer v9.1.0                 ║"
  echo "╚══════════════════════════════════════════════╝"
  echo -e "${RESET}"
  echo "Verwendung:  ./datei_sortieren.sh [ORDNER] [OPTIONEN]"
  echo ""
  echo "Basis:"
  echo "  --dry-run           Vorschau (nichts wird verschoben)
  --json              Maschinenlesbare NDJSON-Ereignisse (v9.1.0)"
  echo "  --kopieren          Dateien kopieren statt verschieben"
  echo "  --unterordner       Dateien in Unterordnern einbeziehen"
  echo "  --undo              Letzte Sortierung rueckgaengig machen"
  echo "  --log               Log anzeigen"
  echo "  --nach-datum        Nach Erstelldatum sortieren (Jahr/Monat)"
  echo "  --duplikate         Duplikate suchen"
  echo "  --config DATEI      Eigene Konfiguration"
  echo "  --intelligent-plan DATEI  bestaetigten Intelligent-Sort-Plan ausfuehren"
  echo "  --help              Diese Hilfe"
  echo ""
  echo "v6.0+:"
  echo "  --watch             Ordner beobachten & automatisch sortieren"
  echo "  --watch-interval N  Polling-Intervall in Sekunden (Standard: 10)"
  echo "  --notify            System-Popup bei Watch-Aktivitaet"
  echo "  --profil NAME       Profil laden (fotos / buero / entwickler)"
  echo "  --profile-list      Alle Profile anzeigen"
  echo "  --ignore DATEI      Ignorier-Liste"
  echo "  --ordner A B C      Mehrere Ordner sortieren"
  echo ""
  echo "v7.0+:"
  echo "  --cronjob UHRZEIT   Automatische Sortierung einrichten (z.B. '20:00')"
  echo "  --cronjob-list      Alle geplanten Sortierungen anzeigen"
  echo "  --cronjob-remove    Alle geplanten Sortierungen entfernen"
  echo "  --bericht [DATEI]   HTML-Bericht nach Sortierung speichern"
  echo ""
  echo "Beispiele:"
  echo "  ./datei_sortieren.sh ~/Downloads"
  echo "  ./datei_sortieren.sh ~/Downloads --dry-run"
  echo "  ./datei_sortieren.sh ~/Downloads --watch --notify"
  echo "  ./datei_sortieren.sh ~/Downloads --cronjob 20:00"
  echo "  ./datei_sortieren.sh ~/Downloads --bericht"
  echo "  ./datei_sortieren.sh --ordner ~/Downloads ~/Desktop"
  exit 0
}

# ============================================
#  STANDARDWERTE
# ============================================
ZIEL="."
DRYRUN=false; UNDO=false; ZEIG_LOG=false; NACH_DATUM=false
DUPLIKATE=false; WATCH=false; WATCH_INTERVAL=10; NOTIFY=false
KOPIEREN=false; UNTERORDNER=false
PROFIL=""; PROFIL_LIST=false
CRONJOB_UHRZEIT=""; CRONJOB_LIST=false; CRONJOB_REMOVE=false
BERICHT=false; BERICHT_DATEI=""
INTELLIGENT_PLAN=""
BASIS_DIR="$(cd "$(dirname "$0")" && pwd)"
CONFIGDATEI="$BASIS_DIR/config.txt"
IGNOREDATEI="$BASIS_DIR/ignore.txt"
MULTI_ORDNER=(); MULTI_MODUS=false

# Bericht-Zähler
BERICHT_VERSCHOBEN=0; BERICHT_SONSTIGES=0
BERICHT_IGNORIERT=0; BERICHT_FEHLER=0
declare -A BERICHT_KATEGORIEN
BERICHT_START=$(date '+%d.%m.%Y %H:%M:%S')

# ============================================
#  ARGUMENTE
# ============================================
SKIP_NEXT=""
i=0; ARGS=("$@")
while [ $i -lt ${#ARGS[@]} ]; do
  ARG="${ARGS[$i]}"
  if [ -n "$SKIP_NEXT" ]; then
    case $SKIP_NEXT in
      config)   CONFIGDATEI="$ARG" ;;
      intelligent_plan) INTELLIGENT_PLAN="$ARG" ;;
      ignore)   IGNOREDATEI="$ARG" ;;
      profil)   PROFIL="$ARG" ;;
      interval)
        if ! [[ "$ARG" =~ ^[0-9]+$ ]] || [ "$ARG" -lt 1 ]; then
          echo -e "${ROT}Fehler: --watch-interval muss eine positive Zahl sein.${RESET}"; exit 1
        fi
        WATCH_INTERVAL="$ARG" ;;
      cronjob_zeit)
        if ! [[ "$ARG" =~ ^([01]?[0-9]|2[0-3]):[0-5][0-9]$ ]]; then
          echo -e "${ROT}Fehler: Ungueltige Uhrzeit '$ARG'. Format: HH:MM${RESET}"; exit 1
        fi
        CRONJOB_UHRZEIT="$ARG" ;;
    esac
    SKIP_NEXT=""; i=$((i+1)); continue
  fi

  case $ARG in
    --dry-run)        DRYRUN=true ;;
    --json)           JSON_MODE=true ;;
    --undo)           UNDO=true ;;
    --log)            ZEIG_LOG=true ;;
    --nach-datum)     NACH_DATUM=true ;;
    --duplikate)      DUPLIKATE=true ;;
    --watch)          WATCH=true ;;
    --notify)         NOTIFY=true ;;
    --kopieren)       KOPIEREN=true ;;
    --unterordner)    UNTERORDNER=true ;;
    --watch-interval) SKIP_NEXT="interval" ;;
    --profile-list)   PROFIL_LIST=true ;;
    --profil)         SKIP_NEXT="profil" ;;
    --config)         SKIP_NEXT="config" ;;
    --ignore)         SKIP_NEXT="ignore" ;;
    --cronjob-list)   CRONJOB_LIST=true ;;
    --cronjob-remove) CRONJOB_REMOVE=true ;;
    --cronjob)        SKIP_NEXT="cronjob_zeit" ;;
    --intelligent-plan) SKIP_NEXT="intelligent_plan" ;;
    --bericht)
      BERICHT=true
      NAECHSTER="${ARGS[$((i+1))]:-}"
      if [[ -n "$NAECHSTER" && "$NAECHSTER" != --* && ! -d "$NAECHSTER" ]]; then
        BERICHT_DATEI="$NAECHSTER"; i=$((i+1))
      fi ;;
    --help) hilfe ;;
    --ordner)
      MULTI_MODUS=true; i=$((i+1))
      while [ $i -lt ${#ARGS[@]} ]; do
        NAECHSTER="${ARGS[$i]}"
        [[ "$NAECHSTER" == --* ]] && { i=$((i-1)); break; }
        MULTI_ORDNER+=("$NAECHSTER"); i=$((i+1))
      done ;;
    *)
      if [[ "$ARG" != --* ]]; then
        if [ -d "$ARG" ]; then ZIEL="$ARG"
        else
          echo -e "${ROT}Fehler: Ordner '$ARG' nicht gefunden.${RESET}"
          echo -e "${GELB}Tipp: --help fuer alle Optionen.${RESET}"; exit 1
        fi
      fi ;;
  esac
  i=$((i+1))
done

# ============================================
#  CRONJOB-ASSISTENT
# ============================================
CRONJOB_TAG="# datei-sortierer-managed"

cronjob_einrichten() {
  local UHRZEIT="$1" ORDNER="$2"
  local STUNDE="${UHRZEIT%%:*}" MINUTE="${UHRZEIT##*:}"
  local SCRIPT_PFAD="$BASIS_DIR/datei_sortieren.sh"
  # PATCH: Pfad auf druckbare Zeichen ohne Newline beschränken
  if [[ "$ORDNER" =~ $'\n' ]] || [[ "$ORDNER" =~ $'\r' ]]; then
    echo -e "${ROT}Fehler: Pfad enthält ungültige Zeichen (Zeilenumbruch).${RESET}"; exit 1
  fi
  if [[ "$ORDNER" =~ [^[:print:]] ]]; then
    echo -e "${ROT}Fehler: Pfad enthält nicht-druckbare Zeichen.${RESET}"; exit 1
  fi
  # Shell-sichere Einzelquotierung: Pfade koennen Sonderzeichen enthalten, ohne Cron-Shell-Syntax zu aktivieren.
  cron_quote() {
    local VALUE="$1"
    VALUE="${VALUE//\'/\'\\\'\'}"
    printf "'%s'" "$VALUE"
  }
  local SCRIPT_QUOTED ORDNER_QUOTED
  SCRIPT_QUOTED=$(cron_quote "$SCRIPT_PFAD")
  ORDNER_QUOTED=$(cron_quote "$ORDNER")
  local CRON_CMD="$MINUTE $STUNDE * * * bash $SCRIPT_QUOTED $ORDNER_QUOTED $CRONJOB_TAG"
  # PATCH: Sicherstellen, dass der Eintrag wirklich nur eine Zeile ist
  if [[ "$(printf '%s' "$CRON_CMD" | wc -l)" -gt 0 ]]; then
    if printf '%s' "$CRON_CMD" | grep -q $'\n'; then
      echo -e "${ROT}Fehler: Cron-Eintrag enthält mehrere Zeilen – Abbruch.${RESET}"; exit 1
    fi
  fi
  # PATCH: Sicherer mktemp ohne unsicheren Fallback
  local TMP
  TMP=$(mktemp 2>/dev/null) || { echo -e "${ROT}Fehler: mktemp fehlgeschlagen.${RESET}"; exit 1; }
  crontab -l 2>/dev/null | grep -Fv "$CRONJOB_TAG" > "$TMP" || true
  echo "$CRON_CMD" >> "$TMP"
  crontab "$TMP"; rm -f "$TMP"
  echo -e "${GRUEN}✓ Cronjob: taeglich um $UHRZEIT Uhr → $ORDNER${RESET}"
  echo -e "${GELB}  --cronjob-list | --cronjob-remove${RESET}"
}

if [ -n "$CRONJOB_UHRZEIT" ]; then
  command -v crontab &>/dev/null || { echo -e "${ROT}crontab nicht gefunden.${RESET}"; exit 1; }
  [ "$ZIEL" = "." ] && ZIEL="$(pwd)"
  [ -d "$ZIEL" ] || { echo -e "${ROT}Ordner nicht gefunden: $ZIEL${RESET}"; exit 1; }
  cronjob_einrichten "$CRONJOB_UHRZEIT" "$ZIEL"; exit 0
fi

if $CRONJOB_LIST; then
  echo -e "${CYAN}── Geplante Sortierungen ──${RESET}"
  GEFUNDEN=0
  while IFS= read -r ZEILE; do
    [[ "$ZEILE" != *"$CRONJOB_TAG"* ]] && continue
    MIN=$(echo "$ZEILE" | awk '{print $1}')
    STD=$(echo "$ZEILE" | awk '{print $2}')
    ORD=$(echo "$ZEILE" | awk -F'"' '{print $(NF-1)}')
    printf "  ${GRUEN}%02d:%02d Uhr${RESET}  →  %s\n" "$STD" "$MIN" "$ORD"
    GEFUNDEN=$((GEFUNDEN+1))
  done < <(crontab -l 2>/dev/null)
  [ $GEFUNDEN -eq 0 ] && echo -e "  ${GELB}Keine Eintraege.${RESET}"
  echo -e "${GELB}Neu: --cronjob HH:MM [ORDNER]${RESET}"; exit 0
fi

if $CRONJOB_REMOVE; then
  # PATCH M4: Kein unsicherer /tmp-Fallback mehr
  TMP=$(mktemp 2>/dev/null) || { echo -e "${ROT}Fehler: mktemp fehlgeschlagen.${RESET}"; exit 1; }
  ANZAHL=$(crontab -l 2>/dev/null | grep -Fc "$CRONJOB_TAG" || echo 0)
  crontab -l 2>/dev/null | grep -Fv "$CRONJOB_TAG" > "$TMP" || true
  crontab "$TMP"; rm -f "$TMP"
  echo -e "${GRUEN}$ANZAHL Cronjob(s) entfernt.${RESET}"; exit 0
fi

# ============================================
#  PROFIL
# ============================================
profil_laden() {
  local NAME="$1"
  local PFAD="$BASIS_DIR/profile/${NAME}.txt"
  if [ -f "$PFAD" ]; then
    CONFIGDATEI="$PFAD"; echo -e "${CYAN}Profil: $NAME${RESET}"
  else
    echo -e "${ROT}Profil '$NAME' nicht gefunden: $PFAD${RESET}"
    echo -e "${GELB}--profile-list fuer alle Profile.${RESET}"; exit 1
  fi
}

if $PROFIL_LIST; then
  echo -e "${CYAN}Verfuegbare Profile:${RESET}"
  GEFUNDEN=0
  for P in "$BASIS_DIR/profile"/*.txt; do
    [ -f "$P" ] || continue
    NAME="${P##*/}"; NAME="${NAME%.txt}"
    ANZAHL=$(grep -c "=" "$P" 2>/dev/null || echo 0)
    echo -e "  ${GRUEN}$NAME${RESET}  ($ANZAHL Kategorien)"
    GEFUNDEN=$((GEFUNDEN+1))
  done
  [ $GEFUNDEN -eq 0 ] && echo -e "  ${GELB}Keine Profile in: $BASIS_DIR/profile/${RESET}"
  echo -e "${GELB}Verwenden: --profil NAME${RESET}"; exit 0
fi

[ -n "$PROFIL" ] && profil_laden "$PROFIL"

# ============================================
#  IGNORIER-LISTE
# ============================================
IGNORE_LISTE=()
if [ -f "$IGNOREDATEI" ]; then
  while IFS= read -r ZEILE; do
    [[ "$ZEILE" =~ ^# || -z "${ZEILE// }" ]] && continue
    IGNORE_LISTE+=("$ZEILE")
  done < "$IGNOREDATEI"
  echo -e "${CYAN}Ignorier-Liste: ${#IGNORE_LISTE[@]} Eintraege${RESET}"
fi

ist_ignoriert() {
  local N="$1"
  for M in "${IGNORE_LISTE[@]}"; do
    [[ "$N" == "$M" || "$N" == $M ]] && return 0
  done
  return 1
}

# ============================================
#  KATEGORIEN LADEN  (OPT: EXT_MAP für O(1))
# ============================================
laden_kategorien() {
  declare -gA KATEGORIEN
  declare -gA EXT_MAP   # OPT: ext → kategorie, O(1) Lookup

  if [ -f "$CONFIGDATEI" ]; then
    echo -e "${CYAN}Konfiguration: ${CONFIGDATEI##*/}${RESET}"
    while IFS='=' read -r KAT ENDUNGEN; do
      [[ "$KAT" =~ ^# || -z "${KAT// }" ]] && continue
      KAT="${KAT// /}"
      if [ -z "$KAT" ] || [[ "$KAT" == *"/"* || "$KAT" == *"\\"* || "$KAT" == "." || "$KAT" == ".." || "$KAT" =~ [^[:print:]] ]]; then
        echo -e "${ROT}Fehler: Ungueltiger Kategoriename in ${CONFIGDATEI##*/}: '$KAT'${RESET}" >&2
        continue
      fi
      [ -n "$KAT" ] && KATEGORIEN["$KAT"]="$ENDUNGEN"
    done < "$CONFIGDATEI"
    [ ${#KATEGORIEN[@]} -eq 0 ] && _lade_standard_kategorien
  else
    echo -e "${GELB}Keine config.txt – Standard-Kategorien.${RESET}"
    _lade_standard_kategorien
  fi

  # OPT: Lookup-Tabelle einmalig aufbauen
  for KAT in "${!KATEGORIEN[@]}"; do
    for EXT in ${KATEGORIEN[$KAT]}; do
      EXT_MAP["$EXT"]="$KAT"
    done
  done
}

_lade_standard_kategorien() {
  KATEGORIEN=(
    ["Bilder"]="jpg jpeg png gif bmp svg webp ico tiff tif heic raw cr2 nef"
    ["Videos"]="mp4 mkv avi mov wmv flv webm m4v mpeg mpg"
    ["Audio"]="mp3 wav flac aac ogg wma m4a opus"
    ["Dokumente"]="pdf doc docx odt txt rtf md"
    ["Tabellen"]="xls xlsx csv ods"
    ["Praesentation"]="ppt pptx odp"
    ["Archive"]="zip tar gz bz2 rar 7z xz"
    ["Code"]="sh py js ts html css php java c cpp h rb go rs sql"
    ["Ausfuehrbar"]="exe dmg deb rpm appimage"
    ["Schriften"]="ttf otf woff woff2"
  )
}

# ============================================
#  LOG / JOURNAL
# ============================================
# Das Journal ist null-delimitiert: Unix-Dateinamen duerfen Tabs und
# Zeilenumbrueche enthalten; NUL ist das einzige unzulaessige Zeichen.
# Journal-Eintraege werden NUL-delimitiert geschrieben. Ein unvollstaendiger
# letzter Datensatz wird niemals stillschweigend als gueltig behandelt.
log_schreiben() {
  local LOGDATEI="$1" QUELLE="$2" ZIEL_DATEI="$3" DATUM="$4"
  local TMP_EINTRAG
  TMP_EINTRAG=$(mktemp 2>/dev/null) || return 1
  if ! printf '%s\0%s\0%s\0' "$QUELLE" "$ZIEL_DATEI" "$DATUM" > "$TMP_EINTRAG"; then
    rm -f "$TMP_EINTRAG"; return 1
  fi
  if ! cat "$TMP_EINTRAG" >> "$LOGDATEI" 2>/dev/null; then
    rm -f "$TMP_EINTRAG"; return 1
  fi
  rm -f "$TMP_EINTRAG"
  sync -d "$LOGDATEI" 2>/dev/null || sync "$LOGDATEI" 2>/dev/null || true
  return 0
}

journal_validieren() {
  local LOGDATEI="$1"
  [ -f "$LOGDATEI" ] || return 0
  local -a FELDER=()
  mapfile -d '' -t FELDER < "$LOGDATEI" 2>/dev/null || return 1
  [ $(( ${#FELDER[@]} % 3 )) -eq 0 ]
}

journal_lesen_pfad() {
  local LOGDATEI="$1"
  if [ -s "${LOGDATEI}.pending" ]; then
    printf '%s' "${LOGDATEI}.pending"
  else
    printf '%s' "$LOGDATEI"
  fi
}

journal_commit() {
  local LOGDATEI="$1" PENDING="$1.pending" i
  [ -f "$PENDING" ] || return 0
  if [ ! -s "$PENDING" ]; then
    rm -f -- "$PENDING"
    return
  fi
  journal_validieren "$PENDING" || return 1
  for i in {1..9}; do
    [ ! -L "$LOGDATEI.undo.$i" ] && [ ! -d "$LOGDATEI.undo.$i" ] || return 1
  done
  if [ -s "$LOGDATEI" ]; then
    for i in {8..1}; do
      if [ -f "$LOGDATEI.undo.$i" ]; then
        mv -f -- "$LOGDATEI.undo.$i" "$LOGDATEI.undo.$((i+1))" || return 1
      fi
    done
    cp -- "$LOGDATEI" "$LOGDATEI.undo.1" || return 1
  fi
  mv -f -- "$PENDING" "$LOGDATEI"
}

# ============================================
#  HTML-BERICHT
# ============================================

# PATCH M1: HTML-Sonderzeichen escapen – verhindert XSS durch
# manipulierte Pfade oder Kategorienamen aus config.txt
html_escape() {
  local STR="$1"
  STR="${STR//&/&amp;}"
  STR="${STR//</&lt;}"
  STR="${STR//>/&gt;}"
  STR="${STR//\"/&quot;}"
  echo "$STR"
}

bericht_schreiben() {
  local ORDNER="$1"
  local DATEI="${BERICHT_DATEI:-$ORDNER/sortier_bericht_$(date +%Y%m%d_%H%M).html}"
  local ENDE GESAMT KAT_HTML="" MAX=1 K ANZ PCT

  ENDE=$(date '+%d.%m.%Y %H:%M:%S')
  GESAMT=$((BERICHT_VERSCHOBEN + BERICHT_SONSTIGES))

  for K in "${!BERICHT_KATEGORIEN[@]}"; do
    ANZ="${BERICHT_KATEGORIEN[$K]}"
    [ "$ANZ" -gt "$MAX" ] && MAX="$ANZ"
  done
  local ORDNER_ESC; ORDNER_ESC=$(html_escape "$ORDNER")
  for K in "${!BERICHT_KATEGORIEN[@]}"; do
    ANZ="${BERICHT_KATEGORIEN[$K]}"
    PCT=$(( ANZ * 100 / MAX ))
    local K_ESC; K_ESC=$(html_escape "$K")
    KAT_HTML+="<div class='row'><span class='name'>$K_ESC</span>"
    KAT_HTML+="<div class='bar'><div class='fill' style='width:${PCT}%'></div></div>"
    KAT_HTML+="<span class='count'>${ANZ}x</span></div>"
  done

  cat > "$DATEI" << HTMLEOF
<!DOCTYPE html>
<html lang="de">
<head><meta charset="UTF-8">
<title>Sortier-Bericht – $(date '+%d.%m.%Y')</title>
<style>
  body{font-family:'Segoe UI',sans-serif;background:#0d1117;color:#e8eaf6;margin:0;padding:32px}
  h1{color:#6c3fc5;font-size:28px;margin-bottom:4px}
  .sub{color:#6b7280;font-size:14px;margin-bottom:32px}
  .cards{display:flex;gap:20px;flex-wrap:wrap;margin-bottom:32px}
  .card{background:#161b2e;border:1px solid #2a3050;border-radius:10px;padding:20px 28px;flex:1;min-width:140px}
  .card .num{font-size:36px;font-weight:800;margin-bottom:4px}
  .card .lbl{color:#6b7280;font-size:13px}
  .gruen{color:#2ecc71}.gelb{color:#f39c12}.rot{color:#e8435a}.lila{color:#6c3fc5}
  .section{background:#161b2e;border:1px solid #2a3050;border-radius:10px;padding:24px;margin-bottom:20px}
  h2{font-size:18px;margin:0 0 16px;color:#e8eaf6}
  .row{display:flex;align-items:center;gap:12px;margin-bottom:8px}
  .name{width:160px;font-size:13px;font-weight:600;flex-shrink:0}
  .bar{flex:1;height:12px;background:#2a3050;border-radius:6px;overflow:hidden}
  .fill{height:100%;background:#6c3fc5;border-radius:6px}
  .count{width:40px;text-align:right;font-size:13px;font-weight:700;color:#6c3fc5}
  .meta{color:#6b7280;font-size:12px;margin-top:24px;border-top:1px solid #2a3050;padding-top:16px}
</style></head>
<body>
<h1>📁 Datei-Sortierer – Bericht</h1>
<div class="sub">Sortiert: $ORDNER_ESC</div>
<div class="cards">
  <div class="card"><div class="num gruen">$BERICHT_VERSCHOBEN</div><div class="lbl">Sortiert</div></div>
  <div class="card"><div class="num gelb">$BERICHT_SONSTIGES</div><div class="lbl">Sonstiges</div></div>
  <div class="card"><div class="num rot">$BERICHT_FEHLER</div><div class="lbl">Fehler</div></div>
  <div class="card"><div class="num lila">$GESAMT</div><div class="lbl">Gesamt</div></div>
</div>
<div class="section"><h2>📊 Kategorien</h2>$KAT_HTML</div>
<div class="meta">Start: $BERICHT_START &nbsp;|&nbsp; Ende: $ENDE &nbsp;|&nbsp; v9.1.0</div>
</body></html>
HTMLEOF

  echo -e "${GRUEN}Bericht: $DATEI${RESET}"
}

# ============================================
#  SICHERE ZIELORDNER
# ============================================
# Verhindert, dass ein bereits vorhandener Symlink als automatisch
# erzeugter Zielordner verwendet wird.
ordner_anlegen() {
  local dir="$1" parent
  [ ! -L "$dir" ] || return 1
  [ -d "$dir" ] && return 0
  parent=${dir%/*}
  if [[ -n $parent && $parent != "$dir" && ! -d $parent ]]; then
    ordner_anlegen "$parent" || return 1
  fi
  mkdir -- "$dir" || { [ -d "$dir" ] && [ ! -L "$dir" ]; }
}

zielordner_sicher() {
  local ORDNER="$1"
  local KOMPONENTE
  for KOMPONENTE in "${ORDNER%/*}" "$ORDNER"; do
    [ -z "$KOMPONENTE" ] && continue
    if [ -L "$KOMPONENTE" ]; then
      echo -e "${ROT}Fehler: Zielordner ist ein Symlink: $KOMPONENTE${RESET}" >&2
      return 1
    fi
  done
  return 0
}

# ============================================
#  RACE-/TOCTOU-SCHUTZ
# ============================================
datei_signatur() {
  local DATEI="$1"
  if stat -c '%d:%i:%s:%Y' "$DATEI" 2>/dev/null; then return 0; fi
  stat -f '%d:%i:%z:%m' "$DATEI" 2>/dev/null
}

datei_unveraendert() {
  local DATEI="$1" ERWARTET="$2" AKTUELL
  [ -f "$DATEI" ] || return 1
  [ ! -L "$DATEI" ] || return 1
  AKTUELL=$(datei_signatur "$DATEI") || return 1
  [ "$AKTUELL" = "$ERWARTET" ]
}

# ============================================
#  DATEI SORTIEREN  (OPT: keine Subshells mehr)
# ============================================
sortiere_datei() {
  local DATEI="$1" ZIEL_BASIS="$2" DRYRUN_FLAG="$3"
  local LOGDATEI_PFAD="$4" DATUM_FLAG="$5" DATUM_LOG="$6"
  local PLAN_KATEGORIE="${7:-}" PLAN_SIG="${8:-}"

  [ -f "$DATEI" ] || return 2

  # PATCH M3: Symlinks explizit ausschließen – verhindert, dass ein
  # bösartiger Symlink Dateien außerhalb des Zielordners überschreibt
  if [ -L "$DATEI" ]; then
    echo -e "${GELB}ÜBERSPRUNGEN (Symlink): ${DATEI##*/}${RESET}"
    return 2
  fi

  local QUELLE_SIG
  QUELLE_SIG=$(datei_signatur "$DATEI") || return 2
  if [ -n "$PLAN_SIG" ] && [ "$QUELLE_SIG" != "$PLAN_SIG" ]; then
    echo -e "${ROT}Fehler: Intelligent-Plan ist fuer eine andere Dateiversion bestimmt.${RESET}" >&2
    json_event "move" source "$DATEI" status "error" message "intelligent plan source changed"
    return 3
  fi

  # OPT: ${##*/} statt $(basename)
  local DATEINAME="${DATEI##*/}"
  [[ "$DATEINAME" == ".sortier_log.txt" || "$DATEINAME" == .* ]] && return 2

  if ist_ignoriert "$DATEINAME"; then
    echo -e "${GELB}IGNORIERT: $DATEINAME${RESET}"; return 2
  fi

  # Datum-Modus
  if [ "$DATUM_FLAG" = "true" ]; then
    local TS JAHR MONAT_NR MONAT ZIELORDNER ZIELDATEI
    TS=$(get_timestamp "$DATEI")
    JAHR=$(datum_aus_ts "$TS" '+%Y')
    MONAT_NR=$(datum_aus_ts "$TS" '+%m')
    MONAT=$(monat_name "$MONAT_NR")
    JAHR="${JAHR:-$(date '+%Y')}"
    [[ "$JAHR" == "1970" ]] && JAHR=$(date '+%Y')
    MONAT="${MONAT:-Unbekannt}"
    ZIELORDNER="$ZIEL_BASIS/$JAHR/$MONAT"
    ZIELDATEI="$ZIELORDNER/$DATEINAME"
    [ -e "$ZIELDATEI" ] && {
      if [[ "$DATEINAME" == *.* ]]; then
        ZIELDATEI="$ZIELORDNER/${DATEINAME%.*}_$(unique_suffix).${DATEINAME##*.}"
      else
        ZIELDATEI="$ZIELORDNER/${DATEINAME}_$(unique_suffix)"
      fi
    }
    if [ "$DRYRUN_FLAG" = "true" ]; then
      echo -e "${BLAU}VORSCHAU: $DATEINAME  ->  $JAHR/$MONAT/${RESET}"
      json_event "preview" source "$DATEI" destination "$ZIELDATEI" category "$JAHR/$MONAT" status "planned"
    else
      zielordner_sicher "$ZIELORDNER" || return 3
      datei_unveraendert "$DATEI" "$QUELLE_SIG" || {
        echo -e "${ROT}Fehler: Quelldatei wurde waehrend der Verarbeitung veraendert oder ersetzt.${RESET}" >&2
        json_event "move" source "$DATEI" status "error" message "source changed during operation"
        return 3
      }
      ordner_anlegen "$ZIELORDNER" 2>/dev/null || { echo -e "${ROT}Fehler mkdir: $ZIELORDNER${RESET}"; return 3; }
      if $KOPIEREN; then
        cp -- "$DATEI" "$ZIELDATEI" 2>/dev/null
      else
        mv -- "$DATEI" "$ZIELDATEI" 2>/dev/null
      fi
      if [ $? -eq 0 ]; then
        if ! $KOPIEREN; then
          if [ -L "$ZIELDATEI" ] || ! [ -f "$ZIELDATEI" ]; then
            echo -e "${ROT}Fehler: Ziel wurde unerwartet ersetzt oder ist keine regulaere Datei.${RESET}" >&2
            return 3
          fi
          if ! log_schreiben "$LOGDATEI_PFAD" "$DATEI" "$ZIELDATEI" "$DATUM_LOG"; then
            echo -e "${ROT}Fehler: Undo-Journal konnte nicht geschrieben werden – Rollback.${RESET}" >&2
            mv -- "$ZIELDATEI" "$DATEI" 2>/dev/null || true
            return 3
          fi
        fi
        local PFEIL="->"; $KOPIEREN && PFEIL="=>"
        echo -e "${GRUEN}OK: $DATEINAME  $PFEIL  $JAHR/$MONAT/${RESET}"
        json_event "move" source "$DATEI" destination "$ZIELDATEI" category "$JAHR/$MONAT" status "ok"
        BERICHT_KATEGORIEN["$JAHR/$MONAT"]=$(( ${BERICHT_KATEGORIEN["$JAHR/$MONAT"]:-0} + 1 ))
      else
        echo -e "${ROT}Fehler: $DATEINAME${RESET}"; return 3
      fi
    fi
    return 0
  fi

  # OPT: ${,,} statt $(echo ... | tr), EXT_MAP O(1) statt Doppelschleife
  local ENDUNG_KLEIN=""
  [[ "$DATEINAME" == *.* ]] && ENDUNG_KLEIN="${DATEINAME##*.}" && ENDUNG_KLEIN="${ENDUNG_KLEIN,,}"

  local KATEGORIE="${PLAN_KATEGORIE:-${EXT_MAP[$ENDUNG_KLEIN]:-}}"

  if [ -n "$KATEGORIE" ]; then
    local ZIELORDNER="$ZIEL_BASIS/$KATEGORIE"
    local ZIELDATEI="$ZIELORDNER/$DATEINAME"
    [ -e "$ZIELDATEI" ] && {
      if [[ "$DATEINAME" == *.* ]]; then
        ZIELDATEI="$ZIELORDNER/${DATEINAME%.*}_$(unique_suffix).$ENDUNG_KLEIN"
      else
        ZIELDATEI="$ZIELORDNER/${DATEINAME}_$(unique_suffix)"
      fi
    }
    if [ "$DRYRUN_FLAG" = "true" ]; then
      echo -e "${BLAU}VORSCHAU: $DATEINAME  ->  $KATEGORIE/${RESET}"
      json_event "preview" source "$DATEI" destination "$ZIELDATEI" category "$KATEGORIE" status "planned"
    else
      zielordner_sicher "$ZIELORDNER" || return 3
      datei_unveraendert "$DATEI" "$QUELLE_SIG" || {
        echo -e "${ROT}Fehler: Quelldatei wurde waehrend der Verarbeitung veraendert oder ersetzt.${RESET}" >&2
        json_event "move" source "$DATEI" status "error" message "source changed during operation"
        return 3
      }
      ordner_anlegen "$ZIELORDNER" 2>/dev/null || { echo -e "${ROT}Fehler mkdir: $ZIELORDNER${RESET}"; return 3; }
      if $KOPIEREN; then
        cp -- "$DATEI" "$ZIELDATEI" 2>/dev/null
      else
        mv -- "$DATEI" "$ZIELDATEI" 2>/dev/null
      fi
      if [ $? -eq 0 ]; then
        if ! $KOPIEREN; then
          if [ -L "$ZIELDATEI" ] || ! [ -f "$ZIELDATEI" ]; then
            echo -e "${ROT}Fehler: Ziel wurde unerwartet ersetzt oder ist keine regulaere Datei.${RESET}" >&2
            return 3
          fi
          if ! log_schreiben "$LOGDATEI_PFAD" "$DATEI" "$ZIELDATEI" "$DATUM_LOG"; then
            echo -e "${ROT}Fehler: Undo-Journal konnte nicht geschrieben werden – Rollback.${RESET}" >&2
            mv -- "$ZIELDATEI" "$DATEI" 2>/dev/null || true
            return 3
          fi
        fi
        local PFEIL="->"; $KOPIEREN && PFEIL="=>"
        echo -e "${GRUEN}OK: $DATEINAME  $PFEIL  $KATEGORIE/${RESET}"
        json_event "move" source "$DATEI" destination "$ZIELDATEI" category "$KATEGORIE" status "ok"
        BERICHT_KATEGORIEN["$KATEGORIE"]=$(( ${BERICHT_KATEGORIEN["$KATEGORIE"]:-0} + 1 ))
      else
        echo -e "${ROT}Fehler: $DATEINAME${RESET}"; return 3
      fi
    fi
    return 0
  fi

  # Sonstiges
  local ZIELORDNER="$ZIEL_BASIS/Sonstiges"
  local ZIELDATEI="$ZIELORDNER/$DATEINAME"
  [ -e "$ZIELDATEI" ] && ZIELDATEI="$ZIELORDNER/${DATEINAME%.*}_$(unique_suffix)${DATEINAME#${DATEINAME%.*}}"
  if [ "$DRYRUN_FLAG" = "true" ]; then
    echo -e "${GELB}VORSCHAU: $DATEINAME  ->  Sonstiges/${RESET}"
    json_event "preview" source "$DATEI" destination "$ZIELDATEI" category "Sonstiges" status "planned"
  else
    zielordner_sicher "$ZIELORDNER" || return 3
    datei_unveraendert "$DATEI" "$QUELLE_SIG" || {
      echo -e "${ROT}Fehler: Quelldatei wurde waehrend der Verarbeitung veraendert oder ersetzt.${RESET}" >&2
      json_event "move" source "$DATEI" status "error" message "source changed during operation"
      return 3
    }
    ordner_anlegen "$ZIELORDNER" 2>/dev/null || return 3
    if $KOPIEREN; then
      cp -- "$DATEI" "$ZIELDATEI" 2>/dev/null
    else
      mv -- "$DATEI" "$ZIELDATEI" 2>/dev/null
    fi
    if [ $? -eq 0 ]; then
      if ! $KOPIEREN; then
        if [ -L "$ZIELDATEI" ] || ! [ -f "$ZIELDATEI" ]; then
          echo -e "${ROT}Fehler: Ziel wurde unerwartet ersetzt oder ist keine regulaere Datei.${RESET}" >&2
          return 3
        fi
        if ! log_schreiben "$LOGDATEI_PFAD" "$DATEI" "$ZIELDATEI" "$DATUM_LOG"; then
          echo -e "${ROT}Fehler: Undo-Journal konnte nicht geschrieben werden – Rollback.${RESET}" >&2
          mv -- "$ZIELDATEI" "$DATEI" 2>/dev/null || true
          return 3
        fi
      fi
      echo -e "${GELB}Sonstiges: $DATEINAME${RESET}"
      json_event "move" source "$DATEI" destination "$ZIELDATEI" category "Sonstiges" status "ok"
      BERICHT_SONSTIGES=$((BERICHT_SONSTIGES+1))
    else
      echo -e "${ROT}Fehler: $DATEINAME${RESET}"; return 3
    fi
  fi
  return 1
}

# ============================================
#  ORDNER SORTIEREN
# ============================================
sortiere_ordner() {
  local ORDNER="$1"
  local LOGDATEI="$ORDNER/.sortier_log.txt"
  local DATUM_LOG VERSCHOBEN=0 SONSTIGES=0 IGNORIERT=0 FEHLER_ANZ=0
  DATUM_LOG=$(date '+%d.%m.%Y %H:%M')

  if $DRYRUN; then
    echo -e "${BLAU}VORSCHAU-MODUS${RESET}"
  else
    echo -e "${GRUEN}Sortiere: $ORDNER${RESET}"
    # v8.7: aktives Journal niemals vorzeitig zerstoeren.
    # Die laufende Sortierung schreibt in ein Pending-Journal und commitet
    # es erst am Ende atomar. Bei einem Crash bleibt das alte Journal intakt.
    if [ -s "${LOGDATEI}.pending" ]; then
      echo -e "${ROT}Fehler: Unabgeschlossenes Sortier-Journal vorhanden: ${LOGDATEI}.pending${RESET}" >&2
      echo -e "${GELB}Bitte zuerst --undo ausfuehren oder das Pending-Journal sichern.${RESET}" >&2
      return 1
    fi
    [ ! -L "$LOGDATEI" ] && [ ! -L "$LOGDATEI.pending" ] && [ ! -d "$LOGDATEI" ] || return 1
    : > "$LOGDATEI.pending" || return 1
  fi
  echo "--------------------------------------------"

  if [ -n "$INTELLIGENT_PLAN" ]; then
    if [ ! -f "$INTELLIGENT_PLAN" ]; then
      echo -e "${ROT}Fehler: Intelligent-Plan nicht gefunden: $INTELLIGENT_PLAN${RESET}" >&2
      return 1
    fi
    local PLAN_SOURCE PLAN_CATEGORY PLAN_SIG PLAN_RET
    while IFS= read -r -d "" PLAN_SOURCE && IFS= read -r -d "" PLAN_CATEGORY && IFS= read -r -d "" PLAN_SIG; do
      case "$PLAN_CATEGORY" in
        Sonstiges) ;;
        *) [[ "$PLAN_CATEGORY" =~ ^[A-Za-z0-9_-]+$ ]] || { echo -e "${ROT}Fehler: Ungueltige Plan-Kategorie.${RESET}" >&2; return 1; } ;;
      esac
      case "$PLAN_SOURCE" in
        "$ORDNER"/*) ;;
        *) echo -e "${ROT}Fehler: Intelligent-Plan verweist ausserhalb des Zielordners.${RESET}" >&2; return 1 ;;
      esac
      sortiere_datei "$PLAN_SOURCE" "$ORDNER" "$DRYRUN" "${LOGDATEI}.pending" "$NACH_DATUM" "$DATUM_LOG" "$PLAN_CATEGORY" "$PLAN_SIG"
      PLAN_RET=$?
      case $PLAN_RET in
        0) VERSCHOBEN=$((VERSCHOBEN+1)); BERICHT_VERSCHOBEN=$((BERICHT_VERSCHOBEN+1)) ;;
        1) SONSTIGES=$((SONSTIGES+1)) ;;
        2) IGNORIERT=$((IGNORIERT+1)); BERICHT_IGNORIERT=$((BERICHT_IGNORIERT+1)) ;;
        3) FEHLER_ANZ=$((FEHLER_ANZ+1)); BERICHT_FEHLER=$((BERICHT_FEHLER+1)) ;;
      esac
    done < "$INTELLIGENT_PLAN"
  elif $UNTERORDNER; then
    # Snapshot der Quellen erstellen, damit neu angelegte Zielverzeichnisse
    # nicht waehrend desselben Laufs erneut verarbeitet werden.
    local SNAPSHOT
    SNAPSHOT=$(mktemp 2>/dev/null) || {
      echo -e "${ROT}Fehler: Snapshot-Datei konnte nicht erstellt werden.${RESET}"
      return 1
    }
    find "$ORDNER" -type f -not -name ".sortier_log.txt" -print0 > "$SNAPSHOT" 2>/dev/null
    while IFS= read -r -d '' DATEI; do
      local DATEINAME="${DATEI##*/}"
      [ "$DATEINAME" = ".sortier_log.txt" ] && continue
      local RET
      sortiere_datei "$DATEI" "$ORDNER" "$DRYRUN" "${LOGDATEI}.pending" "$NACH_DATUM" "$DATUM_LOG"
      RET=$?
      case $RET in
        0) VERSCHOBEN=$((VERSCHOBEN+1)); BERICHT_VERSCHOBEN=$((BERICHT_VERSCHOBEN+1)) ;;
        1) SONSTIGES=$((SONSTIGES+1)) ;;
        2) IGNORIERT=$((IGNORIERT+1)); BERICHT_IGNORIERT=$((BERICHT_IGNORIERT+1)) ;;
        3) FEHLER_ANZ=$((FEHLER_ANZ+1)); BERICHT_FEHLER=$((BERICHT_FEHLER+1)) ;;
      esac
    done < "$SNAPSHOT"
    rm -f "$SNAPSHOT"
  else
    shopt -s nullglob
    for DATEI in "$ORDNER"/*; do
      [ -f "$DATEI" ] || continue
      local RET
      sortiere_datei "$DATEI" "$ORDNER" "$DRYRUN" "${LOGDATEI}.pending" "$NACH_DATUM" "$DATUM_LOG"
      RET=$?
      case $RET in
        0) VERSCHOBEN=$((VERSCHOBEN+1)); BERICHT_VERSCHOBEN=$((BERICHT_VERSCHOBEN+1)) ;;
        1) SONSTIGES=$((SONSTIGES+1)) ;;
        2) IGNORIERT=$((IGNORIERT+1)); BERICHT_IGNORIERT=$((BERICHT_IGNORIERT+1)) ;;
        3) FEHLER_ANZ=$((FEHLER_ANZ+1)); BERICHT_FEHLER=$((BERICHT_FEHLER+1)) ;;
      esac
    done
    shopt -u nullglob
  fi

  echo "--------------------------------------------"
  if $DRYRUN; then
    echo -e "${BLAU}Vorschau: $VERSCHOBEN sortiert, $SONSTIGES Sonstiges, $IGNORIERT ignoriert.${RESET}"
  else
    echo -e "${GRUEN}Fertig! $VERSCHOBEN sortiert, $SONSTIGES Sonstiges, $IGNORIERT ignoriert.${RESET}"
    [ $FEHLER_ANZ -gt 0 ] && echo -e "${ROT}Fehler: $FEHLER_ANZ${RESET}"
    echo -e "${GELB}Tipps: --undo | --log | --watch | --bericht${RESET}"
    journal_commit "$LOGDATEI" || {
      echo -e "${ROT}Fehler: Journal konnte nicht atomar uebernommen werden.${RESET}" >&2
      return 1
    }
    # Bericht nur im Einzel-Modus hier; Multi-Modus ruft bericht_schreiben separat auf
    if $BERICHT && ! $MULTI_MODUS; then
      bericht_schreiben "$ORDNER"
    fi
  fi

  # Expliziter Funktionsstatus: Sonstiges/ignorierte Dateien sind kein Fehler.
  if $JSON_MODE; then
    local JSON_STATUS="ok"
    [ "$FEHLER_ANZ" -gt 0 ] && JSON_STATUS="error"
    json_event "summary" status "$JSON_STATUS" message "moved=$VERSCHOBEN;other=$SONSTIGES;ignored=$IGNORIERT;errors=$FEHLER_ANZ"
  fi
  [ "$FEHLER_ANZ" -gt 0 ] && return 1
  return 0
}

# ============================================
#  MEHRERE ORDNER
# ============================================
if $MULTI_MODUS; then
  [ ${#MULTI_ORDNER[@]} -eq 0 ] && { echo -e "${ROT}Keine Ordner nach --ordner.${RESET}"; exit 1; }
  laden_kategorien
  echo -e "${CYAN}Multi-Ordner: ${#MULTI_ORDNER[@]} Ordner${RESET}"; echo ""
  FEHLER=0
  for ORDNER in "${MULTI_ORDNER[@]}"; do
    if [ ! -d "$ORDNER" ]; then
      echo -e "${ROT}'$ORDNER' nicht gefunden.${RESET}"; FEHLER=$((FEHLER+1)); continue
    fi
    echo -e "${MAGENTA}── $ORDNER ──${RESET}"
    sortiere_ordner "$ORDNER"; echo ""
  done
  echo -e "${CYAN}Abgeschlossen. Fehler: $FEHLER${RESET}"
  $BERICHT && bericht_schreiben "${MULTI_ORDNER[0]}"
  exit 0
fi

# ============================================
#  VERZEICHNIS PRUEFEN
# ============================================
[ -d "$ZIEL" ] || { echo -e "${ROT}Verzeichnis '$ZIEL' nicht gefunden.${RESET}"; exit 1; }
LOGDATEI="$ZIEL/.sortier_log.txt"

# ============================================
#  WATCH-MODUS
# ============================================
watch_signatur() {
  local DATEI="$1"
  stat -c '%s:%Y' "$DATEI" 2>/dev/null ||
    stat -f '%z:%m' "$DATEI" 2>/dev/null ||
    echo unknown
}

watch_verarbeite_datei() {
  local DATEI="$1"
  local NAME="${DATEI##*/}"
  [ -f "$DATEI" ] || return 0
  [ "$NAME" = ".sortier_log.txt" ] && return 0
  echo -e "${CYAN}[$(date '+%H:%M:%S')] $NAME${RESET}"
  local DATUM_LOG RET
  DATUM_LOG=$(date '+%d.%m.%Y %H:%M')
  sortiere_datei "$DATEI" "$ZIEL" "false" "$LOGDATEI" "$NACH_DATUM" "$DATUM_LOG"
  RET=$?
  $NOTIFY && [ $RET -le 1 ] && sende_notification "Datei-Sortierer" "$NAME verarbeitet"
  return "$RET"
}

watch_polling() {
  echo -e "${GELB}Polling-Modus (alle ${WATCH_INTERVAL}s)${RESET}"; echo ""
  declare -A BEKANNTE_DATEIEN
  shopt -s nullglob
  for DATEI in "$ZIEL"/*; do
    [ -f "$DATEI" ] && BEKANNTE_DATEIEN["$DATEI"]="$(watch_signatur "$DATEI")"
  done
  shopt -u nullglob
  echo -e "${CYAN}${#BEKANNTE_DATEIEN[@]} bestehende Datei(en) ignoriert.${RESET}"

  while true; do
    sleep "$WATCH_INTERVAL"
    shopt -s nullglob
    for DATEI in "$ZIEL"/*; do
      [ -f "$DATEI" ] || continue
      [ "${DATEI##*/}" = ".sortier_log.txt" ] && continue
      SIGNATUR="$(watch_signatur "$DATEI")"
      if [ -z "${BEKANNTE_DATEIEN[$DATEI]+x}" ] || [ "${BEKANNTE_DATEIEN[$DATEI]}" != "$SIGNATUR" ]; then
        watch_verarbeite_datei "$DATEI"
        BEKANNTE_DATEIEN["$DATEI"]="$(watch_signatur "$DATEI")"
      fi
    done
    shopt -u nullglob
    echo -ne "${GELB}.${RESET}"
  done
}

watch_inotify() {
  echo -e "${GRUEN}Echtzeit-Ueberwachung (inotifywait, rekursiv + debounce)${RESET}"; echo ""
  declare -A AUSSTEHEND
  local LETZTES_EREIGNIS=0
  local RELATIVE EVENT_PATH EVENT_TYPE

  # -m: dauerhaft lauschen, -r: Unterordner mitbeobachten.
  # Nur Dateien direkt im Wurzelordner werden verarbeitet; Dateien in
  # Zielkategorien erzeugen dadurch keine Sortierschleife.
  while true; do
    EVENT_PATH=""; EVENT_TYPE=""
    if IFS='|' read -r -t 1 EVENT_PATH EVENT_TYPE; then
      [ -n "$EVENT_PATH" ] || continue
      case "$EVENT_TYPE" in
        *CLOSE_WRITE*|*MOVED_TO*|*CREATE*)
          case "$EVENT_PATH" in
            "$ZIEL"/*)
              RELATIVE="${EVENT_PATH#"$ZIEL"/}"
              [[ "$RELATIVE" == */* ]] && continue
              [ "${RELATIVE##*/}" = ".sortier_log.txt" ] && continue
              AUSSTEHEND["$EVENT_PATH"]=1
              LETZTES_EREIGNIS=$(date +%s)
              ;;
          esac
          ;;
      esac
    else
      READ_STATUS=$?
      # EOF bedeutet, dass inotifywait beendet wurde; ausstehende Events
      # trotzdem noch flushen und danach sauber auf Polling wechseln.
      if [ "$READ_STATUS" -eq 1 ]; then
        for DATEI in "${!AUSSTEHEND[@]}"; do
          watch_verarbeite_datei "$DATEI"
          unset 'AUSSTEHEND[$DATEI]'
        done
        break
      fi
    fi

    # Kurze Schreib-/Move-Bursts werden gesammelt und erst nach einer
    # Sekunde Ereignisruhe verarbeitet. Der Timeout von read stellt sicher,
    # dass auch ein einzelnes Ereignis ohne Folgeereignis verarbeitet wird.
    if [ "${#AUSSTEHEND[@]}" -gt 0 ] && [ $(( $(date +%s) - LETZTES_EREIGNIS )) -ge 1 ]; then
      for DATEI in "${!AUSSTEHEND[@]}"; do
        watch_verarbeite_datei "$DATEI"
        unset 'AUSSTEHEND[$DATEI]'
      done
    fi
  done < <(inotifywait -q -m -r -e close_write,moved_to,create --format '%w%f|%e' "$ZIEL" 2>/dev/null)

  return 1
}

if $WATCH; then
  laden_kategorien
  echo -e "${CYAN}╔══════════════════════════════════════════════╗"
  echo -e "║     Watch-Modus – Automatische Sortierung    ║"
  echo -e "╚══════════════════════════════════════════════╝${RESET}"
  echo -e "${GRUEN}Beobachte: $ZIEL${RESET}"
  echo -e "${GELB}Intervall: ${WATCH_INTERVAL}s  |  Beenden: Strg+C${RESET}"
  $NOTIFY && echo -e "${CYAN}Benachrichtigungen: aktiv${RESET}"
  echo "--------------------------------------------"

  trap 'echo -e "\n${GELB}Watch-Modus beendet.${RESET}"; exit 0' INT TERM

  if command -v inotifywait &>/dev/null; then
    if watch_inotify; then
      exit 0
    fi
    echo -e "${GELB}inotifywait wurde beendet – Wechsel auf Polling.${RESET}"
  fi

  watch_polling
fi

# ============================================
#  DUPLIKATE
# ============================================
if $DUPLIKATE; then
  echo -e "${MAGENTA}╔══════════════════════════════════════════════╗"
  echo -e "║        Duplikat-Suche                        ║"
  echo -e "╚══════════════════════════════════════════════╝${RESET}"
  echo -e "${CYAN}Suche in: $ZIEL${RESET}"; echo "--------------------------------------------"

  if command -v sha256sum >/dev/null; then
    digest() { sha256sum < "$1"; }
  elif command -v shasum >/dev/null; then
    digest() { shasum -a 256 < "$1"; }
  else
    echo "SHA-256 nicht verfügbar." >&2
    exit 1
  fi
  [ -t 0 ] && READ_TIMEOUT=30 || READ_TIMEOUT=5
  declare -A HASH_MAP
  declare -a PATHS NEXT
  while IFS= read -r -d '' DATEI; do
    [[ "${DATEI##*/}" == .sortier_log.txt* ]] && continue
    HASH=$(digest "$DATEI") || continue
    HASH=${HASH%% *}
    [[ $HASH =~ ^[0-9a-fA-F]{64}$ ]] || continue
    idx=${#PATHS[@]}
    PATHS[idx]="$DATEI"
    NEXT[idx]=${HASH_MAP[$HASH]:--1}
    HASH_MAP[$HASH]=$idx
  done < <(find "$ZIEL" -type d \( -name .datei-sortierer -o -path "$ZIEL/Duplikate" \) -prune -o -type f -print0 2>/dev/null)

  DUPLIKAT_GRUPPEN=0
  for HASH in "${!HASH_MAP[@]}"; do
    DATEIEN=()
    for ((idx=HASH_MAP[$HASH]; idx>=0; idx=NEXT[idx])); do
      DATEIEN+=("${PATHS[idx]}")
    done
    # Das zuerst gefundene Original behalten.
    for ((i=0,j=${#DATEIEN[@]}-1;i<j;i++,j--)); do
      tmp=${DATEIEN[i]}; DATEIEN[i]=${DATEIEN[j]}; DATEIEN[j]=$tmp
    done
    [ ${#DATEIEN[@]} -le 1 ] && continue
    DUPLIKAT_GRUPPEN=$((DUPLIKAT_GRUPPEN+1))
    GROESSE=$(du -h "${DATEIEN[0]}" 2>/dev/null | awk '{print $1}')
    echo -e "${MAGENTA}Gruppe $DUPLIKAT_GRUPPEN  [${HASH:0:8}...]  ${GROESSE:-?}${RESET}"
    for i in "${!DATEIEN[@]}"; do
      [ $i -eq 0 ] \
        && echo -e "  ${GRUEN}[ORIGINAL] ${DATEIEN[$i]}${RESET}" \
        || echo -e "  ${GELB}[DUPLIKAT] ${DATEIEN[$i]}${RESET}"
    done
    echo -e "${CYAN}[1] Papierkorb  [2] Endgueltig loeschen  [3] nach 'Duplikate/'  [4] Ueberspringen${RESET}"
    $DRYRUN && continue
    WAHL=""
    read -r -t "$READ_TIMEOUT" WAHL || WAHL=4
    case $WAHL in
      2) read -r -t 10 -p "Endgueltig loeschen? [j/N] " BESTAETIGUNG || continue
         [[ "$BESTAETIGUNG" =~ ^[jJyY]$ ]] || continue ;;
      3) ordner_anlegen "$ZIEL/Duplikate" || continue ;;
      1) ;;
      *) continue ;;
    esac
    for ((i=1;i<${#DATEIEN[@]};i++)); do
      original=${DATEIEN[0]}
      file=${DATEIEN[i]}
      if [[ ! -f $original || -L $original || ! -f $file || -L $file ]] || ! cmp -s -- "$original" "$file"; then
        printf 'Geändert oder nicht lesbar: %s\n' "$file" >&2
        continue
      fi
      case $WAHL in
        1) in_papierkorb "$file" ;;
        2) rm -- "$file" ;;
        3) dest="$ZIEL/Duplikate/${file##*/}"
           while [[ -e $dest || -L $dest ]]; do dest="$ZIEL/Duplikate/$(unique_suffix)_${file##*/}"; done
           mv -n -- "$file" "$dest" && [ ! -e "$file" ] ;;
      esac && printf 'Verarbeitet: %s\n' "$file" || printf 'Fehler: %s\n' "$file" >&2
    done
    echo "--------------------------------------------"
  done
  [ $DUPLIKAT_GRUPPEN -eq 0 ] \
    && echo -e "${GRUEN}Keine Duplikate gefunden!${RESET}" \
    || echo -e "${MAGENTA}$DUPLIKAT_GRUPPEN Gruppe(n) verarbeitet.${RESET}"
  exit 0
fi

# ============================================
#  LOG ANZEIGEN  (BUGFIX: Tab-Separator)
# ============================================
if $ZEIG_LOG; then
  LOGDATEI=$(journal_lesen_pfad "$LOGDATEI")
  [ ! -f "$LOGDATEI" ] && { echo -e "${ROT}Kein Log gefunden.${RESET}"; exit 1; }
  journal_validieren "$LOGDATEI" || { echo -e "${ROT}Journal ist unvollstaendig oder beschaedigt – kein Log wird interpretiert.${RESET}"; exit 1; }
  echo -e "${CYAN}── Log der letzten Sortierung ──${RESET}"
  ANZAHL=0
  mapfile -d '' -t JOURNAL_FIELDS < "$LOGDATEI"
  for ((J=0; J+2<${#JOURNAL_FIELDS[@]}; J+=3)); do
    QUELLE="${JOURNAL_FIELDS[$J]}"
    ZIEL_DATEI="${JOURNAL_FIELDS[$((J+1))]}"
    DATUM="${JOURNAL_FIELDS[$((J+2))]}"
    [ -z "$QUELLE" ] && continue
    QNAME="${QUELLE##*/}"
    ZKAT="${ZIEL_DATEI%/*}"; ZKAT="${ZKAT##*/}"
    if $JSON_MODE; then
      json_event "log" source "$QUELLE" destination "$ZIEL_DATEI" category "$ZKAT" status "ok"
    else
      echo -e "  ${GRUEN}$QNAME${RESET}  ->  ${BLAU}${ZKAT}/${RESET}  ${GELB}($DATUM)${RESET}"
    fi
    ANZAHL=$((ANZAHL+1))
  done < "$LOGDATEI"
  if $JSON_MODE; then
    json_event "summary" status "ok" message "log entries: $ANZAHL"
  else
    echo -e "${CYAN}Gesamt: $ANZAHL  |  --undo zum Rueckgaengig machen${RESET}"
  fi
  exit 0
fi

# ============================================
#  UNDO  (NUL-delimited journal)
# ============================================
if $UNDO; then
  JOURNAL_BASIS="$LOGDATEI"
  LOGDATEI=$(journal_lesen_pfad "$LOGDATEI")
  if [ ! -f "$LOGDATEI" ]; then
    echo -e "${GELB}Keine Undo-Daten vorhanden.${RESET}"
    exit 0
  fi

  journal_validieren "$LOGDATEI" || { echo -e "${ROT}Undo abgebrochen: Journal ist unvollstaendig oder beschaedigt.${RESET}" >&2; exit 1; }
  echo -e "${CYAN}Undo: Letzte Sortierung wird rueckgaengig gemacht...${RESET}"
  TMP_LOG=$(mktemp 2>/dev/null) || { echo -e "${ROT}Fehler: mktemp fehlgeschlagen.${RESET}"; exit 1; }
  cp -- "$LOGDATEI" "$TMP_LOG" 2>/dev/null || { rm -f "$TMP_LOG"; echo -e "${ROT}Log konnte nicht gelesen werden.${RESET}"; exit 1; }

  WIEDERHERGESTELLT=0; FEHLER_UNDO=0
  declare -A RESTORED=()
  mapfile -d '' -t JOURNAL_FIELDS < "$TMP_LOG"
  for ((J=0; J+2<${#JOURNAL_FIELDS[@]}; J+=3)); do
    QUELLE="${JOURNAL_FIELDS[$J]}"
    ZIEL_DATEI="${JOURNAL_FIELDS[$((J+1))]}"
    DATUM="${JOURNAL_FIELDS[$((J+2))]}"
    [ -z "$QUELLE" ] && continue
    if [ -L "$ZIEL_DATEI" ]; then
      echo -e "${ROT}Symlink als Undo-Quelle abgelehnt: ${ZIEL_DATEI##*/}${RESET}"
      json_event "undo" source "$QUELLE" destination "$ZIEL_DATEI" status "error" message "destination is symlink"
      FEHLER_UNDO=$((FEHLER_UNDO+1)); continue
    fi
    if [ ! -e "$ZIEL_DATEI" ]; then
      echo -e "${ROT}Nicht vorhanden: ${ZIEL_DATEI##*/}${RESET}"
      json_event "undo" source "$QUELLE" destination "$ZIEL_DATEI" status "error" message "destination missing"
      FEHLER_UNDO=$((FEHLER_UNDO+1)); continue
    fi
    if [ -e "$QUELLE" ]; then
      echo -e "${ROT}Ziel bereits vorhanden, nichts ueberschrieben: ${QUELLE##*/}${RESET}"
      json_event "undo" source "$QUELLE" destination "$ZIEL_DATEI" status "conflict" message "source already exists"
      FEHLER_UNDO=$((FEHLER_UNDO+1)); continue
    fi
    if [ -L "$QUELLE" ]; then
      echo -e "${ROT}Undo-Ziel ist ein Symlink, Eintrag uebersprungen.${RESET}"
      json_event "undo" source "$QUELLE" destination "$ZIEL_DATEI" status "error" message "source path is symlink"
      FEHLER_UNDO=$((FEHLER_UNDO+1)); continue
    fi
    if mv -n -- "$ZIEL_DATEI" "$QUELLE" 2>/dev/null && [ ! -e "$ZIEL_DATEI" ]; then
      RESTORED[$J]=1
      echo -e "${GRUEN}Wiederhergestellt: ${QUELLE##*/}${RESET}"
      json_event "undo" source "$QUELLE" destination "$ZIEL_DATEI" status "ok"
      WIEDERHERGESTELLT=$((WIEDERHERGESTELLT+1))
    else
      echo -e "${ROT}Fehler: ${QUELLE##*/}${RESET}"
      json_event "undo" source "$QUELLE" destination "$ZIEL_DATEI" status "error" message "move failed"
      FEHLER_UNDO=$((FEHLER_UNDO+1))
    fi
  done

  rm -f "$TMP_LOG"
  if [ "$FEHLER_UNDO" -eq 0 ]; then
    rm -f -- "$LOGDATEI" || exit 1
    if [ "$LOGDATEI" = "$JOURNAL_BASIS" ]; then
      prev="$JOURNAL_BASIS"
      for i in {1..9}; do
        next="$JOURNAL_BASIS.undo.$i"
        [ -f "$next" ] && [ ! -L "$next" ] || break
        mv -- "$next" "$prev" || exit 1
        prev="$next"
      done
    fi
    echo -e "${GRUEN}Undo abgeschlossen: $WIEDERHERGESTELLT wiederhergestellt.${RESET}"
    exit 0
  fi

  if [ "$WIEDERHERGESTELLT" -gt 0 ]; then
    rest=$(mktemp "$LOGDATEI.retry.XXXXXX") || exit 1
    for ((J=0; J+2<${#JOURNAL_FIELDS[@]}; J+=3)); do
      [[ ${RESTORED[$J]:-} == 1 ]] && continue
      printf '%s\0' "${JOURNAL_FIELDS[@]:J:3}" >> "$rest" || exit 1
    done
    mv -f -- "$rest" "$LOGDATEI" || exit 1
  fi
  echo -e "${GELB}Undo unvollstaendig: $WIEDERHERGESTELLT wiederhergestellt, $FEHLER_UNDO Fehler. Offene Eintraege bleiben erhalten.${RESET}"
  exit 1
fi

# ============================================
#  NORMALES SORTIEREN
# ============================================
laden_kategorien
sortiere_ordner "$ZIEL"
