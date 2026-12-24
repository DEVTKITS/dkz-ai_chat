#!/usr/bin/env bash
# Repos vollstaendig klonen und in die Archiv-Organisation spiegeln.
#
# Zwei getrennte Schritte, absichtlich:
#   fetch   Vollstaendige --mirror-Klone unter MIRROR_DIR anlegen/auffrischen. Nur lesend,
#           keine Aussenwirkung. Grundlage fuer den Secret-Scan.
#   push    Ziel-Repo privat anlegen und --mirror pushen. Wirkt nach aussen; laeuft nur fuer
#           Repos, die der Scan sauber gemeldet hat, und nur mit --ja.
#
# Die Quelle wird nie veraendert: --mirror klont, es pusht nichts zurueck.
set -uo pipefail

ORG="${ORG:-DEVKiTZ-Archive}"
MIRROR_DIR="${MIRROR_DIR:-/home/user/mirror-src}"
LIST="${LIST:-scripts/archive-repos.txt}"

usage() { echo "Aufruf: $0 fetch | push --ja [repo ...]" >&2; exit 2; }
[ $# -ge 1 ] || usage
mode="$1"; shift

repos() { grep -vE '^\s*(#|$)' "$LIST"; }

case "$mode" in
fetch)
    mkdir -p "$MIRROR_DIR"
    for r in $(repos); do
        dest="$MIRROR_DIR/$(echo "$r" | tr '/' '~').git"
        if [ -d "$dest" ]; then
            echo "== auffrischen $r"
            git -C "$dest" remote update --prune >/dev/null 2>&1 || echo "  FEHLER beim Auffrischen" >&2
        else
            echo "== klonen $r"
            git clone --mirror --quiet "https://github.com/$r.git" "$dest" \
                || { echo "  FEHLER beim Klonen" >&2; continue; }
        fi
        printf '  %s Refs, %s\n' \
            "$(git -C "$dest" for-each-ref --format='x' | wc -l)" \
            "$(du -sh "$dest" | cut -f1)"
    done
    ;;
push)
    [ "${1:-}" = "--ja" ] || { echo "push braucht --ja: es legt Repos an und pusht." >&2; exit 2; }
    shift
    targets=${*:-$(repos)}
    for r in $targets; do
        name="${r##*/}"
        src="$MIRROR_DIR/$(echo "$r" | tr '/' '~').git"
        [ -d "$src" ] || { echo "$r: kein Klon unter $src — erst 'fetch'" >&2; continue; }

        # Keine Spiegelung ohne sauberen Scan. Der Scan prueft Arbeitsbaum und Historie.
        if ! ./scripts/scan-before-publish.sh "$src" >/dev/null; then
            echo "$r: Secret-Scan meldet Treffer — NICHT gespiegelt" >&2; continue
        fi

        echo "== $r -> $ORG/$name"
        if ! gh api "repos/$ORG/$name" >/dev/null 2>&1; then
            gh api -X POST "orgs/$ORG/repos" -f "name=$name" -F private=true \
                -f "description=Archiv-Spiegel von $r" >/dev/null \
                || { echo "  Ziel-Repo liess sich nicht anlegen" >&2; continue; }
        fi
        git -C "$src" push --mirror "https://github.com/$ORG/$name.git" \
            || { echo "  Push fehlgeschlagen" >&2; continue; }

        # Gegenprobe: gleiche Zahl Refs auf beiden Seiten, sonst ist der Spiegel unvollstaendig.
        a=$(git -C "$src" for-each-ref --format='x' | wc -l)
        b=$(git ls-remote "https://github.com/$ORG/$name.git" | wc -l)
        echo "  Refs Quelle $a / Ziel $b"
    done
    ;;
*) usage ;;
esac
