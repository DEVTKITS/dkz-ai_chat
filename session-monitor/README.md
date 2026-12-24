# 🛰️ Claude Session Monitor

Visualisiert die **parallel laufenden Claude-Code-Chats** und verknüpft sie mit der **Git-Historie**:
Welche Session lief wann, wie lange, auf welchem Branch — und welcher Commit stammt aus welchem Chat.

## Nutzung

```bash
# 1. Daten aus den echten Transkripten erzeugen
python3 scripts/scan-claude-sessions.py

# 2. Viewer oeffnen (funktioniert auch direkt per file://)
open session-monitor/index.html
```

Optionen:

```bash
python3 scripts/scan-claude-sessions.py \
    --claude-root ~/.claude \                 # Wurzel der Transkripte
    --out session-monitor/sessions-data.js \  # Ziel fuer den Viewer
    --json /tmp/sessions.json \               # zusaetzlich als reines JSON
    --repo /pfad/zu/weiterem/repo \\          # zusaetzliches Repo (wiederholbar)
    --merge-from alte-sessions-data.js        # Sessions aus einem frueheren Lauf behalten
```

## Automatisch aktualisieren

Claude-Code-Transkripte liegen immer auf **der Maschine, auf der der Chat lief**. Ein Rechner sieht
also nie die Sessions der anderen, und ein Cloud-Container verliert seine beim Neustart. `--merge-from`
loest das: der Scanner vereinigt den frischen Scan mit einem frueheren Stand (Sessions per `id`,
Repos per `path`, der jeweils vollstaendigere Datensatz gewinnt) und rechnet die Ueberlappungen
danach neu ueber den gesamten Satz. Mehrfaches Mergen ist idempotent.

Damit laeuft eine Aktualisierung immer nach demselben Muster — bisherigen Stand laden, neu scannen,
dazumergen:

```bash
python3 scripts/scan-claude-sessions.py \
    --merge-from session-monitor/sessions-data.js \
    --out session-monitor/sessions-data.js
```

Auf dem eigenen Rechner laesst sich das an einen Cronjob oder einen Claude-Code-`SessionStart`-Hook
haengen; fuer die veroeffentlichte Seite uebernimmt das eine geplante Aufgabe, die den Stand aus dem
Artifact zieht, neu scannt, mergt und die Seite neu veroeffentlicht.

## Zweite Datenquelle: die Sessions des Kontos

Transkripte sieht immer nur *eine* Maschine. Die Liste der Sessions eines Claude-Kontos sieht dagegen
**alle** — dafuer ohne Transkript-Tiefe: keine Tokens, keine Tools, kein Branch, kein erster Prompt.
Beides zusammen ergibt das vollstaendige Bild.

```bash
# 1. Sessionliste besorgen (Claude Code Remote: list_sessions, mine=true) und als JSON ablegen,
#    eine Zeile je Session:
#    [id, titel, created_at, updated_at, session_status, status_bucket, origin, environment, notiz, unread]
# 2. Transkripte dieser Maschine scannen
python3 scripts/scan-claude-sessions.py --out session-monitor/sessions-data.js
# 3. Kontoliste daruebermischen; --link verschmilzt einen Kontoeintrag mit seinem Transkript
python3 scripts/import-account-sessions.py session-monitor/account-sessions.json \
    --link session_01ABC...=<transkript-uuid>
```

Weil die Spanne eines Kontoeintrags von der Anlage bis zur letzten Aktivitaet reicht — bei vielen
Chats also ueber Monate —, waere ein Vergleich der vollen Spannen wertlos: dann waere jede Session
mit jeder "parallel". Der Importer vergleicht deshalb die **letzte Aktivitaet**: zwei Sessions gelten
als gleichzeitig aktiv, wenn ihre letzten Lebenszeichen hoechstens 6 Stunden auseinanderliegen
(`--parallel-window-hours`).

Die Seite faerbt und gruppiert Kontoeintraege nach Status: laeuft gerade, wartet auf dich, zur
Durchsicht, fertig, fehlgeschlagen.

## Git-Historie mehrerer Repos

Der Graph liest `git log` aus Checkouts auf der Platte. Damit nicht jedes Projekt vollstaendig
geklont werden muss, legt `scripts/fetch-graph-repos.sh` **bare**-Klone mit `--filter=blob:none`
an: nur Commits und Branches, keine Dateien — 16 Repos zusammen wenige MB.

```bash
./scripts/fetch-graph-repos.sh                 # Historien holen (Standard: /home/user/graph-repos)
python3 scripts/scan-claude-sessions.py $(for d in /home/user/graph-repos/*; do printf -- '--repo %s ' "$d"; done) \
    --out session-monitor/sessions-data.js
python3 scripts/import-account-sessions.py session-monitor/account-sessions.json
```

Wichtig: `git clone --depth` holt nur den Haupt-Branch. Das Skript zieht deshalb anschliessend
`fetch '+refs/heads/*:refs/heads/*'` nach — sonst fehlen genau die `claude/*`-Branches.

### Commit zu Chat zuordnen, auch ohne Transkript

Claude Code haengt an viele Branchnamen die ID der Session, aus der sie stammen:
`claude/app-builder-menu-011CUpfsV4fE8LtmVcRWs51z` gehoert zu `session_011CUpfsV4fE8LtmVcRWs51z`.
Der Importer wertet das aus und verknuepft Branch und Session — auch dort, wo das Transkript
laengst weg ist. Branches ohne diese Endung bleiben unverknuepft; geraten wird nichts.

## Was angezeigt wird

| Bereich | Inhalt |
|:--|:--|
| **Kennzahlen** | Sessions, Projekte, Branches, parallele Überlappungen, Tokens, API-Fehler |
| **Zeitachse** | Swimlane pro Session auf gemeinsamer Zeitachse — Überlappung = paralleles Arbeiten (gelb umrandet) |
| **Sessions** | Erster Prompt, Branch, Laufzeit, Turns, Tokens, Modelle, Tools, Subagenten, Fehler |
| **Git-Historie** | Commit-Graph mit Lanes und Merges; 🛰️ markiert Commits/Branches einer Session |

## Datenquelle

Claude Code schreibt pro Session eine JSONL-Datei:

```
~/.claude/projects/<projekt-slug>/<sessionId>.jsonl
```

Der Scanner liest daraus ausschließlich **Metadaten**:
`sessionId`, `cwd`, `gitBranch`, `timestamp`, `type`, `isSidechain`, `isApiErrorMessage`,
`message.model`, `message.usage` und Tool-Namen. Nachrichteninhalte werden **nicht** übernommen —
einzige Ausnahme ist der erste Prompt (auf 220 Zeichen gekürzt) als Titel der Session.

Die Git-Daten kommen aus `git for-each-ref` und `git log --all` des jeweiligen Repos,
die Zuordnung Session→Branch über das `gitBranch`-Feld der Transkripte.

## Sicherheit

`sessions-data.js` ist **bewusst gitignored**: die Datei enthält lokale Pfade und den ersten Prompt
jeder Session. Sie wird lokal erzeugt und nie committet — im Repo liegen nur Generator und Viewer.

## Warum `.js` statt `.json`

Der Viewer wird oft direkt per `file://` geöffnet. Ein `fetch()` auf eine lokale `.json` scheitert
dort an der Same-Origin-Policy (das ist die klassische Ursache für eine weiße Seite), ein
`<script src>` dagegen nicht. Der Generator schreibt deshalb `window.DKZ_SESSIONS = {...}`.

Uebergabe und lokale Einrichtung: [`../HANDOFF.md`](../HANDOFF.md).
