#!/usr/bin/env python3
"""Sessiondaten als eigenstaendige JSON-Dateien ausgeben.

Zwei Ebenen, streng getrennt, damit niemand die eine fuer die andere haelt:

  archive/sessions.json              Metadaten ALLER Sessions des Kontos — Titel, Zeiten, Status,
                                     offene Rueckfrage, verknuepfter Branch. KEIN Nachrichtentext.
  archive/transcripts/<id>.json      Der vollstaendige Verlauf, aber nur dort, wo das Transkript
                                     auf dieser Maschine wirklich liegt. Transkripte leben im
                                     Container, der den Chat gefahren hat; die uebrigen sind weg.

Den vollstaendigen Verlauf aller Chats liefert nur der offizielle Datenexport des Kontos
(Einstellungen -> Datenschutz -> Daten exportieren). Dafuer ist --import-export vorgesehen; es
wird erst gebaut, wenn das Archiv vorliegt, weil sein Aufbau sonst nur geraten waere.
"""
import argparse
import json
from datetime import datetime
from pathlib import Path

META_FIELDS = (
    "id", "short", "title", "start", "end", "durationSec", "status", "statusLabel",
    "sessionStatus", "origin", "environment", "note", "unread", "branch", "repo",
    "models", "totalTokens", "userTurns", "assistantTurns", "parallelWith", "source",
)


def load_payload(path):
    text = Path(path).read_text(encoding="utf-8")
    marker = "window.DKZ_SESSIONS"
    if marker in text:
        text = text.split(marker, 1)[1].split("=", 1)[-1].strip().rstrip(";").strip()
    return json.loads(text)


def read_transcript(path):
    """Eine JSONL-Transkriptdatei als Liste von Ereignissen lesen; kaputte Zeilen werden gezaehlt."""
    events, broken = [], 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                broken += 1
    return events, broken


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default="session-monitor/sessions-data.js")
    ap.add_argument("--out-dir", default="archive")
    ap.add_argument("--transcripts", default=str(Path.home() / ".claude" / "projects"))
    ap.add_argument("--with-transcripts", action="store_true",
                    help="vorhandene Transkripte mit ausgeben (enthalten Prompt-Text: vorher scannen)")
    ap.add_argument("--import-export", default=None,
                    help="offizielles Export-Archiv des Kontos (noch nicht unterstuetzt)")
    args = ap.parse_args()

    if args.import_export:
        raise SystemExit(
            "Das Einlesen des offiziellen Datenexports ist noch nicht gebaut. Sein Aufbau steht "
            "erst fest, wenn das Archiv vorliegt — bis dahin waere jede Annahme darueber geraten."
        )

    payload = load_payload(args.data)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    sessions = [{k: s.get(k) for k in META_FIELDS if k in s} for s in payload["sessions"]]
    index = {
        "builtAt": datetime.now().astimezone().isoformat(),
        "count": len(sessions),
        "contains": "Metadaten der Sessions. Kein Nachrichtentext.",
        "sessions": sessions,
    }
    (out_dir / "sessions.json").write_text(
        json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    written, skipped = 0, 0
    if args.with_transcripts:
        root = Path(args.transcripts)
        tdir = out_dir / "transcripts"
        tdir.mkdir(parents=True, exist_ok=True)
        for file in sorted(root.rglob("*.jsonl")) if root.exists() else []:
            events, broken = read_transcript(file)
            if not events:
                skipped += 1
                continue
            (tdir / f"{file.stem}.json").write_text(
                json.dumps({
                    "transcriptId": file.stem,
                    "project": file.parent.name,
                    "events": len(events),
                    "brokenLines": broken,
                    "exportedAt": datetime.now().astimezone().isoformat(),
                    "log": events,
                }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            written += 1

    print(f"{len(sessions)} Sessions -> {out_dir / 'sessions.json'}")
    if args.with_transcripts:
        print(f"{written} Transkript(e) ausgegeben, {skipped} leer uebersprungen "
              f"-> {out_dir / 'transcripts'}")
    else:
        print("Transkripte nicht ausgegeben (--with-transcripts setzt das, nach dem Secret-Scan).")


if __name__ == "__main__":
    main()
