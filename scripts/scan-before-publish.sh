#!/usr/bin/env bash
# Secret- und PII-Scan vor jeder Veroeffentlichung.
#
# Prueft Arbeitsbaum UND erreichbare Historie eines Repos (oder eine einzelne Datei) auf
# Zugangsdaten und personenbezogene Spuren.
#
# Zwei getrennte Zahlen, weil sie Verschiedenes bedeuten:
#   findings  Zugangsdaten und unvollstaendige Klone. Das sperrt die Veroeffentlichung.
#   pii       Mailadressen. Das sperrt nichts, muss aber vor einer oeffentlichen Freigabe
#             angesehen werden — in einem privaten Spiegel ist es kein Leck.
#
# Exit 0 = keine Zugangsdaten, Exit 1 = Zugangsdaten gefunden, Exit 2 = Aufruffehler.
#
# Es wird bewusst eher zu viel gemeldet als zu wenig: ein Fehlalarm kostet einen Blick, ein
# uebersehener Schluessel kostet den Schluessel.
#
# Nutzung:
#   ./scripts/scan-before-publish.sh <pfad> [<pfad> ...]
#   ./scripts/scan-before-publish.sh --json <pfad>      # Ergebnis als JSON (fuer den Katalog)
set -uo pipefail

json=0
[ "${1:-}" = "--json" ] && { json=1; shift; }
[ $# -eq 0 ] && { echo "Aufruf: $0 [--json] <pfad> [...]" >&2; exit 2; }

# Muster, die auf Zugangsdaten hindeuten. ERE, damit grep -E ueberall gleich arbeitet.
secrets='sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}'
secrets="$secrets"'|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|xox[baprs]-[A-Za-z0-9-]{10,}'
secrets="$secrets"'|(api[_-]?key|secret|password|passwd|token)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"']{16,}'
# Personenbezug: Mailadressen ausser den offensichtlich unpersoenlichen.
pii='[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}'
pii_ok='noreply@|example\.(com|org)|@users\.noreply\.github\.com|localhost'

total=0
pii_total=0
results=""

report() {  # name anzahl art beispiel
    if [ "$3" = "mail" ]; then pii_total=$((pii_total + $2)); else total=$((total + $2)); fi
    if [ "$json" -eq 1 ]; then
        results="$results{\"target\":\"$1\",\"kind\":\"$3\",\"hits\":$2},"
    elif [ "$2" -gt 0 ]; then
        printf '  %-10s %3d Treffer  %s\n' "$3" "$2" "${4:-}"
    fi
}

for target in "$@"; do
    [ "$json" -eq 0 ] && echo "== $target"
    if [ ! -e "$target" ]; then
        [ "$json" -eq 0 ] && echo "  FEHLT" >&2
        report "$target" 1 fehlt
        continue
    fi

    if [ -d "$target" ] && git -C "$target" rev-parse --git-dir >/dev/null 2>&1; then
        # Teilweise oder flach geklonte Repos haben die Blobs gar nicht lokal. `git grep` wuerde sie
        # einzeln uebers Netz nachladen — das dauert ewig und prueft am Ende doch nicht die ganze
        # Historie. Solche Klone werden darum NICHT als geprueft ausgegeben, sondern als ungeeignet.
        partial=$(git -C "$target" config --get remote.origin.partialclonefilter || true)
        shallow=$(git -C "$target" rev-parse --is-shallow-repository 2>/dev/null || echo false)
        if [ -n "$partial" ] || [ "$shallow" = "true" ]; then
            [ "$json" -eq 0 ] && echo "  UNGEEIGNET: unvollstaendiger Klon (partial/shallow) — vollstaendig klonen"
            report "$target" 1 unvollstaendig
            continue
        fi

        # Historie: jeden erreichbaren Blob durchsuchen. Ein geloeschter Schluessel steckt noch drin.
        hist=$(timeout 300 git -C "$target" grep -aEIl "$secrets" --all-match \
               $(git -C "$target" rev-list --all 2>/dev/null) 2>/dev/null | wc -l)
        report "$target" "$hist" historie "(Blobs mit Treffer)"
        mails=$(timeout 120 git -C "$target" grep -ahoE "$pii" HEAD 2>/dev/null \
                | grep -ivE "$pii_ok" | sort -u | wc -l)
        report "$target" "$mails" mail
    else
        # grep -c liefert bei 0 Treffern Exit 1; ein "|| echo 0" wuerde eine zweite Zahl anhaengen.
        hits=$(grep -aEc "$secrets" "$target" 2>/dev/null | head -1)
        report "$target" "${hits:-0}" datei
        mails=$(grep -ahoE "$pii" "$target" 2>/dev/null | grep -ivE "$pii_ok" | sort -u | wc -l)
        report "$target" "${mails:-0}" mail
    fi
done

if [ "$json" -eq 1 ]; then
    printf '{"ranAt":"%s","findings":%d,"pii":%d,"detail":[%s]}\n' \
        "$(date -Iseconds)" "$total" "$pii_total" "${results%,}"
else
    echo
    if [ "$total" -eq 0 ]; then echo "KEINE ZUGANGSDATEN gefunden"; else echo "ZUGANGSDATEN: $total — nicht veroeffentlichen"; fi
    [ "$pii_total" -gt 0 ] && echo "Mailadressen: $pii_total — vor einer oeffentlichen Freigabe ansehen"
fi

[ "$total" -eq 0 ] || exit 1
