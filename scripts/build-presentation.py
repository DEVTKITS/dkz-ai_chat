#!/usr/bin/env python3
"""README.md und ARCHIVE.json je Projekt erzeugen, dazu das Profil der Organisation.

Alles stammt aus archive/catalog.json und archive/sessions.json — es wird nichts behauptet,
was dort nicht steht. Wo etwas fehlt (kein Chatverlauf, keine Session-Zuordnung), sagt der Text
das, statt die Luecke zu glaetten.

Die Dateien landen unter archive/presentation/<repo>/ und werden beim Spiegeln mitgegeben.
"""
import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path

# Markenzuordnung nach Owner bzw. Namensanfang. Bewusst grob: sie ordnet nur die Uebersicht.
BRANDS = [
    ("DkZ™",    lambda r: "DkZ" in r or "DEVTKITS" in r or "DEVKiTZ" in r),
    ("LEETED™", lambda r: "LEETED" in r.upper() or "L-T-D-1337" in r),
    ("7IKED",   lambda r: r.startswith("7IKED/")),
]


def brand_of(repo):
    for name, test in BRANDS:
        if test(repo):
            return name
    return "Weitere"


def fmt_date(value):
    if not value:
        return "unbekannt"
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).strftime("%d.%m.%Y")
    except ValueError:
        return value


def repo_readme(entry, sessions):
    repo = entry["repo"]
    lines = [
        f"# {repo.split('/')[-1]}",
        "",
        f"Archiv-Spiegel von `{entry.get('origin') or repo}`. Das Original bleibt bestehen und "
        "unveraendert; dies hier ist eine vollstaendige Kopie samt Branches und Tags.",
        "",
        "## Stand",
        "",
        f"| | |", "|---|---|",
        f"| Branches | {entry['branches']} |",
        f"| Commits (erfasst) | {entry['commits']} |",
        f"| Letzte Aenderung | {fmt_date(entry.get('lastCommit'))} |",
        f"| Marke | {brand_of(repo)} |",
        "",
    ]
    if entry.get("branchNames"):
        lines += ["## Branches", ""] + [f"- `{b}`" for b in entry["branchNames"]] + [""]

    lines += ["## Entstehung", ""]
    if sessions:
        lines += [
            f"{len(sessions)} Claude-Code-Session(en) haben an diesem Projekt gearbeitet. "
            "Zugeordnet ueber die Session-ID im Branchnamen:",
            "",
        ]
        for s in sessions:
            lines.append(
                f"- **{s.get('title') or s.get('short')}** — {s.get('statusLabel') or s.get('status')}, "
                f"zuletzt {fmt_date(s.get('end'))}"
                + (f", Branch `{s['branch']}`" if s.get("branch") else "")
            )
        lines += ["", "Die vollstaendigen Gespraechsverlaeufe liegen nur dort vor, wo ein Transkript "
                  "erhalten ist; siehe `ARCHIVE.json`.", ""]
    else:
        lines += ["Diesem Projekt liess sich keine Claude-Session zuordnen. Das heisst nicht, dass "
                  "keine daran gearbeitet hat — nur, dass kein Branchname eine Session-ID traegt.", ""]

    lines += ["## Beilagen", "",
              "- `ARCHIVE.json` — Katalogeintrag und Session-Metadaten dieses Projekts", ""]
    return "\n".join(lines)


def org_profile(catalog, by_brand):
    c = catalog.get("counts", {})
    lines = [
        f"# {catalog.get('org') or 'Archiv'}",
        "",
        "Geordnetes Archiv der Projekte, die in und um DkZ™ entstanden sind. Jedes Repo ist ein "
        "vollstaendiger Spiegel seines Originals; die Originale bleiben bestehen.",
        "",
        f"**{c.get('repos', 0)} Projekte · {c.get('commits', 0)} erfasste Commits · "
        f"{c.get('sessions', 0)} Claude-Sessions**",
        "",
    ]
    for brand, entries in by_brand.items():
        lines += [f"## {brand}", "", "| Projekt | Branches | Commits | Letzte Aenderung |",
                  "|---|---:|---:|---|"]
        for e in sorted(entries, key=lambda x: x["repo"]):
            lines.append(f"| `{e['repo'].split('/')[-1]}` | {e['branches']} | {e['commits']} "
                         f"| {fmt_date(e.get('lastCommit'))} |")
        lines.append("")
    lines += [
        "## Woher die Zahlen kommen",
        "",
        "Aus `catalog.json`, erzeugt aus den Git-Historien selbst und der Session-Liste des Kontos. "
        "Commit-Zahlen sind die erfassten, nicht zwingend alle: der Scanner liest je Repo bis zu "
        "200 Commits.",
        "",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog", default="archive/catalog.json")
    ap.add_argument("--sessions", default="archive/sessions.json")
    ap.add_argument("--out-dir", default="archive/presentation")
    args = ap.parse_args()

    catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
    sessions = json.loads(Path(args.sessions).read_text(encoding="utf-8"))["sessions"]
    by_short = {s.get("short"): s for s in sessions}

    out = Path(args.out_dir)
    by_brand = defaultdict(list)
    for entry in catalog["repos"]:
        linked = [by_short[s] for s in entry.get("sessions", []) if s in by_short]
        folder = out / entry["repo"].replace("/", "~")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "README.md").write_text(repo_readme(entry, linked) + "\n", encoding="utf-8")
        (folder / "ARCHIVE.json").write_text(
            json.dumps({"catalog": entry, "sessions": linked,
                        "builtAt": datetime.now().astimezone().isoformat()},
                       indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        by_brand[brand_of(entry["repo"])].append(entry)

    profile = out / ".github~profile"
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "README.md").write_text(org_profile(catalog, by_brand) + "\n", encoding="utf-8")

    print(f"{len(catalog['repos'])} Projektseiten + Organisationsprofil -> {out}")
    for brand, entries in by_brand.items():
        print(f"  {brand}: {len(entries)}")


if __name__ == "__main__":
    main()
