"""Historique des prix affiché : plus bas prix physique neuf relevé par jour, toutes éditions.

Lu dans data/prices.scraped.jsonl (relevés automatiques seulement). Les boîtes avec code et le
démat sont exclus, comme pour la réduction : on compare des boîtes de jeu. Port exclu (il est
souvent inconnu). Sert à la courbe de la page de jeu, au badge « Plus bas historique » et au flux
RSS des baisses (render.py).
"""

from collections.abc import Iterable
from datetime import date

from horspc.models import ScrapedObservation, to_cents


def daily_lows(
    slug: str, platforms: Iterable[str], history: Iterable[ScrapedObservation]
) -> list[tuple[date, int]]:
    wanted = set(platforms)
    lows: dict[date, int] = {}
    for obs in history:
        if obs.slug != slug or obs.platform not in wanted:
            continue
        if obs.format != "physical" or obs.condition != "new":
            continue
        cents = to_cents(obs.price)
        lows[obs.observed_at] = min(cents, lows.get(obs.observed_at, cents))
    return sorted(lows.items())
