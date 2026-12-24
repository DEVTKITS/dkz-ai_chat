#!/usr/bin/env bash
# Reine Historien-Klone fuer den Git-Graph des Session-Monitors.
#
# Es werden *bare* Klone mit --filter=blob:none angelegt: nur Commits und Branches, keine Dateien.
# Alle 16 Repos zusammen liegen damit im einstelligen MB-Bereich statt bei Gigabytes.
#
# Zwei Schritte je Repo, und der zweite ist der wichtige: `git clone --depth` holt nur den
# Haupt-Branch. Genau die claude/*-Branches wuerden also fehlen — der nachgezogene Fetch holt sie.
#
# Nutzung:  ./scripts/fetch-graph-repos.sh [zielverzeichnis]   (Standard: /home/user/graph-repos)
set -uo pipefail

target="${1:-/home/user/graph-repos}"
depth="${GRAPH_DEPTH:-60}"

# Oeffentliche Repos; private brauchen vorher add_repo. Verzeichnisname: owner~repo
# (der Scanner macht daraus beim Anzeigen wieder owner/repo).
repos=(
    DEVTKITS/DkZ
    DEVTKITS/skills
    7IKED/LEETED-R14-PRO
    7IKED/LEETERM-WEB-TM
    7IKED/LEETED-BRAND-SUITE
    7IKED/4poxxx
    7IKED/7iked-antigravity-conversations-master
    L-T-D-1337/CS2-Ultimate-Optimization
    L-T-D-1337/LEETED-CS2-Live-Steam-CFG-Suite
    L-T-D-1337/LEETED-CS2-FACEIT-TGF-Collection
    DkZ-DEVKiTZ/dkz-second-brain
    DkZ-DEVKiTZ/dkz-agentos-collection
    DkZ-DEVKiTZ/dkz-ai-agent-playground
    DkZ-DEVKiTZ/dkz-conversations-brain-archive
    EDEN-STREET/LAPTOP-OS
)

mkdir -p "$target"
cd "$target" || exit 1

for repo in "${repos[@]}"; do
    dir="${repo//\//\~}"
    if [ ! -d "$dir" ]; then
        # Nacheinander, nie parallel: der Git-Proxy der Session erlaubt nur zwei gleichzeitige
        # Uebertragungen je Repo und antwortet sonst mit 429.
        GIT_LFS_SKIP_SMUDGE=1 git clone --bare --filter=blob:none --depth "$depth" \
            "https://github.com/$repo" "$dir" >/dev/null 2>&1 || { echo "FEHLT  $repo"; continue; }
    fi
    git -C "$dir" config remote.origin.fetch '+refs/heads/*:refs/heads/*'
    git -C "$dir" fetch --depth "$depth" origin '+refs/heads/*:refs/heads/*' >/dev/null 2>&1
    printf '%-48s %2s Branch(es)\n' "$repo" "$(git -C "$dir" for-each-ref refs/heads --format='%(refname:short)' | wc -l)"
done

echo
echo "Fertig. Fuer den Scanner:"
echo "  python3 scripts/scan-claude-sessions.py \$(for d in $target/*; do printf -- '--repo %s ' \"\$d\"; done) --out session-monitor/sessions-data.js"
