"""Titres français via Wikidata (issue #8, option B), pour les jeux découverts.

Chaîne, sans SPARQL (`query.wikidata.org` : `Disallow: /sparql`) ni API (`/w/` interdit) :
1. lien Wikipédia de la fiche IGDB (`websites`, type 3 « Wikipedia ») ;
2. page Wikipédia lue par le Fetcher (robots.txt vérifié), QID lu dans `wgWikibaseItemId` ;
3. `https://www.wikidata.org/wiki/Special:EntityData/<QID>.json` (autorisé par robots.txt),
   libellé `fr`, retenu seulement si l'item porte P5794 (« Internet Game Database game ID »)
   égal au slug IGDB du jeu : une page Wikipédia de franchise ou de série est ainsi écartée.

Cache data/titles.wikidata.json par igdb_id (QID, libellé ou null, date), revérifié tous les
REFRESH_DAYS jours. Wikipédia ou Wikidata injoignable ou bloqué : le build continue avec le
cache. Données Wikidata sous CC0 (crédit dans le README et docs/sources.md).
Coût : 2 requêtes par jeu à vérifier, 1 requête par seconde et par hôte (Fetcher).
"""

import json
import logging
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from horspc.candidates import _slug as normalize_slug
from horspc.igdb import IgdbClient
from horspc.prices.fetch import Disallowed, Fetcher, SourceBlocked

log = logging.getLogger(__name__)

REFRESH_DAYS = 30
WIKIPEDIA_TYPE = 3  # website_types IGDB : Wikipedia
IGDB_PROPERTY = "P5794"
PAGE_LIMIT = 500
QID = re.compile(r'"wgWikibaseItemId"\s*:\s*"(Q\d+)"')
ENTITY_URL = "https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"


def wikipedia_links(igdb: IgdbClient, ids: list[int]) -> dict[int, str]:
    """Lien Wikipédia (anglais de préférence) par igdb_id, d'après `websites`."""
    links: dict[int, str] = {}
    for start in range(0, len(ids), PAGE_LIMIT):
        chunk = ",".join(map(str, ids[start : start + PAGE_LIMIT]))
        rows = igdb.query(
            "websites",
            f"fields game,url,type; where game = ({chunk}) & type = {WIKIPEDIA_TYPE};"
            f" limit {PAGE_LIMIT};",
        )
        for row in sorted(rows, key=lambda r: r.get("id", 0)):
            url = str(row.get("url") or "")
            host = urlsplit(url).hostname or ""
            if not host.endswith("wikipedia.org"):
                continue
            # Une page en anglais (couverture la plus large) passe devant les autres langues.
            if row["game"] not in links or host == "en.wikipedia.org":
                links[row["game"]] = url.replace("http://", "https://", 1)
    return links


def qid_from_page(page: str) -> str | None:
    found = QID.search(page)
    return found.group(1) if found else None


def label_from_entity(data: dict[str, Any], qid: str, igdb_slug: str) -> str | None:
    """Libellé français de l'item, s'il porte P5794 = slug IGDB du jeu (normalisés pareil :
    `candidates._slug` retire les suffixes de doublon « --1 »)."""
    entity = (data.get("entities") or {}).get(qid) or {}
    slugs = {
        normalize_slug(str(((claim.get("mainsnak") or {}).get("datavalue") or {}).get("value", "")))
        for claim in (entity.get("claims") or {}).get(IGDB_PROPERTY, [])
    }
    if igdb_slug not in slugs:
        return None
    label = ((entity.get("labels") or {}).get("fr") or {}).get("value")
    return label.strip() if isinstance(label, str) and label.strip() else None


class WikidataTitles:
    def __init__(self, fetcher: Fetcher, path: Path | None, today: date) -> None:
        self.fetcher = fetcher
        self.path = path
        self.today = today
        self.cache: dict[str, dict[str, Any]] = {}
        if path is not None and path.exists():
            self.cache = json.loads(path.read_text(encoding="utf-8"))

    def labels(self, igdb: IgdbClient, games: dict[int, str]) -> dict[int, str]:
        """Titre français par igdb_id ; `games` : igdb_id → slug IGDB."""
        due = [i for i in games if self._due(i)]
        links: dict[int, str] = {}
        if due:
            try:
                links = wikipedia_links(igdb, due)
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                log.warning("Titres Wikidata : liens IGDB indisponibles (%s), cache seul", exc)
                due = []
        for igdb_id in due:
            entry = self._lookup(links.get(igdb_id), games[igdb_id])
            if entry is not None:
                self.cache[str(igdb_id)] = entry
        found = {
            i: str(self.cache[str(i)]["fr"])
            for i in games
            if str(i) in self.cache and self.cache[str(i)].get("fr")
        }
        if due:
            log.info(
                "Titres Wikidata : %d vérifiés, %d titres français connus", len(due), len(found)
            )
        return found

    def write(self, keep: set[int]) -> None:
        if self.path is None:
            return
        kept = {k: v for k, v in self.cache.items() if int(k) in keep}
        text = json.dumps(kept, ensure_ascii=False, indent=2, sort_keys=True)
        self.path.write_text(text + "\n", encoding="utf-8")

    def _due(self, igdb_id: int) -> bool:
        entry = self.cache.get(str(igdb_id))
        if entry is None:
            return True
        checked = date.fromisoformat(entry["checked"])
        return checked <= self.today - timedelta(days=REFRESH_DAYS)

    def _lookup(self, wiki_url: str | None, igdb_slug: str) -> dict[str, Any] | None:
        """Entrée de cache, ou None si une source n'a pas répondu (ancienne entrée gardée)."""
        empty = {"qid": None, "fr": None, "checked": self.today.isoformat()}
        if wiki_url is None:
            return empty
        try:
            page = self.fetcher.get("wikipedia", _quoted(wiki_url)).text
            qid = qid_from_page(page)
            if qid is None:
                return empty
            response = self.fetcher.get("wikidata", ENTITY_URL.format(qid=qid))
            label = label_from_entity(response.json(), qid, igdb_slug)
        except (SourceBlocked, Disallowed, httpx.HTTPError, ValueError) as exc:
            log.info("Titres Wikidata : %s non lu (%s)", wiki_url, exc)
            return None
        return {"qid": qid, "fr": label, "checked": self.today.isoformat()}


def _quoted(url: str) -> str:
    """Chemin d'article encodé (titres avec accents ou espaces), le reste inchangé."""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{quote(parts.path, safe='/:%')}"
