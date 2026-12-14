import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import respx

from horspc.http import HttpClient
from horspc.prices.fetch import SERVER_ERRORS, Fetcher
from horspc.robots import RobotsCache
from horspc.titles_fr import ENTITY_URL, WikidataTitles, label_from_entity, qid_from_page

TODAY = date(2026, 12, 14)
WIKI = "https://en.wikipedia.org/wiki/Pok%C3%A9mon_Sword_and_Shield"
ROBOTS_WD = "User-agent: *\nDisallow: /w/\nAllow: /wiki/Special:EntityData/*.\n"


def entity(qid: str, slug: str, label: str | None) -> dict[str, Any]:
    labels = {} if label is None else {"fr": {"language": "fr", "value": label}}
    claims = {"P5794": [{"mainsnak": {"datavalue": {"value": slug, "type": "string"}}}]}
    return {"entities": {qid: {"labels": labels, "claims": claims}}}


class FakeIgdb:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows
        self.calls = 0

    def query(self, endpoint: str, body: str) -> list[dict[str, Any]]:
        assert endpoint == "websites" and "type = 3" in body
        self.calls += 1
        return self.rows


@pytest.fixture
def fetcher():
    http = HttpClient(sleep=lambda _: None, clock=lambda: 0.0, retry_statuses=SERVER_ERRORS)
    yield Fetcher(http, RobotsCache(http))
    http.close()


def mock_sites(label: str | None = "Pokémon Bouclier", slug: str = "pokemon-shield") -> None:
    respx.get("https://en.wikipedia.org/robots.txt").respond(200, text="User-agent: *\n")
    respx.get("https://www.wikidata.org/robots.txt").respond(200, text=ROBOTS_WD)
    respx.get(WIKI).respond(200, text='<script>RLCONF={"wgWikibaseItemId":"Q61360823"}</script>')
    respx.get(ENTITY_URL.format(qid="Q61360823")).respond(
        200, json=entity("Q61360823", slug, label)
    )


def igdb() -> FakeIgdb:
    return FakeIgdb(
        [
            {"id": 1, "game": 101, "url": "https://fr.wikipedia.org/wiki/Pok%C3%A9mon", "type": 3},
            {"id": 2, "game": 101, "url": WIKI, "type": 3},
        ]
    )


def test_qid_et_libelle() -> None:
    assert qid_from_page('{"wgWikibaseItemId":"Q42"}') == "Q42"
    assert qid_from_page("<html></html>") is None
    data = entity("Q1", "pokemon-shield", "Pokémon Bouclier")
    assert label_from_entity(data, "Q1", "pokemon-shield") == "Pokémon Bouclier"


def test_item_d_un_autre_jeu_ecarte() -> None:
    """Page de série ou de franchise : P5794 ne correspond pas au jeu, pas de titre."""
    assert label_from_entity(entity("Q1", "pokemon-sword", "Pokémon Épée"), "Q1", "x") is None


def test_suffixe_de_doublon_igdb_normalise() -> None:
    data = entity("Q1", "tetris--1", "Tetris")
    assert label_from_entity(data, "Q1", "tetris") == "Tetris"


@respx.mock
def test_titre_trouve_puis_cache(fetcher: Fetcher, tmp_path: Path) -> None:
    mock_sites()
    path = tmp_path / "titles.wikidata.json"
    titles = WikidataTitles(fetcher, path, TODAY)
    fake = igdb()
    assert titles.labels(fake, {101: "pokemon-shield"}) == {101: "Pokémon Bouclier"}
    titles.write({101})
    cached = json.loads(path.read_text())
    assert cached["101"] == {"qid": "Q61360823", "fr": "Pokémon Bouclier", "checked": "2026-12-14"}
    # Run suivant, dans les 30 jours : aucune requête, le cache répond.
    again = WikidataTitles(fetcher, path, date(2027, 1, 2))
    assert again.labels(fake, {101: "pokemon-shield"}) == {101: "Pokémon Bouclier"}
    assert fake.calls == 1


@respx.mock
def test_source_injoignable_garde_le_cache(fetcher: Fetcher, tmp_path: Path) -> None:
    path = tmp_path / "t.json"
    old = {"101": {"qid": "Q1", "fr": "Ancien titre", "checked": "2026-10-01"}}
    path.write_text(json.dumps(old))
    respx.get("https://en.wikipedia.org/robots.txt").respond(200, text="User-agent: *\n")
    respx.get(WIKI).respond(429)
    titles = WikidataTitles(fetcher, path, TODAY)
    assert titles.labels(igdb(), {101: "pokemon-shield"}) == {101: "Ancien titre"}


@respx.mock
def test_sans_lien_wikipedia_rien(fetcher: Fetcher, tmp_path: Path) -> None:
    titles = WikidataTitles(fetcher, tmp_path / "t.json", TODAY)
    assert titles.labels(FakeIgdb([]), {101: "pokemon-shield"}) == {}
    assert titles.cache["101"]["fr"] is None


@respx.mock
def test_api_wikidata_interdite_jamais_demandee(fetcher: Fetcher, tmp_path: Path) -> None:
    """Special:EntityData seul est autorisé par robots.txt : on n'appelle ni /w/ ni SPARQL."""
    mock_sites()
    WikidataTitles(fetcher, tmp_path / "t.json", TODAY).labels(igdb(), {101: "pokemon-shield"})
    urls = [str(call.request.url) for call in respx.calls]
    assert not [u for u in urls if "/w/" in u or "sparql" in u]
