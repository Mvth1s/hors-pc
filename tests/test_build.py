import json
import shutil
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import respx
import yaml
from pydantic import ValidationError

from horspc import build, discovery
from horspc.__main__ import main
from horspc.http import HttpClient
from horspc.igdb import API_URL, TOKEN_URL, IgdbClient, IgdbGame
from horspc.models import (
    Catalog,
    DataFile,
    DiscoveredGame,
    DiscoveredGames,
    GameEntry,
    ScrapedObservation,
)
from horspc.prices import Offer
from horspc.prices.fetch import Fetcher
from horspc.prices.scraper import write_history
from horspc.robots import RobotsCache
from tests.conftest import FIXTURES, NOW, load_fixture

GAMES: list[dict[str, Any]] = [
    {
        "slug": "astro-bot",
        "title": "Astro Bot",
        "editions": [{"platform": "ps5"}],
        "igdb_id": 255340,
        "launch_price": 69.99,
        "launch_price_source": "https://example.org/astro-bot",
    },
    {"slug": "saros", "title": "Saros", "editions": [{"platform": "ps5"}], "launch_price": None},
]

OBSERVATION: dict[str, Any] = {
    "slug": "astro-bot",
    "price": 53.30,
    "shipping": None,
    "format": "physical",
    "condition": "new",
    "merchant": "amazon",
    "sold_by_merchant": True,
    "url": "https://www.amazon.fr/dp/B0D1",
    "observed_at": date(2026, 7, 18),
}


def catalog(games: list[dict[str, Any]] = GAMES, observations: list[dict[str, Any]] | None = None):
    return Catalog.model_validate(
        {"games": games, "observations": [OBSERVATION] if observations is None else observations},
        context={"today": NOW.date()},
    )


def previous() -> dict:
    data = build.load_previous(FIXTURES / "data_previous.json")
    assert data is not None
    return {g.slug: g for g in data.games}


def make(cat: Catalog, igdb: dict[str, IgdbGame | None] | None, prev: dict | None = None):
    return build.build_data(cat, build.price_provider(cat), igdb, prev or {}, NOW)


ASTRO = IgdbGame(255340, "https://www.igdb.com/games/astro-bot", date(2024, 9, 6), "none")


# --- Assemblage ---------------------------------------------------------------


def test_schema_complet_et_offre() -> None:
    data = make(catalog(), {"astro-bot": ASTRO, "saros": None})
    dumped = data.model_dump(mode="json")
    assert dumped["schema_version"] == 8
    assert dumped["generated_at"] == "2026-10-26T06:17:42Z"
    assert dumped["currency"] == "EUR"
    astro = dumped["games"][0]
    assert astro["igdb_fetched_at"] == "2026-10-26T06:17:42Z"
    assert astro["release_date"] == "2024-09-06"
    assert astro["release_date_source"] == "igdb"
    assert astro["launch_price_cents"] == 6999
    assert astro["cover_url"] is None
    assert astro["cover_image_id"] is None
    offer = {
        "platform": "ps5",
        "price_cents": 5330,
        "shipping_cents": None,
        "discount_pct": 24,
        "format": "physical",
        "condition": "new",
        "merchant": "Amazon",
        "seller": None,
        "url": "https://www.amazon.fr/dp/B0D1",
        "observed_at": "2026-07-18",
        "source": "manual",
        "stale": True,
    }
    assert astro["platforms"] == ["ps5"]
    assert astro["editions"] == [
        {
            "platform": "ps5",
            "offer": offer,
            "sold_digital": False,
            "listed_physical": False,
            "out_of_stock": None,
        }
    ]
    assert astro["best_offer"] == offer
    saros = dumped["games"][1]
    assert saros["best_offer"] is None and saros["editions"][0]["offer"] is None
    assert saros["igdb_id"] is None
    assert saros["release_date"] is None
    assert saros["release_date_source"] is None


@pytest.mark.parametrize(
    ("price", "launch", "expected"),
    [(5330, 6999, 24), (6999, 6999, 0), (7500, 6999, -7), (5000, None, None), (3500, 7000, 50)],
)
def test_discount_pct(price: int, launch: int | None, expected: int | None) -> None:
    assert build.discount_pct(price, launch) == expected


def test_igdb_injoignable_reprend_les_valeurs_precedentes() -> None:
    data = make(catalog(), None, previous())
    astro, saros = data.games
    assert astro.igdb_id == 255340
    assert astro.release_date == date(2024, 9, 6)
    assert astro.pc_status == "announced"
    assert astro.igdb_fetched_at.isoformat() == "2026-10-19T06:17:38+00:00"
    # Les valeurs manuelles précédentes ne sont pas reprises sans override.
    assert saros.pc_status == "none"
    assert saros.pc_status_source == "igdb"
    assert astro.release_date_source == "igdb"


def test_pc_override_prioritaire_sur_igdb() -> None:
    games = [
        GAMES[0]
        | {
            "pc_override": {
                "status": "announced",
                "source_url": "https://example.org/annonce",
                "checked_at": "2026-10-20",
            }
        }
    ]
    data = make(catalog(games), {"astro-bot": ASTRO})
    assert data.games[0].pc_status == "announced"
    assert data.games[0].pc_status_source == "manual"


def test_sortie_invalide_refusee() -> None:
    class BrokenProvider:
        name = "manual"

        def get_offer(self, game, platform, today) -> Offer:
            return Offer(
                platform,
                0,
                None,
                "physical",
                "new",
                "Amazon",
                "https://x.fr",
                today,
                "manual",
                False,
            )

    with pytest.raises(ValidationError):
        build.build_data(catalog(), BrokenProvider(), None, {}, NOW)


# --- Validation des entrées -----------------------------------------------------


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"merchant": "rakuten"}, "marketplace de vendeurs tiers"),
        ({"merchant": "ebay"}, "marketplace de vendeurs tiers"),
        ({"merchant": "instant-gaming"}, "revendeur de clés"),
        ({"url": "https://www.eneba.com/fr/x"}, "revendeur de clés"),
        ({"url": "https://www.fnac.com/a1"}, "ne correspond pas au marchand"),
        ({"sold_by_merchant": False}, "vendeur tiers"),
        ({"sold_by_merchant": "oui"}, "sold_by_merchant"),
        ({"format": "digital"}, "format digital"),
        ({"merchant": "inconnu"}, "marchand inconnu"),
        ({"observed_at": date(2026, 10, 27)}, "futur"),
        ({"slug": "zelda"}, "slugs inconnus"),
    ],
)
def test_observation_refusee(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        catalog(observations=[OBSERVATION | change])


def test_sold_by_merchant_obligatoire() -> None:
    obs = {k: v for k, v in OBSERVATION.items() if k != "sold_by_merchant"}
    with pytest.raises(ValidationError, match="sold_by_merchant"):
        catalog(observations=[obs])


@pytest.mark.parametrize(
    ("aliases", "message"),
    [
        ([""], "vide"),
        (["  "], "vide"),
        ([" Pikmin 4 Deluxe"], "espaces"),
        (["Pikmin 4 Deluxe", "pikmin 4 deluxe"], "en double"),
        ("Pikmin 4 Deluxe", "list"),
    ],
)
def test_alias_d_edition_refuse(aliases: Any, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        GameEntry(
            slug="pikmin-4",
            title="Pikmin 4",
            editions=[{"platform": "switch2", "aliases": aliases}],
        )


def test_alias_d_edition_facultatif() -> None:
    game = GameEntry(
        slug="pikmin-4",
        title="Pikmin 4",
        editions=[{"platform": "switch"}, {"platform": "switch2", "aliases": ["Pikmin 4 Bis"]}],
    )
    assert [e.aliases for e in game.editions] == [[], ["Pikmin 4 Bis"]]


def test_observation_en_double_refusee() -> None:
    with pytest.raises(ValidationError, match="en double"):
        catalog(observations=[OBSERVATION, OBSERVATION])


@pytest.mark.parametrize(
    ("games", "message"),
    [
        ([GAMES[0], GAMES[0]], "slugs en double"),
        ([GAMES[0] | {"launch_price_source": None}], "vont ensemble"),
        ([GAMES[1] | {"editions": []}], "editions"),
        ([GAMES[1] | {"editions": [{"platform": "ps5"}, {"platform": "ps5"}]}], "en double"),
        ([GAMES[1] | {"editions": [{"platform": "pc"}]}], "platform"),
        ([GAMES[1] | {"slug": "Saros"}], "slug"),
    ],
)
def test_jeu_refuse(games: list[dict[str, Any]], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        catalog(games, observations=[])


# --- Build complet et CLI ------------------------------------------------------


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    (tmp_path / "games.yaml").write_text(yaml.safe_dump(GAMES), encoding="utf-8")
    (tmp_path / "prices.yaml").write_text(
        yaml.safe_dump([OBSERVATION | {"observed_at": "2026-10-20"}]), encoding="utf-8"
    )
    shutil.copy(FIXTURES / "data_previous.json", tmp_path / "data.json")
    return tmp_path


def run(workdir: Path, igdb: IgdbClient | None) -> DataFile:
    return build.run(
        now=NOW,
        igdb=igdb,
        games_path=workdir / "games.yaml",
        prices_path=workdir / "prices.yaml",
        output_path=workdir / "data.json",
        scraped_path=workdir / "prices.scraped.jsonl",
        discovered_path=workdir / "discovered.json",
    )


def test_run_avec_igdb_mocke(workdir: Path, http: HttpClient) -> None:
    with respx.mock:
        respx.post(TOKEN_URL).respond(json=load_fixture("igdb_token.json"))
        respx.post(f"{API_URL}/platforms").respond(json=load_fixture("igdb_platforms.json"))
        respx.post(f"{API_URL}/release_date_regions").respond(
            json=load_fixture("igdb_release_regions.json")
        )
        respx.post(f"{API_URL}/release_date_statuses").respond(
            json=load_fixture("igdb_release_statuses.json")
        )
        respx.post(f"{API_URL}/games").respond(json=load_fixture("igdb_games.json"))
        run(workdir, IgdbClient("id", "secret", http))
    written = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    DataFile.model_validate(written)
    astro = written["games"][0]
    assert astro["pc_status"] == "none"
    assert astro["igdb_fetched_at"] == "2026-10-26T06:17:42Z"
    assert astro["best_offer"]["stale"] is False


def test_run_igdb_hors_service_garde_l_ancien_fetched_at(workdir: Path, http: HttpClient) -> None:
    with respx.mock:
        respx.post(TOKEN_URL).respond(503)
        run(workdir, IgdbClient("id", "secret", http))
    written = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    assert written["generated_at"] == "2026-10-26T06:17:42Z"
    assert written["games"][0]["igdb_fetched_at"] == "2026-10-19T06:17:38Z"


def test_cli_validation_refusee_code_non_nul(workdir: Path, capsys) -> None:
    (workdir / "prices.yaml").write_text(
        yaml.safe_dump([OBSERVATION | {"merchant": "rakuten"}]), encoding="utf-8"
    )
    before = (workdir / "data.json").read_bytes()
    code = main(
        [
            "build",
            "--offline",
            "--games",
            str(workdir / "games.yaml"),
            "--prices",
            str(workdir / "prices.yaml"),
            "--output",
            str(workdir / "data.json"),
            "--discovered",
            str(workdir / "games.discovered.yaml"),
        ]
    )
    assert code == 1
    assert "rakuten" in capsys.readouterr().err
    assert (workdir / "data.json").read_bytes() == before


def test_cli_identifiants_manquants(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("horspc.__main__.load_dotenv", lambda path: None)
    monkeypatch.delenv("IGDB_CLIENT_ID", raising=False)
    monkeypatch.delenv("IGDB_CLIENT_SECRET", raising=False)
    assert main(["build"]) == 2


def test_offline_reprend_generated_at_precedent(workdir: Path) -> None:
    data = run(workdir, None)
    assert data.model_dump(mode="json")["generated_at"] == "2026-10-19T06:17:40Z"
    # offer.stale reste calculé avec l'heure courante (relevé du 20/10, 6 jours avant NOW).
    assert data.games[0].best_offer is not None
    assert data.games[0].best_offer.stale is False


def test_offline_relevé_ancien_devient_stale_malgre_generated_at(workdir: Path) -> None:
    (workdir / "prices.yaml").write_text(
        yaml.safe_dump([OBSERVATION | {"observed_at": "2026-09-20"}]), encoding="utf-8"
    )
    data = run(workdir, None)
    # 2026-09-20 est récent par rapport au generated_at repris (19/10), mais pas à NOW (26/10).
    assert data.games[0].best_offer is not None
    assert data.games[0].best_offer.stale is True


def test_offline_sans_data_json_precedent_utilise_l_heure_courante(workdir: Path) -> None:
    (workdir / "data.json").unlink()
    data = run(workdir, None)
    assert data.model_dump(mode="json")["generated_at"] == "2026-10-26T06:17:42Z"


def test_release_date_override_prioritaire() -> None:
    games = [
        GAMES[0]
        | {
            "release_date_override": {
                "date": "2024-09-05",
                "source_url": "https://example.org/sortie",
            }
        }
    ]
    data = make(catalog(games), {"astro-bot": ASTRO})
    assert data.games[0].release_date == date(2024, 9, 5)
    assert data.games[0].release_date_source == "manual"


def test_release_date_override_peut_etre_future() -> None:
    override = {"date": "2027-03-01", "source_url": "https://example.org/sortie"}
    games = [GAMES[1] | {"release_date_override": override}]
    data = make(catalog(games, observations=[]), {"saros": None})
    assert data.games[0].release_date == date(2027, 3, 1)


def test_release_date_source_coherente() -> None:
    data = make(catalog(), {"astro-bot": ASTRO, "saros": None})
    raw = data.model_dump(mode="json")
    raw["games"][0]["release_date_source"] = None
    with pytest.raises(ValidationError, match="release_date_source"):
        DataFile.model_validate(raw)


def test_release_date_manuelle_precedente_non_reprise() -> None:
    prev = previous()
    prev["saros"] = prev["saros"].model_copy(update={"release_date_source": "manual"})
    data = make(catalog(), None, prev)
    saros = data.games[1]
    assert (saros.release_date, saros.release_date_source) == (None, None)


@pytest.mark.parametrize("version", [5, None, 9])
def test_data_json_precedent_hors_schema_courant_refuse(workdir: Path, version: int | None) -> None:
    raw = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    if version is None:
        del raw["schema_version"]
    else:
        raw["schema_version"] = version
    (workdir / "data.json").write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(build.PreviousDataError, match=f"schema_version {version!r}, 8 attendu"):
        run(workdir, None)


def test_cli_data_json_ancien_schema_code_non_nul(workdir: Path, capsys) -> None:
    raw = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    raw["schema_version"] = 2
    (workdir / "data.json").write_text(json.dumps(raw), encoding="utf-8")
    before = (workdir / "data.json").read_bytes()
    code = main(
        [
            "build",
            "--offline",
            "--games",
            str(workdir / "games.yaml"),
            "--prices",
            str(workdir / "prices.yaml"),
            "--output",
            str(workdir / "data.json"),
            "--discovered",
            str(workdir / "games.discovered.yaml"),
        ]
    )
    assert code == 1
    assert "schema_version 2, 8 attendu" in capsys.readouterr().err
    assert (workdir / "data.json").read_bytes() == before


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{pas du json", "n'est pas un JSON valide"),
        (
            '{"schema_version": 8, "generated_at": "hier", "currency": "EUR", "games": []}',
            "refusé par le modèle",
        ),
    ],
)
def test_data_json_precedent_mal_forme_refuse(workdir: Path, content: str, message: str) -> None:
    (workdir / "data.json").write_text(content, encoding="utf-8")
    with pytest.raises(build.PreviousDataError, match=message):
        run(workdir, None)
    assert (workdir / "data.json").read_text(encoding="utf-8") == content


@pytest.mark.parametrize("merchant", ["carrefour", "intermarche", "superu", "lidl"])
def test_enseignes_sans_prix_national_refusees(merchant: str) -> None:
    with pytest.raises(ValidationError, match="marchand inconnu"):
        catalog(observations=[OBSERVATION | {"merchant": merchant}])


def test_description_fr_prioritaire_sur_le_resume_igdb() -> None:
    from horspc.igdb import IgdbGame

    info = IgdbGame(
        255340, None, None, "none", summary="English summary", developers=("Team Asobi",)
    )
    games = [GAMES[0] | {"description_fr": "Résumé français."}]
    data = make(catalog(games, observations=[]), {"astro-bot": info})
    astro = data.games[0]
    assert (astro.summary, astro.summary_source) == ("Résumé français.", "manual")
    assert astro.developers == ["Team Asobi"]
    data = make(catalog(observations=[]), {"astro-bot": info, "saros": None})
    assert (data.games[0].summary, data.games[0].summary_source) == ("English summary", "igdb")


# --- Éditions --------------------------------------------------------------------------------

GTA = {
    "slug": "gta-vi",
    "title": "Grand Theft Auto VI",
    "editions": [{"platform": "ps5"}, {"platform": "xbox_series"}],
}


def manual(**kw: Any) -> dict[str, Any]:
    return OBSERVATION | {"slug": "gta-vi", "observed_at": date(2026, 10, 20)} | kw


def test_releve_manuel_multi_editions_exige_platform() -> None:
    with pytest.raises(ValidationError, match="plusieurs éditions"):
        catalog([GTA], [manual()])
    with pytest.raises(ValidationError, match="pas d'édition switch"):
        catalog([GTA], [manual(platform="switch")])
    assert catalog([GTA], [manual(platform="xbox_series")]).observations[0].platform == (
        "xbox_series"
    )


def test_offre_par_edition_et_meilleure_offre() -> None:
    cat = catalog(
        [GTA],
        [
            manual(platform="ps5", price=59.99),
            manual(
                platform="xbox_series", price=54.99, merchant="fnac", url="https://www.fnac.com/x"
            ),
        ],
    )
    data = make(cat, None)
    (game,) = data.games
    assert game.platforms == ["ps5", "xbox_series"]
    by_platform = {e.platform: e.offer.price_cents for e in game.editions}
    assert by_platform == {"ps5": 5999, "xbox_series": 5499}
    assert (game.best_offer.platform, game.best_offer.price_cents) == ("xbox_series", 5499)


def test_meilleure_offre_a_jour_puis_physique_avant_prix() -> None:
    base = {
        "shipping_cents": None,
        "observed_at": date(2026, 10, 20),
        "merchant": "E.Leclerc",
        "stale": False,
        "format": "physical",
    }
    old = base | {"platform": "ps5", "price_cents": 1000, "stale": True}
    box = base | {"platform": "xbox_series", "price_cents": 2000, "format": "code_box"}
    physical = base | {"platform": "switch", "price_cents": 3000}
    assert build.best_offer([old, box, physical]) is physical
    assert build.best_offer([old, box]) is box
    assert build.best_offer([]) is None


def test_offre_d_une_autre_edition_refusee() -> None:
    from horspc.models import EditionOut

    with pytest.raises(ValidationError, match="autre édition"):
        EditionOut.model_validate(
            {
                "platform": "ps5",
                "offer": {
                    "platform": "switch",
                    "price_cents": 100,
                    "shipping_cents": None,
                    "discount_pct": None,
                    "format": "physical",
                    "condition": "new",
                    "merchant": "E.Leclerc",
                    "seller": None,
                    "url": "https://www.e.leclerc/fp/x",
                    "observed_at": "2026-10-20",
                    "source": "scraped",
                    "stale": False,
                },
                "sold_digital": False,
                "listed_physical": False,
            }
        )


# --- Jeux découverts ---------------------------------------------------------------------


def discovered(slug: str, igdb_id: int, missed: int = 0) -> DiscoveredGame:
    return DiscoveredGame(
        slug=slug,
        title=slug.replace("-", " ").title(),
        title_source="nom_igdb",
        igdb_id=igdb_id,
        editions=[{"platform": "ps5"}],
        first_seen=date(2026, 10, 19),
        last_seen=date(2026, 10, 19),
        missed_runs=missed,
    )


def test_games_yaml_prioritaire_sur_les_jeux_decouverts(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    cat = build.merge_catalog(
        GAMES,
        [
            discovered("astro-bot-bis", 255340),  # même igdb_id qu'un jeu curé
            discovered("saros", 331215),  # même slug qu'un jeu curé
            discovered("ghost-of-yotei", 250634),
        ],
        [],
        NOW,
    )
    assert [g.slug for g in cat.games] == ["astro-bot", "saros", "ghost-of-yotei"]
    assert cat.discovered == frozenset({"ghost-of-yotei"})
    assert cat.games[2].launch_price is None and cat.games[2].pc_override is None
    assert "astro-bot-bis ignoré" in caplog.text


@pytest.mark.parametrize(
    ("games", "message"),
    [
        ([discovered("a", 1), discovered("a", 2)], "slugs en double"),
        ([discovered("a", 1), discovered("b", 1)], "igdb_id en double"),
    ],
)
def test_fichier_decouvert_valide(games: list[DiscoveredGame], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        DiscoveredGames(games=games)


def test_jeu_absent_quatre_runs_refuse_dans_le_fichier() -> None:
    with pytest.raises(ValidationError, match="less than 4"):
        discovered("a", 1, missed=4)


def scraped(slug: str, observed_at: date) -> ScrapedObservation:
    return ScrapedObservation(
        slug=slug,
        platform="ps5",
        merchant="leclerc",
        seller="E.Leclerc",
        price=49.99,
        shipping=None,
        format="physical",
        condition="new",
        url=f"https://www.e.leclerc/fp/{slug}-0711719588611",
        observed_at=observed_at,
    )


def test_prix_releve_avant_une_rupture_non_affiche(workdir: Path) -> None:
    line = scraped("astro-bot", date(2026, 10, 10)).model_dump_json()
    (workdir / "prices.scraped.jsonl").write_text(line + "\n", encoding="utf-8")

    def leclerc_shown(out_of_stock: dict[str, str]) -> bool:
        edition = {"eans": [], "sources": {}, "checked": {}, "out_of_stock": out_of_stock}
        discovered = {"schema": 2, "games": {"astro-bot": {"ps5": edition}}}
        (workdir / "discovered.json").write_text(json.dumps(discovered), encoding="utf-8")
        game = next(g for g in run(workdir, None).games if g.slug == "astro-bot")
        assert len(game.price_history) == 1  # la courbe garde le relevé
        return game.best_offer is not None and game.best_offer.merchant == "E.Leclerc"

    assert leclerc_shown({})
    assert leclerc_shown({"pixmania": "2026-10-15"})  # rupture chez un autre marchand
    assert not leclerc_shown({"leclerc": "2026-10-15"})


def test_jeu_decouvert_affiche_seulement_avec_une_offre_a_jour() -> None:
    cat = build.merge_catalog(
        GAMES,
        [discovered("frais", 1), discovered("ancien", 2), discovered("sans-offre", 3)],
        [],
        NOW,
    )
    history = [scraped("frais", date(2026, 10, 20)), scraped("ancien", date(2026, 8, 1))]
    shown = build._visible(cat, build.price_provider(cat, history), NOW.date())
    # Les jeux curés restent affichés sans offre (saros) ; un jeu découvert attend une offre
    # de moins de 30 jours.
    assert [g.slug for g in shown.games] == ["astro-bot", "saros", "frais"]


def test_build_complet_avec_decouverte(
    workdir: Path, http: HttpClient, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    (workdir / "sources.yaml").write_text("leclerc: {enabled: false}\n", encoding="utf-8")
    write_history(workdir / "prices.scraped.jsonl", [scraped("ghost-of-yotei", date(2026, 10, 25))])
    found = [discovered("ghost-of-yotei", 250634), discovered("en-attente", 152063)]
    calls = []

    def fake_refresh(igdb, bot, curated, previous, excluded, now, max_new, cache, wikidata):
        calls.append(([c.slug for c in curated], previous, excluded, max_new))
        result = discovery.Result([], Counter(), {}, set(), set(), Counter(), [], {}, [])
        result.suspects = {250634: ["Ghost of Yōtei Plus (igdb 9)"]}
        return discovery.Refresh(found, ["ghost-of-yotei"], {}, 0, True, result)

    monkeypatch.setattr(discovery, "refresh", fake_refresh)
    (workdir / "exclude.yaml").write_text(
        "- {igdb_id: 6, reason: test, date: 2026-10-20}\n", encoding="utf-8"
    )
    fetcher = Fetcher(http, RobotsCache(http))
    with respx.mock:
        respx.post(TOKEN_URL).respond(json=load_fixture("igdb_token.json"))
        for endpoint, fixture in [
            ("platforms", "igdb_platforms.json"),
            ("release_date_regions", "igdb_release_regions.json"),
            ("release_date_statuses", "igdb_release_statuses.json"),
            ("game_types", "igdb_game_types.json"),
        ]:
            respx.post(f"{API_URL}/{endpoint}").respond(json=load_fixture(fixture))
        respx.post(f"{API_URL}/games").respond(json=load_fixture("igdb_games.json"))
        build.run(
            now=NOW,
            igdb=IgdbClient("id", "secret", http),
            games_path=workdir / "games.yaml",
            prices_path=workdir / "prices.yaml",
            output_path=workdir / "data.json",
            scraped_path=workdir / "prices.scraped.jsonl",
            discovered_path=workdir / "discovered.json",
            sources_path=workdir / "sources.yaml",
            fetcher=fetcher,
            discovered_games_path=workdir / "games.discovered.yaml",
            exclude_path=workdir / "exclude.yaml",
            max_new=7,
        )
    assert calls == [(["astro-bot"], [], {6}, 7)]  # saros n'a pas d'igdb_id
    written = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    # en-attente : aucune offre relevée, absent de data.json mais gardé dans le fichier.
    assert [g["slug"] for g in written["games"]] == ["astro-bot", "saros", "ghost-of-yotei"]
    assert [g.slug for g in discovery.load_discovered_games(workdir / "games.discovered.yaml")] == [
        "en-attente",
        "ghost-of-yotei",
    ]
    # astro-bot (igdb 255340) : PC absent des plateformes, aucun avertissement. Ghost of Yōtei,
    # renvoyé par le faux IGDB pour toute requête, n'est pas un jeu curé : ignoré.
    assert "a le PC dans ses plateformes" not in caplog.text
    assert (
        "ghost-of-yotei a une variante sortie sur PC (Ghost of Yōtei Plus (igdb 9))" in caplog.text
    )


def test_data_json_v6_migre_en_v8(workdir: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    raw = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    raw["schema_version"] = 6
    for game in raw["games"]:
        del game["origin"]
        del game["launch_price_kind"]
        del game["summary_fr"]
        del game["price_history"]
    (workdir / "data.json").write_text(json.dumps(raw), encoding="utf-8")
    migrated = build.load_previous(workdir / "data.json")
    assert migrated is not None and migrated.schema_version == 8
    assert {g.origin for g in migrated.games} == {"curated"}
    assert "schema_version 6 : migré en 8" in caplog.text
    assert not [r for r in caplog.records if r.levelname == "WARNING"]  # aucune action requise
    data = run(workdir, None)
    assert data.schema_version == 8
    written = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    assert written["schema_version"] == 8 and written["games"][0]["origin"] == "curated"


def test_data_json_v7_migre_en_v8(workdir: Path) -> None:
    raw = json.loads((workdir / "data.json").read_text(encoding="utf-8"))
    raw["schema_version"] = 7
    for game in raw["games"]:
        del game["launch_price_kind"]
        del game["summary_fr"]
        del game["price_history"]
    (workdir / "data.json").write_text(json.dumps(raw), encoding="utf-8")
    migrated = build.load_previous(workdir / "data.json")
    assert migrated is not None and migrated.schema_version == 8
    for game in migrated.games:
        expected = None if game.launch_price_cents is None else "manual"
        assert game.launch_price_kind == expected


def test_origine_des_jeux_dans_data_json() -> None:
    cat = build.merge_catalog(GAMES, [discovered("ghost-of-yotei", 250634)], [], NOW)
    data = build.build_data(cat, build.price_provider(cat), None, {}, NOW)
    assert [(g.slug, g.origin) for g in data.games] == [
        ("astro-bot", "curated"),
        ("saros", "curated"),
        ("ghost-of-yotei", "discovered"),
    ]


def test_avertissement_pc_pour_un_jeu_cure(http: HttpClient, caplog) -> None:
    cat = build.merge_catalog(
        [{"slug": "ghost", "title": "Ghost", "editions": [{"platform": "ps5"}], "igdb_id": 250634}],
        [],
        [],
        NOW,
    )
    with respx.mock:
        respx.post(TOKEN_URL).respond(json=load_fixture("igdb_token.json"))
        for endpoint, fixture in [
            ("platforms", "igdb_platforms.json"),
            ("release_date_regions", "igdb_release_regions.json"),
            ("release_date_statuses", "igdb_release_statuses.json"),
            ("game_types", "igdb_game_types.json"),
        ]:
            respx.post(f"{API_URL}/{endpoint}").respond(json=load_fixture(fixture))
        respx.post(f"{API_URL}/games").respond(json=load_fixture("igdb_games.json"))
        build._warn_pc_listed(IgdbClient("id", "secret", http), cat)
    assert "ghost a le PC dans ses plateformes (sur la fiche)" in caplog.text
    assert [r.levelname for r in caplog.records] == ["WARNING"]
