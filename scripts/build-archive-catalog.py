#!/usr/bin/env python3
"""Archiv-Katalog aufbauen: was gibt es, wo soll es hin, was fehlt.

Der Katalog ist die Grundlage fuer die geplante Uebernahme in eine eigene GitHub-Organisation und
in einen Drive-Projektordner. Er erfindet nichts: jeder Eintrag sagt, was tatsaechlich vorliegt
(Repo-Historie, Sessiondaten, vollstaendiges Transkript) und was nicht.

Er wird in dieselbe sessions-data.js geschrieben, unter dem Schluessel "archive" — das Dashboard
davor bleibt unveraendert.
"""
import argparse
import json
from datetime import datetime
from pathlib import Path


def load_payload(path):
    text = Path(path).read_text(encoding="utf-8")
    marker = "window.DKZ_SESSIONS"
    if marker in text:
        text = text.split(marker, 1)[1].split("=", 1)[-1].strip().rstrip(";").strip()
    return json.loads(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="session-monitor/sessions-data.js")
    ap.add_argument("--org", default="", help="Zielorganisation auf GitHub (noch nicht angelegt: leer lassen)")
    ap.add_argument("--drive", default="Meine Ablage/DkZ/Projekte", help="Zielordner in Google Drive")
    ap.add_argument("--transcripts", default=str(Path.home() / ".claude" / "projects"),
                    help="Wurzel der lokal vorhandenen Transkripte")
    ap.add_argument("--out-dir", default="archive", help="Zielverzeichnis fuer catalog.json")
    ap.add_argument("--scans", default="archive/scans",
                    help="Verzeichnis mit den JSON-Ergebnissen von scan-before-publish.sh")
    ap.add_argument("--graph-repos", default="/home/user/graph-repos",
                    help="Verzeichnis der Historien-Klone (fuer die Herkunft owner/repo)")
    args = ap.parse_args()

    payload = load_payload(args.data)
    sessions, repos = payload["sessions"], payload.get("repos", [])

    # Welche Sessions haben hier wirklich ein vollstaendiges Transkript? Fast nie mehr als die
    # eigene: Transkripte leben im Container, der den Chat gefahren hat.
    have_transcript = {
        p.stem for p in Path(args.transcripts).rglob("*.jsonl")
    } if Path(args.transcripts).exists() else set()

    by_branch_repo = {}
    for session in sessions:
        if session.get("repo"):
            by_branch_repo.setdefault(session["repo"], []).append(session)

    entries = []
    for repo in sorted(repos, key=lambda r: r.get("name", "")):
        name = repo.get("name", "")
        linked = by_branch_repo.get(name, [])
        last = repo["commits"][0]["date"] if repo.get("commits") else ""
        short_name = name.split("/")[-1]
        entries.append({
            "repo": name,
            # Herkunft: owner/repo auf GitHub, sofern der Name sie traegt. Das lokal gescannte
            # Arbeitsrepo hat keinen Owner im Namen — dann bleibt das Feld leer statt geraten.
            "origin": name if "/" in name else "",
            "path": repo.get("path", ""),
            "branches": len(repo.get("branches", [])),
            "branchNames": [b.get("name", "") for b in repo.get("branches", [])],
            "commits": len(repo.get("commits", [])),
            "lastCommit": last,
            "sessions": [s["short"] for s in linked],
            "sessionIds": [s["id"] for s in linked],
            "target": f"{args.org}/{short_name}" if args.org else "",
            "drive": f"{args.drive}/{short_name}",
            # Wird vom Spiegel-Skript gesetzt; bis dahin ehrlich leer.
            "mirrored": "",
            "scan": {"ranAt": "", "findings": None, "pii": None},
        })

    full = [s for s in sessions if s.get("source", "").endswith("transcript")]
    catalog = {
        "builtAt": datetime.now().astimezone().isoformat(),
        "org": args.org,
        "orgStatus": "angelegt" if args.org else "noch nicht angelegt — nur der Kontoinhaber kann das",
        "drive": args.drive,
        "repos": entries,
        "counts": {
            "repos": len(entries),
            "commits": sum(e["commits"] for e in entries),
            "sessions": len(sessions),
            "sessionsWithBranch": sum(1 for s in sessions if s.get("branch")),
            "sessionsWithTranscript": len(full),
            "transcriptFiles": len(have_transcript),
        },
        # Ehrlich benannte Luecken, damit niemand den Katalog fuer vollstaendig haelt.
        "gaps": [
            "Vollstaendige Chatverlaeufe liegen nur fuer Sessions vor, deren Transkript auf DIESER "
            "Maschine liegt. Fuer alle anderen gibt es ausschliesslich die Metadaten der Kontoliste "
            "(Titel, Zeiten, Status, offene Rueckfrage) — keinen Nachrichtentext.",
            "Transkripte und Kontoliste enthalten Prompt-Text, Pfade und moeglicherweise "
            "personenbezogene Daten. Vor jeder Uebertragung nach GitHub oder Drive gehoert ein "
            "Secret- und PII-Scan davor; Ziel privat.",
            "Repos ohne claude/<session-id>-Branch lassen sich keinem Chat zuordnen.",
        ],
    }
    # Scan-Ergebnisse einhaengen, sofern vorhanden. Ohne Ergebnis bleibt findings auf null —
    # und das Dashboard sperrt die Freigabe, statt "ungeprueft" als "sauber" zu lesen.
    scan_dir = Path(args.scans)
    if scan_dir.is_dir():
        found = {}
        for file in scan_dir.glob("*.json"):
            try:
                found[file.stem.replace("~", "/")] = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
        for entry in catalog["repos"]:
            result = found.get(entry["repo"]) or found.get(entry["repo"] + ".git")
            if result:
                entry["scan"] = {"ranAt": result.get("ranAt", ""),
                                 "findings": result.get("findings"),
                                 "pii": result.get("pii"),
                                 "detail": result.get("detail", [])}
        catalog["counts"]["scanned"] = sum(
            1 for e in catalog["repos"] if e["scan"].get("findings") is not None)
        catalog["counts"]["clean"] = sum(
            1 for e in catalog["repos"] if e["scan"].get("findings") == 0)

    payload["archive"] = catalog

    # Zusaetzlich als eigenstaendige Datei: so laesst sich der Katalog nach Drive legen und jedem
    # gespiegelten Repo beilegen, ohne die ganze Monitor-Datei mitzuschleppen.
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "catalog.json").write_text(
        json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    Path(args.data).write_text(
        "// Generated by scripts/build-archive-catalog.py — do not edit by hand.\n"
        "window.DKZ_SESSIONS = " + json.dumps(payload, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8")
    c = catalog["counts"]
    print(f"Katalog: {c['repos']} Repos, {c['commits']} Commits, {c['sessions']} Sessions, "
          f"{c['sessionsWithBranch']} mit Branch, {c['sessionsWithTranscript']} mit vollem Verlauf "
          f"-> {out_dir / 'catalog.json'}")


if __name__ == "__main__":
    main()
