"""Prix de lancement déduit des relevés, pour les jeux sans `launch_price` dans games.yaml.

Ordre (le premier qui répond l'emporte) :
1. `list_price` : prix barré (prix de référence) publié par un marchand dans son JSON-LD, sur un
   relevé physique neuf ; le plus récent. Aucune des sources actives ne le publie au 14/12/2026 :
   la règle est prête pour le jour où l'une le fera.
2. `first_seen` : premier prix physique neuf relevé au plus FIRST_SEEN_DAYS jours après la date de
   sortie (le moins cher s'il y en a plusieurs ce jour-là). Ce n'est pas le prix conseillé de
   l'éditeur : le site l'affiche donc comme « prix à la sortie », jamais comme « prix de
   lancement ». Un jeu sorti avant le premier relevé (24/10/2026) n'en a pas.
Les boîtes avec code et le démat ne comptent pas : la réduction affichée compare du physique.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from horspc.models import LaunchPriceKind, ScrapedObservation

FIRST_SEEN_DAYS = 30


@dataclass(frozen=True)
class LaunchPrice:
    amount: Decimal
    kind: LaunchPriceKind


def infer(
    slug: str,
    platforms: Iterable[str],
    release_date: date | None,
    history: Iterable[ScrapedObservation],
) -> LaunchPrice | None:
    wanted = set(platforms)
    physical = [
        o
        for o in history
        if o.slug == slug
        and o.platform in wanted
        and o.format == "physical"
        and o.condition == "new"
    ]
    listed = [o for o in physical if o.list_price is not None]
    if listed:
        latest = max(listed, key=lambda o: (o.observed_at, o.list_price))
        assert latest.list_price is not None
        return LaunchPrice(latest.list_price, "list_price")
    if release_date is None:
        return None
    early = [o for o in physical if 0 <= (o.observed_at - release_date).days <= FIRST_SEEN_DAYS]
    if not early:
        return None
    first_day = min(o.observed_at for o in early)
    return LaunchPrice(min(o.price for o in early if o.observed_at == first_day), "first_seen")
