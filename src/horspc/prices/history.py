"""Historique des prix affiché : plus bas prix physique neuf relevé par jour, toutes éditions.

Lu dans data/prices.scraped.jsonl (relevés automatiques seulement). Les boîtes avec code et le
démat sont exclus, comme pour la réduction : on compare des boîtes de jeu. Port exclu (il est
souvent inconnu). Sert à la courbe de la page de jeu, au badge « Plus bas historique » et au flux
RSS des baisses (render.py).

Un marchand absent d'un relevé (page en erreur, source bloquée) garde son dernier prix connu, comme
l'offre affichée (selection.py) : sinon le prix semble monter, puis « baisser » à son retour.
"""

from collections.abc import Container, Iterable
from datetime import date

from horspc.models import ScrapedObservation, to_cents
from horspc.prices.selection import RECENT_DAYS


def daily_lows(
    slug: str,
    platforms: Iterable[str],
    history: Iterable[ScrapedObservation],
    sold_out: Container[tuple[str, str, str]] = (),
) -> list[tuple[date, int]]:
    """`sold_out` : (slug, plateforme, marchand) en rupture, dont le prix n'est pas prolongé."""
    wanted = set(platforms)
    by_day: dict[date, dict[tuple[str, str, str], int]] = {}
    for obs in history:
        if obs.slug != slug or obs.platform not in wanted:
            continue
        if obs.format != "physical" or obs.condition != "new":
            continue
        offer = (slug, obs.platform, obs.merchant)
        by_day.setdefault(obs.observed_at, {})[offer] = to_cents(obs.price)
    lows = []
    known: dict[tuple[str, str, str], tuple[date, int]] = {}
    for day, seen in sorted(by_day.items()):
        known |= {offer: (day, cents) for offer, cents in seen.items()}
        prices = [
            cents
            for offer, (last, cents) in known.items()
            if last == day or (offer not in sold_out and (day - last).days < RECENT_DAYS)
        ]
        lows.append((day, min(prices)))
    return lows
