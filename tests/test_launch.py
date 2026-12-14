from datetime import date
from decimal import Decimal

from horspc.models import ScrapedObservation
from horspc.prices import launch

RELEASE = date(2026, 11, 3)


def obs(day: str, price: str, **over: object) -> ScrapedObservation:
    fields: dict[str, object] = {
        "slug": "abba",
        "platform": "switch2",
        "merchant": "leclerc",
        "seller": "E.Leclerc",
        "price": price,
        "shipping": None,
        "format": "physical",
        "condition": "new",
        "url": "https://www.e.leclerc/fp/x-1",
        "observed_at": day,
    }
    return ScrapedObservation.model_validate(fields | over)


def test_premier_releve_apres_la_sortie() -> None:
    history = [obs("2026-11-23", "35.00"), obs("2026-11-16", "39.66"), obs("2026-12-20", "20")]
    found = launch.infer("abba", ["switch2"], RELEASE, history)
    assert found == launch.LaunchPrice(Decimal("39.66"), "first_seen")


def test_releve_trop_tardif_ou_avant_sortie_ignore() -> None:
    history = [obs("2026-12-07", "30.00"), obs("2026-10-30", "45.00")]
    assert launch.infer("abba", ["switch2"], RELEASE, history) is None


def test_boite_avec_code_et_autre_edition_ignorees() -> None:
    history = [
        obs("2026-11-05", "19.99", format="code_box"),
        obs("2026-11-05", "29.99", platform="switch"),
    ]
    assert launch.infer("abba", ["switch2"], RELEASE, history) is None


def test_prix_barre_prioritaire_meme_sans_date_de_sortie() -> None:
    history = [obs("2026-11-16", "39.66"), obs("2026-12-07", "34.99", list_price="49.99")]
    found = launch.infer("abba", ["switch2"], None, history)
    assert found == launch.LaunchPrice(Decimal("49.99"), "list_price")


def test_sans_date_de_sortie_ni_prix_barre() -> None:
    assert launch.infer("abba", ["switch2"], None, [obs("2026-11-16", "39.66")]) is None
