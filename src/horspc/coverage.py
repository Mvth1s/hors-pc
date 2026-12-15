"""Couverture du relevé des prix, marchand par marchand, d'un run à l'autre.

Le bilan d'un run (`scraper.Report`) dit ce qui s'est passé pendant ce run ; il ne dit pas si
la couverture baisse. Exemple réel : Pixmania est passé de 115 prix relevés (16/11/2026) à 20
(07/12/2026) sans qu'aucune source soit bloquée, donc sans alerte.

Chaque build avec relevé ajoute une ligne à data/coverage.jsonl (une ligne par run, commitée avec
les données). `compare` confronte le dernier run au précédent et produit des alertes :
- baisse d'au moins DROP_RATIO des prix relevés d'un marchand qui en avait au moins MIN_BASE ;
- marchand suivi (fiches connues) mais aucun prix relevé ;
- source bloquée pendant le run.
L'alerte ne modifie rien : elle ouvre ou commente une issue « couverture-prix » et prévient
sur Discord (update.yml).
"""

import json
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from horspc.prices.trust import PLATFORMS

DROP_RATIO = 0.30
MIN_BASE = 10
# Motifs les plus fréquents gardés par marchand (le détail complet reste dans le bilan du run).
TOP_MOTIFS = 5


def snapshot(
    report_events: list[dict[str, str]],
    blocked: dict[str, str],
    discovered: dict[str, Any],
    today: date,
) -> dict[str, Any]:
    """Ligne de coverage.jsonl pour ce run.

    `report_events` : événements du bilan (`Report.events`) ; `discovered` : cache de découverte
    après le run, pour compter les éditions suivies (fiche connue) et en rupture par marchand.
    """
    merchants: dict[str, dict[str, Any]] = {}

    def slot(source: str) -> dict[str, Any]:
        return merchants.setdefault(
            source,
            {
                "tracked": 0,
                "ok": 0,
                "out_of_stock": 0,
                "rejected": 0,
                "gone": 0,
                "error": 0,
                "broken": 0,
                "blocked": None,
                "motifs": {},
            },
        )

    for editions in discovered.get("games", {}).values():
        for entry in editions.values():
            for source in entry.get("sources", {}):
                slot(source)["tracked"] += 1
            for source, day in (entry.get("out_of_stock") or {}).items():
                if day == today.isoformat():
                    slot(source)["out_of_stock"] += 1
    motifs: dict[str, Counter[str]] = {}
    for event in report_events:
        kind = event["kind"]
        source = event["source"]
        if kind in ("ok", "rejected", "gone", "error", "broken"):
            slot(source)[kind] += 1
        if kind in ("rejected", "error"):
            motifs.setdefault(source, Counter())[event.get("motif") or event["detail"]] += 1
    for source, reason in blocked.items():
        if source in PLATFORMS:  # Wikipédia et Wikidata (titres) ne sont pas des marchands
            slot(source)["blocked"] = reason
    for source, counter in motifs.items():
        slot(source)["motifs"] = dict(counter.most_common(TOP_MOTIFS))
    return {"date": today.isoformat(), "merchants": dict(sorted(merchants.items()))}


def load(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def append(path: Path, line: dict[str, Any]) -> None:
    """Ajoute la ligne du run ; un second run le même jour remplace le premier."""
    lines = [entry for entry in load(path) if entry["date"] != line["date"]]
    lines.append(line)
    lines.sort(key=lambda entry: entry["date"])
    text = "".join(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n" for e in lines)
    path.write_text(text, encoding="utf-8")


@dataclass(frozen=True)
class Alert:
    merchant: str
    message: str


def compare(previous: dict[str, Any] | None, current: dict[str, Any]) -> list[Alert]:
    alerts = []
    before = (previous or {}).get("merchants", {})
    since = _fr(previous["date"]) if previous else ""
    for source, now in current["merchants"].items():
        name = _name(source)
        if now["blocked"]:
            alerts.append(
                Alert(source, f"{name} : source bloquée pendant le run ({now['blocked']})")
            )
            continue
        old = before.get(source)
        if old and old["ok"] >= MIN_BASE and now["ok"] <= old["ok"] * (1 - DROP_RATIO):
            drop = round(100 * (1 - now["ok"] / old["ok"]))
            alerts.append(
                Alert(
                    source,
                    f"{name} : {now['ok']} prix relevés contre {old['ok']} au run du "
                    f"{since} (-{drop} %)",
                )
            )
        elif now["tracked"] and not now["ok"] and _scraped(now):
            alerts.append(
                Alert(source, f"{name} : {now['tracked']} fiches suivies, aucun prix relevé")
            )
    return alerts


def _scraped(merchant: dict[str, Any]) -> bool:
    """Le marchand a été relevé pendant ce run. Une source désactivée (Boulanger depuis
    octobre 2026) garde ses fiches dans le cache de découverte sans aucun événement : ce n'est
    pas une baisse de couverture."""
    kinds = ("ok", "rejected", "error", "broken", "gone", "out_of_stock")
    return any(merchant[k] for k in kinds)


def markdown(current: dict[str, Any], previous: dict[str, Any] | None, alerts: list[Alert]) -> str:
    """Tableau pour $GITHUB_STEP_SUMMARY et corps d'issue."""
    before = (previous or {}).get("merchants", {})
    lines = [
        f"## Couverture du relevé des prix ({_fr(current['date'])})",
        "",
        "| Marchand | Fiches suivies | Prix relevés | Run précédent | Ruptures | Écartées "
        "| Erreurs | Bloquée |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for source, now in current["merchants"].items():
        old = before.get(source)
        lines.append(
            f"| {_name(source)} | {now['tracked']} | {now['ok']} | "
            f"{'' if old is None else old['ok']} | {now['out_of_stock']} | {now['rejected']} | "
            f"{now['error'] + now['broken'] + now['gone']} | {now['blocked'] or 'non'} |"
        )
    if alerts:
        lines += ["", "### Alertes", "", *(f"- {a.message}" for a in alerts)]
    for source, now in current["merchants"].items():
        if now["motifs"]:
            lines += ["", f"### Motifs principaux : {_name(source)}", ""]
            lines += [f"- {motif} : {n}" for motif, n in now["motifs"].items()]
    return "\n".join(lines) + "\n"


def discord(alerts: list[Alert], run_url: str) -> str:
    return (
        "📉 HorsPC : couverture des prix en baisse. "
        + " ; ".join(a.message for a in alerts)
        + f". {run_url}"
    )[:1900]


def _name(source: str) -> str:
    merchant = PLATFORMS.get(source)
    return merchant.name if merchant is not None else source


def _fr(day: str) -> str:
    return date.fromisoformat(day).strftime("%d/%m/%Y")
