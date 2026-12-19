#!/usr/bin/env bash
# Session-Monitor aktualisieren, ohne je Sessions zu verlieren.
#
# Claude-Code-Transkripte liegen nur auf der Maschine, auf der der Chat lief. Ein blosser Neu-Scan
# wuerde deshalb alles wegwerfen, was diese Maschine nicht sieht. Darum: in eine temporaere Datei
# scannen, dabei den bisherigen Stand mergen, und erst uebernehmen, wenn die Session-Zahl nicht
# gesunken ist.
#
# Nutzung:  ./scripts/session-monitor-sync.sh [weitere --repo PFAD ...]
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

data="session-monitor/sessions-data.js"
tmp="$(mktemp "${TMPDIR:-/tmp}/dkz-sessions.XXXXXX.js")"
trap 'rm -f "$tmp"' EXIT

python="${PYTHON:-python3}"

count() {  # Anzahl Sessions in einer erzeugten Datei; 0 wenn es sie nicht gibt
    [ -f "$1" ] || { echo 0; return; }
    grep -c '"short":' "$1" || true
}

before="$(count "$data")"

merge_args=()
[ -f "$data" ] && merge_args=(--merge-from "$data")

"$python" scripts/scan-claude-sessions.py "${merge_args[@]}" --out "$tmp" "$@"

after="$(count "$tmp")"

if [ "$after" -lt "$before" ]; then
    echo "Abbruch: Session-Zahl wuerde von $before auf $after sinken — $data bleibt unveraendert." >&2
    exit 1
fi

mv "$tmp" "$data"
trap - EXIT
echo "Session-Monitor aktualisiert: $before -> $after Sessions in $repo_root/$data"
