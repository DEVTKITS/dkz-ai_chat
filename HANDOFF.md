# 🤝 HANDOFF — dkz-ai_chat / Session Monitor

**Stand:** 2026-12-19 · **Branch:** `claude/terminal-chat-tools-l3b9q5` · **HEAD:** siehe `git log -1`

Dieses Dokument ist ein Handoff **auf beiden Seiten**:

- **Seite A — Cloud:** was die Cloud-Session hier gebaut hat, was dort laeuft, was sie *nicht* sehen kann.
- **Seite B — Lokal:** was auf deinem eigenen Rechner passieren muss, damit deine parallelen
  Claude-Code-Chats im Monitor ueberhaupt auftauchen.

Grundregel dieses Dokuments: **nur Verifiziertes steht als Fakt.** Alles Ungepruefte ist als
`(ungeprueft)` markiert.

---

## 0. Warum es zwei Seiten gibt

Claude Code schreibt pro Chat ein Transkript nach:

```
<CLAUDE_ROOT>/projects/<projekt-slug>/<sessionId>.jsonl
```

Dieses Transkript liegt **ausschliesslich auf der Maschine, auf der der Chat lief**. Es gibt keinen
zentralen Server, von dem man sie alle abholen koennte.

Daraus folgt direkt:

| | sieht | sieht nicht |
|:--|:--|:--|
| **Cloud-Container (hier)** | genau die eine Session, die gerade laeuft | jeden Chat auf deinem Rechner |
| **Dein Rechner** | alle lokalen Chats, aller Projekte | die Cloud-Sessions |

Und: der Cloud-Container ist **ephemer**. Wird er ersetzt, ist sein `~/.claude` weg.

Der Monitor loest das nicht durch Magie, sondern durch **Merge**: jeder Lauf vereinigt den frischen
Scan mit einem frueheren Stand. Deshalb muessen *beide* Seiten in denselben Stand mergen — sonst
sieht man immer nur die halbe Wahrheit.

---

## Seite A — Cloud (fertig, laeuft)

### A.1 Was gebaut wurde

| Datei | Zweck |
|:--|:--|
| `scripts/scan-claude-sessions.py` | Scanner: liest Transkripte, sammelt Git-Historie, schreibt `window.DKZ_SESSIONS = {...}` |
| `session-monitor/index.html` | Viewer: Kennzahlen, Zeitachse mit Swimlanes, Session-Karten, Commit-Graph. Laeuft ueber `file://`, braucht keinen Server |
| `session-monitor/README.md` | Bedienung + Datenformat |
| `session-monitor/sessions-data.js` | **gitignored** (enthaelt lokale Pfade und Prompt-Text) |

Der Viewer laedt die Daten per `<script src="sessions-data.js">`, *nicht* per `fetch()` — ueber
`file://` wuerde ein `fetch()` an der Same-Origin-Policy scheitern.

### A.2 Der Merge-Vertrag (das Herzstueck)

```bash
python3 scripts/scan-claude-sessions.py \
    --merge-from session-monitor/sessions-data.js \
    --out        session-monitor/sessions-data.js
```

Regeln, so implementiert und getestet:

- **Sessions** werden per `id` vereinigt. Bei Kollision gewinnt der Datensatz mit dem **spaeteren
  `end`** — also der, der mehr vom Chat gesehen hat.
- **Repos** werden per `path` vereinigt; der frische Scan gewinnt (Git-Stand ist immer aktueller).
- **`parallelWith`** wird *nach* dem Merge ueber den **gesamten** Satz neu berechnet. Dadurch werden
  Ueberlappungen auch **maschinenuebergreifend** erkannt — zwei Chats auf zwei Rechnern, die zur
  selben Zeit liefen, erscheinen als parallel.
- Mehrfaches Mergen ist **idempotent** (dreimal hintereinander getestet, Ergebnis identisch bis auf
  `generatedAt`).
- Ist die `--merge-from`-Datei kaputt oder nicht da: Warnung auf stderr, normaler Scan laeuft weiter.
  Kein Abbruch.

**Das ist der Vertrag, an den sich beide Seiten halten muessen. Wer ohne `--merge-from` scannt,
loescht die Sessions der jeweils anderen Seite.**

### A.3 Was in der Cloud automatisch laeuft

- **Artefakt:** <https://claude.ai/artifact/YRq9rGZS8sj3G5kqeV7SZh> (privat, Version 4)
- **Geplante Aufgabe:** taeglich `43 20 * * *` UTC — seit dem 2026-12-23 auf die **Kontoliste**
  umgestellt und wieder aktiv. Pro Lauf: Sessionliste des Kontos holen (`list_sessions`, `mine=true`,
  durchblaettern) → Transkripte dieser Maschine scannen → Kontoliste daruebermischen → pruefen, dass
  die Zahl nicht unter den letzten Stand faellt (49) → neu veroeffentlichen.
- Laeuft alles glatt und hat sich nichts geaendert, gibt es bewusst **keine Meldung**.
- Die PR-Beobachtung auf `7iked/dkz-ai_chat#1` bleibt abgeschaltet.

### A.3b Was die Kontoliste liefert — und was nicht

Sie sieht **alle 49 Sessions** des Kontos, mit Titel, Anlage, letzter Aktivitaet, Status
(laeuft / wartet auf dich / zur Durchsicht / fertig / fehlgeschlagen), Herkunft und der offenen
Rueckfrage. Sie liefert **keine** Transkript-Tiefe: keine Tokens, keine Tools, keinen Branch, keinen
ersten Prompt. Die bekommt eine Session nur dort, wo ihr Transkript liegt; `--link` verschmilzt
beides zu einem Eintrag.

### A.4 Was die Cloud-Seite *nicht* kann — ehrlich

| | Status |
|:--|:--|
| Alle Sessions des Kontos auflisten | **ja** — ueber die Kontoliste, seit 2026-12-23 |
| Transkript-Tiefe deiner lokalen Chats | **nein** — die Transkripte liegen nur bei dir |
| Auf deinen Rechner zugreifen | **nein** — es ist kein Remote-Control-Ordner freigegeben |
| VPS / Odysseus / Ollama pruefen | **nein** — aus diesem Container nicht erreichbar |
| `C:\DEVKiTZ\...`-Pfade pruefen | **nein** |
| Supabase pruefen | **nein** — keine Credentials, kein Zugang |
| PR-Status lesen | **nein, derzeit** — siehe A.5 |

### A.5 Offener Blocker: Repo-Umzug

Das Repo wurde nach **`DEVTKITS/dkz-ai_chat`** umbenannt/transferiert. `git push` folgt dem Redirect
und funktioniert. **Lesender API-Zugriff nicht:** `gh api` liefert 403, und das Repo laesst sich nicht
zusaetzlich an diese Session haengen, weil schon ein gleichnamiges (`7iked/dkz-ai_chat`) dranhaengt —
eine Layout-Grenze, kein Rechteproblem.

**Folge:** die stuendlichen PR-Kontrollen laufen ins Leere. Entweder `DEVTKITS/dkz-ai_chat` in einer
**neuen** Session oeffnen, oder die Kontrollen abschalten.

---

## Seite B — Lokal (zu tun, bei dir)

### B.1 Einmalig: Repo holen

```bash
git clone <dein-remote> dkz-ai_chat
cd dkz-ai_chat
git checkout claude/terminal-chat-tools-l3b9q5
```

Voraussetzungen: `python3` (nur Standardbibliothek, keine Pakete) und `git`.

### B.2 Erster Lauf

```bash
python3 scripts/scan-claude-sessions.py
open session-monitor/index.html      # macOS · Linux: xdg-open · Windows: start
```

Jetzt stehen **deine** Sessions drin — und nur deine.

### B.3 Laufend aktuell halten

Im Repo liegt dafuer `scripts/session-monitor-sync.sh`. Es macht genau das Richtige: mergen statt
ueberschreiben, und nur schreiben, wenn die Session-Zahl nicht sinkt.

```bash
./scripts/session-monitor-sync.sh
```

Zwei Wege, das automatisch laufen zu lassen:

**Variante 1 — Claude-Code-Hook (empfohlen).** Aktualisiert bei jedem Start eines Chats.
In `~/.claude/settings.json`:

```json
{
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command",
                     "command": "/absoluter/pfad/zu/dkz-ai_chat/scripts/session-monitor-sync.sh" } ] }
    ]
  }
}
```

**Variante 2 — Cron.** Stuendlich:

```cron
0 * * * * /absoluter/pfad/zu/dkz-ai_chat/scripts/session-monitor-sync.sh >/dev/null 2>&1
```

*(ungeprueft: beides ist auf deinem Rechner nicht getestet worden — dieser Container hat keinen
Zugriff darauf. Das Skript selbst ist hier syntaktisch und im Trockenlauf geprueft.)*

### B.4 Mehrere Projekte in einem Bild

Der Scanner liest per Default **alle** Projekte unter `~/.claude/projects/`. Weitere Repos fuer den
Commit-Graph haengst du per `--repo` dran (wiederholbar):

```bash
python3 scripts/scan-claude-sessions.py \
    --merge-from session-monitor/sessions-data.js \
    --out        session-monitor/sessions-data.js \
    --repo ~/code/dkz-workspace \
    --repo ~/code/skills
```

### B.5 Windows

Unter Windows liegt die Wurzel typischerweise in `%USERPROFILE%\.claude` *(ungeprueft)*. Dann:

```powershell
python scripts\scan-claude-sessions.py `
    --claude-root $env:USERPROFILE\.claude `
    --merge-from session-monitor\sessions-data.js `
    --out        session-monitor\sessions-data.js
```

### B.6 Beide Seiten zusammenfuehren

Wenn Cloud *und* lokal in einem Bild stehen sollen:

1. Lokal scannen und mergen (B.3).
2. `session-monitor/sessions-data.js` in die Cloud-Session geben (hochladen oder Inhalt einfuegen).
3. Die Cloud-Seite mergt sie in das veroeffentlichte Artefakt.

Umgekehrt genauso: die Datei aus dem Artefakt ziehen und lokal als `--merge-from` benutzen.

**Nicht committen.** Die Datei ist bewusst gitignored: sie enthaelt lokale Pfade und Prompt-Text.
Dafuer gibt es keinen eingebauten Automatismus — der Austausch ist ein bewusster Handgriff, weil die
Daten sensibel sind.

---

## 1. Sicherheitsstand

Verifiziert (fruehere Durchlaeufe dieser Session):

- **0 Secrets** im Working Tree **und** in der erreichbaren Git-Historie.
- `.gitignore` deckt `.env` ab; `session-monitor/sessions-data.js` ist ausgenommen.
- Alle 5 HTML-Dateien deklarieren UTF-8; **0 Mojibake**; keine White Pages, keine toten Links.

Weiter gueltige Regeln:

- Logs, Export-JSON, OCR, Zugangsdaten und PII sind sensibel. Vor jedem Push: Secret-/PII-Scan.
- Gezielte `.gitignore`-Regeln statt `*.json` global. Schemas, Manifeste, `features.json` bleiben erlaubt.
- Git-Historie nie ohne Backup, Zielpruefung und Freigabe aendern.
- Ollama nur ueber Tunnel oder authentifizierten Reverse Proxy.

**Offene Aufgabe fuer dich:** der Anthropic-Key `sk-ant-api03-…`, der in einem eingefuegten
Chat-Verlauf auftauchte, sollte **rotiert** werden. Er ist nie in dieses Repo oder seine Historie
gelangt — das ist geprueft — aber er stand im Klartext in einem Chat.

---

## 2. Bekannte Eigenheiten

| Beobachtung | Erklaerung |
|:--|:--|
| `index.html` (Chat) zeigt 28 × `ERR_FILE_NOT_FOUND` | Die `../../shared/dkz-*.js` liegen im Schwester-Repo (Workspace), nicht hier. Standalone erwartbar, **kein Bug**. |
| Artefakt-Titel ignoriert den `title`-Parameter | Das `<title>`-Tag in `index.html` gewinnt immer. |

---

## 3. Offene Punkte

1. **Lokalen Sync einrichten** (B.3) — ohne das bleibt der Monitor einseitig.
2. **PR-Kontrollen** entweder abschalten oder in einer neuen Session auf `DEVTKITS/dkz-ai_chat` neu aufsetzen.
3. **Key rotieren** (Abschnitt 1).
4. Aus der urspruenglichen Mission unerledigt, weil von hier **nicht pruefbar**: VPS-Dienste,
   Odysseus/LLM-Adapter gegen echte Endpunkte, Supabase-Datenmodell, Ollama-Absicherung.
   Das braucht eine Session **auf** der jeweiligen Maschine.

---

## Archiv DEVKiTZ-Archive — Stand 24.12.2026

Gebaut und geprüft (nichts davon wirkt nach außen):

| Teil | Datei | Stand |
|---|---|---|
| Katalog | `scripts/build-archive-catalog.py` → `archive/catalog.json` | 16 Projekte, 553 Commits, 49 Sessions |
| Session-Export | `scripts/export-sessions-json.py` → `archive/sessions.json` | 49 Metadatensätze, kein Nachrichtentext |
| Secret-Scan | `scripts/scan-before-publish.sh` | 16/16 geprüft, **0 Zugangsdaten**, 109 Mailadressen |
| Spiegel-Klone | `scripts/mirror-to-org.sh fetch` → `/home/user/mirror-src` | 15 vollständige `--mirror`-Klone, 274 MB |
| Präsentation | `scripts/build-presentation.py` → `archive/presentation/` | 16 READMEs + ARCHIVE.json + Org-Profil |
| Freigabe-Steuerung | Archiv-Abschnitt im Monitor, Artifact-Datenbank `releases` | Pop-up je Projekt, Scan-Sperre aktiv |

### Was die Spiegelung blockiert

`gh api orgs/...` wird in dieser Session abgewiesen: *„sessions are bound to their configured
repositories. Use repository-scoped endpoints."* Organisationen und Repos lassen sich von hier
also **nicht anlegen** — weder die Org noch die 16 Ziel-Repos.

Was du tun musst, damit Schritt 5 laufen kann:
1. `github.com/organizations/new` → Organisation `DEVKiTZ-Archive`
2. Je Projekt ein leeres **privates** Repo mit demselben Namen (Liste: `scripts/archive-repos.txt`)
3. Die Claude-GitHub-App auf der neuen Organisation installieren

Danach: `./scripts/mirror-to-org.sh push --ja 7IKED/LEETED-BRAND-SUITE` als Test, dann der Rest.
Das Skript spiegelt nur Projekte, deren Scan sauber ist, und zählt danach die Refs auf beiden
Seiten gegen.

### Mailadressen im Code (keine Sperre, aber anzusehen)

Die meisten sind Platzhalter (`you@gmail.com`, `boss@company.com`) oder Autoren von Bibliotheken.
Echte Adressen stehen in `DEVTKITS/DkZ` (deine eigene), `7IKED/LEETED-BRAND-SUITE` und
`DkZ-DEVKiTZ/dkz-second-brain`. Solange die Spiegel privat sind, ist das kein Leck — vor einer
öffentlichen Freigabe ist es eins.
