#!/usr/bin/env python3
"""Kontosessions in den Session-Monitor einspeisen.

Claude-Code-Transkripte liegen nur auf der Maschine, auf der der Chat lief — ein Cloud-Container
sieht also genau seine eigene. Die Liste der Sessions eines Kontos sieht dagegen *alle*, nur ohne
Transkript-Tiefe (keine Tokens, keine Tools, kein Branch).

Dieses Skript nimmt eine solche Liste und mischt sie in die Daten des Monitors. Wo fuer eine Session
zusaetzlich ein Transkript vorliegt, werden dessen Kennzahlen in den Kontoeintrag uebernommen und der
doppelte Transkript-Eintrag entfernt (--link KONTO_ID=TRANSKRIPT_ID).

Eingabeformat (JSON, eine Zeile je Session):
  [id, titel, created_at, updated_at, session_status, status_bucket, origin, environment, notiz, unread]
"""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path


def load_payload(path):
    """Eine erzeugte sessions-data.js (oder rohes JSON) zurueck in ein Dict lesen."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return None
    marker = "window.DKZ_SESSIONS"
    if marker in text:
        text = text.split(marker, 1)[1].split("=", 1)[-1].strip().rstrip(";").strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def parse_ts(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


STATUS_LABEL = {
    "WORKING": "laeuft",
    "BLOCKED": "wartet auf dich",
    "REVIEW_READY": "zur Durchsicht",
    "COMPLETED": "fertig",
    "FAILED": "fehlgeschlagen",
}


def build(row):
    sid, title, created, updated, sess_status, bucket, origin, env, note, unread = (list(row) + [""] * 10)[:10]
    start, end = parse_ts(created), parse_ts(updated)
    return {
        "id": sid,
        "short": sid.replace("session_", "")[:8],
        "title": title,
        "cwd": "",
        "project": title,
        "branch": "",
        "start": created,
        "end": updated,
        "durationSec": int((end - start).total_seconds()) if start and end else 0,
        "version": "",
        "models": [],
        "tools": {},
        "types": {},
        "tokens": {},
        "totalTokens": 0,
        # Kein kuenstlicher Fehlereintrag fuer FAILED: der Status traegt das schon, und ein
        # erfundener HTTP-Code waere eine Behauptung ueber etwas, das wir nicht gesehen haben.
        "errors": [],
        "sidechain": 0,
        "userTurns": 0,
        "assistantTurns": 0,
        "firstPrompt": "",
        "status": bucket,
        "statusLabel": STATUS_LABEL.get(bucket, bucket.lower()),
        "sessionStatus": sess_status,
        "origin": origin,
        "environment": env,
        "note": note,
        "unread": bool(unread),
        "source": "account",
        "parallelWith": [],
    }


# Kennzahlen, die nur ein Transkript kennt — sie werden in den Kontoeintrag uebernommen.
TRANSCRIPT_FIELDS = (
    "cwd", "branch", "version", "models", "tools", "types", "tokens", "totalTokens",
    "sidechain", "userTurns", "assistantTurns", "firstPrompt",
)


def fold_transcript(account, transcript):
    """Transkript-Kennzahlen in den Kontoeintrag ziehen; Zeitraum auf die weitere Spanne dehnen."""
    for field in TRANSCRIPT_FIELDS:
        if transcript.get(field):
            account[field] = transcript[field]
    account["errors"] = transcript.get("errors") or account["errors"]
    account["source"] = "account+transcript"
    for key, pick in (("start", min), ("end", max)):
        a, t = parse_ts(account.get(key)), parse_ts(transcript.get(key))
        if a and t:
            account[key] = account[key] if pick(a, t) is a else transcript[key]
    s, e = parse_ts(account["start"]), parse_ts(account["end"])
    if s and e:
        account["durationSec"] = int((e - s).total_seconds())
    return account


def link_branches(sessions, repos):
    """Branches ihren Sessions zuordnen.

    Claude Code haengt an viele Branchnamen die ID der Session, aus der sie stammen
    (`claude/app-builder-menu-011CUpfsV4fE8LtmVcRWs51z`). Damit laesst sich die Git-Spur auch dort
    einem Chat zuordnen, wo kein Transkript mehr existiert — ohne diese Endung geht es nicht, und
    dann bleibt der Eintrag eben leer. Es wird nur zugeordnet, was exakt passt.
    """
    by_suffix = {}
    for session in sessions:
        suffix = session["id"].split("session_", 1)[-1]
        if suffix:
            by_suffix[suffix] = session

    linked = 0
    for repo in repos:
        repo_name = repo.get("name", "")
        for branch in repo.get("branches", []):
            name = branch.get("name", "")
            for suffix, session in by_suffix.items():
                if name.endswith(suffix) and not session.get("branch"):
                    session["branch"] = name
                    session["repo"] = repo_name
                    linked += 1
                    break

    # Sessions, deren Branch aus dem Transkript stammt, kennen ihn, aber nicht das Repo dazu.
    for session in sessions:
        if session.get("branch") and not session.get("repo"):
            for repo in repos:
                if any(b.get("name") == session["branch"] for b in repo.get("branches", [])):
                    session["repo"] = repo.get("name", "")
                    break
    return linked


def mark_parallel(sessions, window_hours=6):
    """Welche Sessions zuletzt zur gleichen Zeit aktiv waren.

    Fuer Kontoeintraege waere ein Vergleich der vollen Spanne wertlos: sie reicht von der Anlage bis
    zur letzten Aktivitaet, also bei fast allen ueber Monate — dann ist trivialerweise jede mit jeder
    "parallel". Aussagekraeftig ist stattdessen der letzte Lebenszeichen: zwei Sessions gelten als
    parallel, wenn ihre letzte Aktivitaet hoechstens `window_hours` auseinander liegt.
    """
    window = timedelta(hours=window_hours)
    marks = [(s, parse_ts(s.get("end"))) for s in sessions]
    for session, end in marks:
        session["parallelWith"] = [
            other["short"]
            for other, o_end in marks
            if other["id"] != session["id"] and end and o_end and abs(end - o_end) <= window
        ]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("accounts", help="JSON-Datei mit der Sessionliste des Kontos")
    ap.add_argument("--into", default="session-monitor/sessions-data.js",
                    help="vorhandene Monitor-Daten, in die gemischt wird (wird ueberschrieben)")
    ap.add_argument("--out", default=None, help="Ziel (Standard: --into)")
    ap.add_argument("--parallel-window-hours", type=float, default=6,
                    help="Abstand der letzten Aktivitaet, bis zu dem zwei Sessions als parallel gelten")
    ap.add_argument("--link", action="append", default=[], metavar="KONTO_ID=TRANSKRIPT_ID",
                    help="Kontoeintrag mit einem Transkript-Eintrag verschmelzen (wiederholbar)")
    args = ap.parse_args()

    rows = json.loads(Path(args.accounts).read_text(encoding="utf-8"))
    payload = load_payload(args.into) or {"generatedAt": "", "claudeRoot": "", "sessions": [], "repos": []}

    existing = {s["id"]: s for s in payload.get("sessions", []) if isinstance(s, dict) and s.get("id")}
    for row in rows:
        record = build(row)
        previous = existing.get(record["id"])
        if previous and previous.get("source", "").startswith("account"):
            # frueher schon importiert: Transkript-Tiefe nicht verlieren
            record = fold_transcript(record, previous)
        existing[record["id"]] = record

    linked = 0
    for pair in args.link:
        account_id, _, transcript_id = pair.partition("=")
        account, transcript = existing.get(account_id), existing.get(transcript_id)
        if not account or not transcript:
            print(f"Nicht verknuepft (unbekannte ID): {pair}", file=sys.stderr)
            continue
        existing[account_id] = fold_transcript(account, transcript)
        del existing[transcript_id]
        linked += 1

    sessions = sorted(existing.values(), key=lambda s: s.get("start") or "")
    branch_links = link_branches(sessions, payload.get("repos", []))
    mark_parallel(sessions, args.parallel_window_hours)
    payload["sessions"] = sessions
    payload["generatedAt"] = datetime.now().astimezone().isoformat()

    out = Path(args.out or args.into)
    out.write_text(
        "// Generated by scripts/import-account-sessions.py — do not edit by hand.\n"
        "window.DKZ_SESSIONS = " + json.dumps(payload, indent=2, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )
    parallel = sum(1 for s in sessions if s["parallelWith"])
    print(f"{len(sessions)} Session(s), {linked} mit Transkript verschmolzen, "
          f"{branch_links} mit Git-Branch verknuepft, {parallel} zuletzt gleichzeitig aktiv -> {out}")


if __name__ == "__main__":
    main()
