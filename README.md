# HorsPC

Catalogue des jeux console absents du PC (PS5, Switch, Switch 2, Xbox Series), avec le prix le plus bas relevé en France, mis à jour chaque semaine par un pipeline GitHub Actions et publié en site statique. Le catalogue combine une liste curée et une découverte automatique dans les rayons des enseignes relevées.

**Site : <https://mvth1s.github.io/hors-pc/>**

[![CI](https://github.com/Mvth1s/hors-pc/actions/workflows/ci.yml/badge.svg)](https://github.com/Mvth1s/hors-pc/actions/workflows/ci.yml)
[![Mise à jour](https://github.com/Mvth1s/hors-pc/actions/workflows/update.yml/badge.svg)](https://github.com/Mvth1s/hors-pc/actions/workflows/update.yml)
[![Audit des sources](https://github.com/Mvth1s/hors-pc/actions/workflows/sources-audit.yml/badge.svg)](https://github.com/Mvth1s/hors-pc/actions/workflows/sources-audit.yml)
[![Données du](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fmvth1s.github.io%2Fhors-pc%2Fdata.json&query=%24.generated_at&label=donn%C3%A9es%20du&color=informational)](https://mvth1s.github.io/hors-pc/)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

![Catalogue HorsPC : filtres par console et statut PC, cartes avec jaquette, badges et meilleur prix relevé](docs/catalogue.jpg)

## Ce que montre ce projet

- **Pipeline hebdomadaire, tests bloquants avant déploiement** : cron du lundi, ruff et pytest avant tout build, commit des données puis déploiement GitHub Pages ; un push redéploie sans rien commiter. Preuves : [`.github/workflows/update.yml`](.github/workflows/update.yml), [`tests/test_workflows.py`](tests/test_workflows.py) (jobs et étapes exécutés pour chaque événement).
- **Rendu statique et SEO** : HTML complet au build (catalogue lisible sans JS, une page par jeu), JSON-LD `VideoGame` / `Offer` / `AggregateOffer` / `BreadcrumbList`, sitemap avec `lastmod` réels. Preuves : [`src/horspc/render.py`](src/horspc/render.py), [`tests/test_render.py`](tests/test_render.py), section [SEO et rendu statique](#seo-et-rendu-statique).
- **Relevé de prix automatisé et légal** : exception de fouille de textes et de données (TDM) avec une analyse par source, robots.txt interprété selon la RFC 9309 (jokers, règle la plus longue) et relu à chaque run, 1 requête par seconde par site, aucun contournement (une source qui bloque est arrêtée pour le run), règle de plateforme de confiance. Preuves : [`docs/sources.md`](docs/sources.md), [`src/horspc/robots.py`](src/horspc/robots.py), [`src/horspc/prices/fetch.py`](src/horspc/prices/fetch.py), [`src/horspc/prices/trust.py`](src/horspc/prices/trust.py), [`tests/test_robots.py`](tests/test_robots.py), [`tests/test_scraper.py`](tests/test_scraper.py) (pages figées, aucun appel réseau).
- **Consentement CNIL testé en navigateur headless** : aucune requête Google avant accord ni après refus, vérifié avec Playwright sur l'accueil, les pages légales, la FAQ et une page de jeu. Preuves : [`site/consent.js`](site/consent.js), [`tests/test_consent.py`](tests/test_consent.py), section [Mesure d'audience](#mesure-daudience-ga4-conforme-cnil).
- **Alertes** : Discord si le build planifié échoue ou si une source de prix est bloquée (sans faire échouer le build), issue « Données obsolètes » si `data.json` vieillit, diagnostic `scrape_dry_run` de ce que voient les IP de GitHub Actions, audit mensuel des sources (robots.txt, TDMRep, blocages, CGU) qui ouvre une issue à relire sans jamais activer ni désactiver une source. Preuves : jobs `notify` et `freshness` d'[`update.yml`](.github/workflows/update.yml), [`.github/workflows/discord.yml`](.github/workflows/discord.yml), [`.github/workflows/sources-audit.yml`](.github/workflows/sources-audit.yml), [`src/horspc/prices/probe.py`](src/horspc/prices/probe.py), [`src/horspc/audit.py`](src/horspc/audit.py).
- **Schéma de données versionné et validé** : entrées YAML et sortie `data.json` (v7, éditions par console, origine curée ou découverte) validées par Pydantic v2 ; un `data.json` précédent d'un autre schéma est refusé (seul le v6 est migré). Preuves : [`src/horspc/models.py`](src/horspc/models.py), [`tests/test_build.py`](tests/test_build.py), section [Schéma de `site/data.json`](#schéma-de-sitedatajson-v7).
- **Découverte automatique du catalogue** : produits des rayons Leclerc et Pixmania rattachés à IGDB par correspondance stricte (jamais devinée), filtre « sans version PC », cache d'identification, plafond par run. Preuves : [`src/horspc/discovery.py`](src/horspc/discovery.py), [`tests/test_discovery.py`](tests/test_discovery.py), section [Découverte automatique du catalogue](#découverte-automatique-du-catalogue).
- **Sécurité des workflows** : permissions minimales par job (`permissions: {}` pour les notifications), toutes les actions épinglées par SHA de commit complet, `actions/*` compris (version en commentaire, mises à jour par [Dependabot](.github/dependabot.yml) avec les dépendances Python via l'écosystème `uv`), aucune expression `${{ github.event.* }}` dans les blocs `run` (événement lu avec `jq`), webhook Discord facultatif. Preuves : [`.github/workflows/`](.github/workflows/), tests `test_discord_*` et `test_toutes_les_actions_epinglees_par_sha` de [`tests/test_workflows.py`](tests/test_workflows.py).

## Architecture (vue d'ensemble)

```mermaid
flowchart LR
    subgraph Sources
        IGDB["IGDB API<br/>dates, statut PC, jaquettes"]
        LEC["E.Leclerc<br/>catégories + fiches"]
        PIX["Pixmania<br/>sitemaps + fiches"]
    end
    subgraph Données versionnées
        GY["data/games.yaml"]
        GD["data/games.discovered.yaml<br/>+ discovery.cache.json"]
        DISC["data/discovered.json"]
        HIST["data/prices.scraped.jsonl"]
    end
    CRON(["cron lundi 06:17 UTC<br/>ou workflow_dispatch"]) --> CI["ruff + pytest<br/>bloquants"]
    CI --> BUILD["build Python<br/>src/horspc"]
    GY --> BUILD
    BUILD <--> GD
    IGDB --> BUILD
    LEC -->|"robots.txt RFC 9309, 1 req/s"| BUILD
    PIX -->|"robots.txt RFC 9309, 1 req/s"| BUILD
    BUILD <--> DISC
    BUILD <--> HIST
    BUILD --> VAL{"validation<br/>Pydantic"}
    VAL -->|refus| FAIL["échec du build"]
    VAL --> SITE["site statique<br/>data.json + HTML"]
    SITE --> COMMIT["commit des données"]
    COMMIT --> PAGES["GitHub Pages"]
    FAIL --> DISCORD["Discord"]
    BUILD -->|"source bloquée"| DISCORD
    PAGES -.-> FRESH["issue « Données obsolètes »<br/>si data.json a plus de 8 jours"]
```

Un push sur `main` qui touche `site/`, `src/` ou `data/` passe par les mêmes lint et tests, puis redéploie le site en mode hors ligne (sans IGDB ni relevé, sans commit).

Les commits du bot ne déclenchent pas la CI : après le build, `update.yml` relance donc les tests qui lisent `site/` ou `data/` (marqueur pytest `donnees_generees`, `uv run pytest -m donnees_generees`) sur le site tout juste généré. S'ils échouent, rien n'est commité ni déployé, et le job `notify` prévient sur Discord pour un build planifié ou manuel. `tests/test_workflows.py` vérifie que tout fichier de test lisant `site/` ou `data/` porte ce marqueur.

## Chiffres clés (31/10/2026)

Mesurés sur les données du run manuel [41204737179](https://github.com/Mvth1s/hors-pc/actions/runs/41204737179) (`site/data.json`, `data/games.discovered.yaml`) et sur le dépôt le même jour.

| Indicateur | Valeur |
|---|---|
| Jeux affichés | 150 : 53 curés (`games.yaml`) + 97 découverts |
| Jeux découverts en attente d'une offre à jour | 33 (sur 130 découverts) |
| Éditions par console | 174 : Switch 117, PS5 31, Switch 2 19, Xbox Series 7 |
| Jeux avec au moins une offre | 138 / 150 (151 éditions sur 174 ; 11 éditions en rupture affichée) |
| Durée du dernier build manuel | 8 min 40 s (job `build`, découverte et relevé des prix compris) |
| Sources de prix actives | E.Leclerc, Pixmania (Boulanger désactivé, voir [`docs/sources.md`](docs/sources.md)) |
| Tests | 1 127 (pytest, réseau simulé avec respx, navigateur headless pour le consentement) |
| Taille de `site/` | 25,9 Mo (633 fichiers) |

## Documentation

Catalogue web des **jeux console absents du PC** (PS5, Switch, Switch 2, Xbox Series), sortis ou à venir, avec le prix le plus bas relevé en France. Le site est statique (HTML, CSS, JS vanilla) et lit un unique `site/data.json`, régénéré chaque semaine par GitHub Actions puis publié sur GitHub Pages.

- [Architecture](#architecture) (arborescence du code)
- [Lancer en local](#lancer-en-local)
- [Ajouter un jeu](#ajouter-un-jeu) ([candidats IGDB](#trouver-des-candidats))
- [Découverte automatique du catalogue](#découverte-automatique-du-catalogue)
- [Jeux à venir](#jeux-à-venir)
- [Prix : relevé automatique](#prix--relevé-automatique)
- [Correction d'urgence : prix manuel](#correction-durgence--prix-manuel) ([règle de sélection](#règle-de-sélection))
- [Schéma de `site/data.json`](#schéma-de-sitedatajson-v7) ([jaquettes](#jaquettes))
- [Mise à jour automatique et seuils de fraîcheur](#mise-à-jour-automatique-et-seuils-de-fraîcheur) ([configuration du dépôt](#configuration-du-dépôt-github))
- [SEO et rendu statique](#seo-et-rendu-statique)
- [Mesure d'audience (GA4, conforme CNIL)](#mesure-daudience-ga4-conforme-cnil)
- [Notifications Discord](#notifications-discord)
- [Pages légales](#pages-légales)
- [Crédits](#crédits)
- Sources de prix, cadre légal et preuves : [`docs/sources.md`](docs/sources.md)

## Architecture

Flux de données : [`data/games.yaml`](data/games.yaml) + [`data/games.discovered.yaml`](data/games.discovered.yaml) (découverte automatique) + IGDB + relevé automatique ([`data/prices.scraped.jsonl`](data/prices.scraped.jsonl)) + [`data/prices.manual.yaml`](data/prices.manual.yaml) → [`build.py`](src/horspc/build.py) → validation Pydantic → [`site/data.json`](site/data.json) → [`render.py`](src/horspc/render.py) → HTML statique ; [`site/app.js`](site/app.js) filtre, trie et affiche les prix par console dans le navigateur, sans lire `data.json`.

```text
hors-pc/
├── data/                      # données d'entrée et cache du relevé
│   ├── discovered.json        # EAN et fiches par édition (généré)
│   ├── discovery.cache.json   # rattachements produit → IGDB (généré)
│   ├── discovery.exclude.yaml # faux positifs de la découverte
│   ├── games.discovered.yaml  # jeux découverts dans les rayons (généré)
│   ├── games.yaml             # jeux curés (prioritaires)
│   ├── prices.manual.yaml     # corrections d'urgence (prioritaires)
│   ├── prices.scraped.jsonl   # historique des relevés (généré)
│   ├── redirects.yaml         # anciens slugs → slug actuel
│   ├── sources.audit.yaml     # enseignes de l'audit mensuel
│   └── sources.config.yaml    # sources de prix activées
├── docs/
│   ├── catalogue.jpg          # capture du README
│   ├── maquette/              # maquette du front (non publiée)
│   └── sources.md             # cadre légal, analyse des sources
├── .env.example               # identifiants IGDB (à copier en .env)
├── .github/
│   ├── dependabot.yml         # mises à jour hebdo (actions, uv)
│   └── workflows/
│       ├── ci.yml             # lint + tests (push, PR)
│       ├── discord.yml        # notifications (issues, PR, releases)
│       ├── sources-audit.yml  # audit mensuel des sources
│       └── update.yml         # build hebdo, relevé, Pages, alertes
├── .gitignore
├── LICENSE                    # MIT (code et documentation)
├── NOTICE                     # contenus exclus de la licence
├── pyproject.toml             # dépendances, ruff, pytest
├── .python-version            # Python 3.12
├── README.md
├── scripts/
│   └── og_image.py            # génère site/og-image.png
├── site/                      # site statique publié (GitHub Pages)
│   ├── app.js                 # filtres, tris, prix par console
│   ├── apple-touch-icon.png
│   ├── confidentialite.html   # politique de confidentialité
│   ├── consent.js             # consentement GA4 (CNIL)
│   ├── covers/                # jaquettes WebP (générées)
│   ├── data.json              # catalogue validé (généré)
│   ├── faq.html               # FAQ
│   ├── favicon-32.png
│   ├── favicon.svg
│   ├── fonts/                 # polices auto-hébergées (OFL)
│   ├── game.js                # page de jeu : retour, bande-annonce
│   ├── index.html             # catalogue rendu au build
│   ├── jeux/                  # une page par jeu affiché + redirections, générées
│   ├── mentions-legales.html  # mentions légales
│   ├── methodologie.html      # méthodologie, gabarit des pages de jeu
│   ├── og-image.png           # image de partage 1200 × 630
│   ├── screens/               # captures WebP (générées)
│   ├── sitemap.xml            # plan du site (généré)
│   ├── style.css              # styles, thèmes clair et sombre
│   └── theme.js               # bascule du thème
├── src/
│   └── horspc/
│       ├── audit.py           # audit mensuel des sources
│       ├── build.py           # fusion, validation, data.json
│       ├── candidates.py      # candidats IGDB sans version PC
│       ├── covers.py          # jaquettes et captures IGDB
│       ├── discovery.py       # découverte du catalogue dans les rayons
│       ├── http.py            # client HTTP (UA, retries, 1 req/s)
│       ├── igdb.py            # client IGDB v4
│       ├── __init__.py
│       ├── __main__.py        # CLI
│       ├── models.py          # modèles Pydantic (schéma v7)
│       ├── price_add.py       # saisie d'un relevé manuel
│       ├── prices/            # relevé automatique des prix
│       │   ├── base.py        # interface des fournisseurs
│       │   ├── fetch.py       # robots.txt, blocages
│       │   ├── __init__.py
│       │   ├── manual.py      # prix par édition
│       │   ├── matching.py    # correspondance stricte
│       │   ├── probe.py       # diagnostic scrape_dry_run
│       │   ├── scraper.py     # découverte et relevé
│       │   ├── selection.py   # meilleure offre
│       │   ├── sources.py     # fiches, catégories, sitemaps
│       │   └── trust.py       # plateforme de confiance
│       ├── render.py          # rendu statique, SEO, sitemap
│       ├── robots.py          # robots.txt (RFC 9309)
│       └── stale.py           # jeux sans relevé manuel récent
├── tests/                     # pytest (réseau simulé, headless)
│   ├── conftest.py
│   ├── fixtures/              # réponses IGDB, pages marchandes figées
│   ├── __init__.py
│   ├── test_audit.py
│   ├── test_build.py
│   ├── test_candidates.py
│   ├── test_consent.py
│   ├── test_covers.py
│   ├── test_http.py
│   ├── test_igdb.py
│   ├── test_price_add.py
│   ├── test_render.py
│   ├── test_robots.py
│   ├── test_scraper.py
│   ├── test_selection.py
│   ├── test_site.py
│   ├── test_stale.py
│   ├── test_trust.py
│   └── test_workflows.py
└── uv.lock                    # versions exactes des dépendances
```

## Lancer en local

Prérequis : [uv](https://docs.astral.sh/uv/). Python 3.12 est installé par uv si besoin.

```sh
uv sync
cp .env.example .env          # puis renseigner IGDB_CLIENT_ID et IGDB_CLIENT_SECRET
uv run python -m horspc build # régénère site/data.json
python3 -m http.server -d site 8000   # puis http://localhost:8000
```

Les identifiants IGDB sont ceux d'une application Twitch (<https://dev.twitch.tv/console/apps>). Sans identifiants, `uv run python -m horspc build --offline` reprend les champs IGDB et le `generated_at` du `data.json` existant (ou l'heure courante s'il n'existe pas).

Codes de sortie du build : `0` OK, `1` validation refusée (entrées ou sortie) ou `data.json` précédent présent mais mal formé (JSON invalide, `schema_version` différent du schéma courant, ou contenu refusé par le modèle ; seul un fichier absent est toléré, et un fichier v6 est migré en v7 avec une ligne INFO) ; dans les deux cas `data.json` n'est pas modifié, `2` identifiants IGDB manquants.

Journalisation : le niveau WARNING est réservé à ce qui demande une action (source de prix bloquée, IGDB injoignable, variante PC suspecte, PC dans les plateformes IGDB d'un jeu de `games.yaml`, fiche IGDB introuvable ou date de sortie absente pour un jeu de `games.yaml`). Les offres refusées par le relevé (rupture, vendeur tiers, article non neuf, autre produit…) sont le fonctionnement normal : détail par fiche en DEBUG, une ligne INFO récapitulative par motif (`Offres refusées : 92 aucune offre en ligne, 8 vendeur tiers, 4 article non neuf`). Les nouveaux essais HTTP, images non téléchargées (gardées au run suivant), URL interdites par robots.txt et fiches retirées sont en INFO ; les fiches sans données structurées restent signalées dans le résumé du run et sur Discord.

Tests et lint :

```sh
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

## Ajouter un jeu

La plupart des jeux arrivent seuls, par la [découverte automatique](#découverte-automatique-du-catalogue). `games.yaml` sert aux jeux à suivre avant leur mise en rayon (GTA VI) et aux corrections : une entrée de `games.yaml` est prioritaire sur un jeu découvert de même `igdb_id` ou de même slug, et seule elle accepte `launch_price`, `pc_override`, `release_date_override` et `description_fr`.

**Règle : une entrée de `games.yaml` = un jeu, avec une édition par console sans version PC.** Chaque édition a ses propres EAN, fiches et offres (GTA VI : `ps5` et `xbox_series` ; Zelda Tears of the Kingdom : `switch` et `switch2`, la « Nintendo Switch 2 Edition »). Le site affiche une carte par jeu.

```yaml
- slug: astro-bot                 # kebab-case, unique
  title: Astro Bot
  editions: [{platform: ps5}]     # une par console : ps5 | switch | switch2 | xbox_series
  igdb_id: 255340                 # optionnel : sinon recherche IGDB par titre et plateforme
  launch_price: 69.99             # € TTC, ou null
  launch_price_source: https://…  # obligatoire si launch_price est renseigné
  pc_override:                    # optionnel, prioritaire sur IGDB
    status: none                  # none | announced | released
    source_url: https://…
    checked_at: 2026-10-24
  release_date_override:          # optionnel, prioritaire sur IGDB (date future admise)
    date: 2026-04-30
    source_url: https://…
```

**Alias d'édition.** Une édition peut porter `aliases`, liste de noms commerciaux exacts de cette édition seule, recopiés du nom produit marchand (validés : chaînes non vides, sans espaces autour, sans doublon). Au relevé, un produit de l'édition correspond s'il passe `title_matches` contre le titre, les noms IGDB **ou** un alias, avec la même règle stricte : la plateforme de l'édition et elle seule, aucun mot en trop (un pack avec housse ou une édition collector restent refusés). Les mots de plateforme de l'alias (« Nintendo Switch 2 ») sont retirés avant la comparaison, comme ils le sont du nom du produit. Un alias ne sert qu'à son édition : ni aux autres éditions du jeu, ni aux autres jeux. Il sert aux éditions vendues sous un nom composé, que la règle générale refuse :

```yaml
- slug: pikmin-4
  title: "Pikmin 4"
  editions:
    - {platform: switch}
    - platform: switch2
      aliases: ["Pikmin 4 - Nintendo Switch 2 Edition + Academie Dandori"]  # nom Leclerc
```

Sans `igdb_id`, le build journalise l'identifiant trouvé (`IGDB : astro-bot → 255340`). Seule une correspondance exacte et unique du titre est retenue : sans correspondance exacte, ou avec plusieurs fiches au même titre, le jeu reste sans données IGDB et un WARNING invite à épingler l'`igdb_id` (aucun repli sur le premier résultat). Les fiches épinglées sont demandées par lots de 500 (limite d'IGDB par requête). Un jeu dont le `pc_status` passe à `released` reste dans `data.json` mais n'est plus affiché ; on peut ensuite le retirer de `games.yaml`.

### Trouver des candidats

`uv run python -m horspc candidates [--limit 50] [--min-ratings 20] [--recent-limit 20] [--include-legacy] [--output data/candidates.yaml]` interroge IGDB et écrit un YAML au format de `games.yaml`, **à curer à la main** (le fichier est ignoré par git ; la commande refuse d'écrire dans `games.yaml`).

- Jeux sur PS5, Switch, Switch 2 ou Xbox Series (ids lus par slug via `/platforms` : `ps5`, `switch`, `switch-2`, `series-x-s`), de type Main Game, Remake ou Remaster (ids lus via `/game_types`), hors éditions (`version_parent`), absents de `games.yaml`.
- Exclusion PC avec la même logique que `pc_status`, appliquée à la fiche, à ses fiches liées (`remasters`, `remakes`, `ports`, `expanded_games`, `standalone_expansions`) et à ses éditions, ainsi qu'au jeu d'origine (`parent_game`) pour un Remaster ou un Port (même jeu), mais pas pour un Remake (autre jeu) : seul un jeu **released** sur PC est écarté ; un portage annoncé reste candidat, signalé en commentaire.
- Première sortie sur PS5, Switch, Switch 2 ou Xbox Series (les originaux PS4, Wii U, GBA… ressortis sur ces consoles sont écartés, sauf `--include-legacy`). `platforms` reprend les consoles de cette première sortie.
- Deux sections : les plus notés (`total_rating_count`, seuil `--min-ratings`), puis « Sorties récentes » des 365 derniers jours triées par `hypes`, sans seuil (le champ `follows` n'est plus renseigné par IGDB).

## Découverte automatique du catalogue

À chaque build complet (cron et `workflow_dispatch`, avec IGDB et relevé), [`discovery.py`](src/horspc/discovery.py) met à jour [`data/games.discovered.yaml`](data/games.discovered.yaml) sans aucune saisie, à partir des sources de prix déjà actives (aucune nouvelle source) :

1. **Récolte** : les cartes des pages catégories E.Leclerc (nom, EAN, fiche) et les URL des sitemaps produits Pixmania dont le slug cite exactement une console cible. C'est le même `Scraper` que le relevé, donc les mêmes règles (robots.txt RFC 9309, 1 requête par seconde et par hôte, source arrêtée au premier blocage) et les mêmes pages lues une seule fois par run. Aucune fiche n'est ouverte à ce stade. Les produits d'occasion ou reconditionnés sont écartés.
2. **Identification** : un index IGDB des fiches présentes sur PS5, Switch, Switch 2 ou Xbox Series (environ 35 000 au 30/10/2026, hors éditions, noms alternatifs en écriture latine compris) est lu par lots de 500. Un produit est rattaché à un jeu par `title_matches`, la règle stricte du relevé des prix : titre ou nom alternatif, plus la plateforme, plus l'édition standard, sans mot en trop hors éditeurs et studios IGDB. Les éditions spéciales, packs, accessoires et cartes prépayées ne correspondent donc à aucun jeu. Si plusieurs jeux correspondent, celui dont le titre couvre strictement le plus de mots du nom l'emporte ; toute autre égalité est **écartée et journalisée, jamais devinée**. Les éditions IGDB (« Nintendo Switch 2 Edition ») ajoutent leur plateforme au jeu parent.
3. **Filtre** : types Main Game, Remake ou Remaster, avec la logique de `candidates` (fiche, fiches liées, éditions, jeu d'origine d'un Remaster ou d'un Port) : un jeu sorti sur PC est écarté. Pour les jeux découverts, la règle est plus stricte : le PC présent dans les plateformes IGDB (fiche, fiches liées, jeu d'origine) suffit, même sans date. Pour un jeu de `games.yaml`, la même détection donne seulement un WARNING au build. Un jeu sorti d'abord ailleurs (PS4…) est gardé : seul le statut PC exclut.
4. **Titre** (jamais le nom marchand) : localisation IGDB « Europe » ; à défaut, libellé français Wikidata (voir ci-dessous) ; à défaut, nom alternatif qui a servi au rapprochement avec un produit Leclerc ; à défaut, nom alternatif commenté « French title » ; sinon nom IGDB. Un nom alternatif à la casse douteuse (entièrement en majuscules, ou « LIBéREZ ») sert au rapprochement mais n'est jamais affiché : on passe à la source suivante (1 titre concerné au 31/10/2026). IGDB n'a pas de région France ; 115 titres sur 131 restaient en anglais au 30/10/2026, d'où le libellé Wikidata ([issue #8](https://github.com/Mvth1s/hors-pc/issues/8), option B, `src/horspc/titles_fr.py`) : lien Wikipédia de la fiche IGDB (`websites`, type 3), page Wikipédia lue par le Fetcher (robots.txt vérifié) pour son QID (`wgWikibaseItemId`), puis `https://www.wikidata.org/wiki/Special:EntityData/<QID>.json` (seul chemin de Wikidata autorisé par robots.txt : ni SPARQL ni API), libellé `fr` retenu seulement si l'item porte P5794 égal au slug IGDB du jeu (une page de série est ainsi écartée). Cache `data/titles.wikidata.json` par `igdb_id`, revérifié tous les 30 jours ; Wikipédia ou Wikidata injoignable : le cache sert, le build continue. Environ 39 % des jeux ont un lien Wikipédia dans IGDB (mesure du 30/10/2026).
5. **Mise à jour** : un jeu connu est revérifié à chaque build complet (statut PC, règle stricte, exclusions, passage dans `games.yaml`) et retiré s'il ne passe plus. Absent des rayons **4 runs complets consécutifs**, il est retiré ; un run où une source est bloquée ou vide ne compte pas. Les nouveaux jeux entrent au plus **300 par run** (`--max-new`), sorties à venir et récentes d'abord, puis les plus notés ; le reste attend le run suivant. Le slug est celui d'IGDB, figé à la première découverte et suffixé par l'`igdb_id` s'il est déjà pris.
6. **Affichage** : un jeu découvert n'apparaît sur le site (et dans `data.json`, `origin: discovered`) qu'avec une **offre relevée de moins de 30 jours**, acceptée par la règle de confiance. Sinon il reste en attente dans `games.discovered.yaml`. Il a une jaquette et une seule capture.

- **Cache** ([`data/discovery.cache.json`](data/discovery.cache.json)) : un produit rattaché (URL + console) ne l'est plus jamais à nouveau ; un produit sans correspondance ou ambigu est réessayé après 14 jours ; les verdicts définitifs (sorti sur PC, type non retenu) évitent de redemander ces fiches. Sans produit à identifier, seules les fiches utiles sont lues, pas l'index complet. Les produits qui ne sont plus en rayon sont oubliés.
- **Faux positifs** : [`data/discovery.exclude.yaml`](data/discovery.exclude.yaml) (`igdb_id`, `reason`, `date`, validé par Pydantic) écarte un jeu de la découverte, par exemple Tales of Symphonia Remastered (original sorti sur PC, non relié par IGDB) ou Master Detective Archives: Rain Code (version Plus sortie sur PC, fiche IGDB distincte).
- **Variantes PC suspectes** (signalement, jamais une exclusion) : pour chaque jeu retenu, les fiches IGDB sorties sur PC dont le nom est celui du jeu ou d'un nom alternatif suivi d'un suffixe de variante (« Plus », « Definitive », « Deluxe », « Complete », « HD », « Remastered », « Edition »…) ou d'un « + » sont listées dans le rapport du dry-run (`suspects_pc_variant`) et en WARNING au build complet. Recherche par préfixe de nom sur toute la base IGDB, paginée (une variante peut n'exister que sur PC) ; aucun suspect au 31/10/2026 après l'exclusion de Rain Code.
- **IGDB** : `api.igdb.com` est interrogé à 4 requêtes par seconde (limite documentée) ; `images.igdb.com` et les enseignes restent à 1 requête par seconde. IGDB indisponible pendant la découverte : la liste précédente est gardée, le build continue.
- **Mesure sans écriture** : `uv run python -m horspc discover --dry-run [--report bilan.json] [--kept jeux.tsv] [--sample 40]` compte ce qui serait retenu (motifs d'écart avec exemples, jeux curés introuvables, estimation des coûts, offres d'un échantillon de fiches) sans rien écrire dans `data/` ni `site/`.

Mesures du 30/10/2026 (dry-run, puis deux builds complets réels hors dépôt) :

| Indicateur | Valeur |
|---|---|
| Produits en rayon | environ 7 530 (Leclerc 1 930, Pixmania 5 600) |
| Rattachés, ambigus écartés, sans correspondance | environ 3 250, 40, 4 240 |
| Jeux identifiés, dont déjà curés | environ 1 680, dont 44 |
| Écartés : sortis sur PC, PC dans les plateformes, type non retenu | environ 1 275, 25, 210 |
| **Retenus** | **130**, dont **99 affichés** (offre à jour) et 31 en attente |
| Titres : localisation Europe, nom Leclerc, « French title », nom IGDB | 1, 10, 5, 114 |
| Durée du build complet | 15,5 min au premier run (fiches et images des 130 jeux), 6,4 min ensuite |
| Taille de `site/` | 16 → 26 Mo (jaquette + 1 capture + page par jeu découvert) |
| `data/discovery.cache.json` | 1,7 Mo, une ligne par produit en rayon |

Écartés après mesure : une édition « Day One » ou « Launch Edition » comptée comme édition standard (38 jeux joignables seulement ainsi, dont 1 sans version PC) ; SPARQL Wikidata (`Disallow: /sparql`). Seuil d'alerte pour l'historique git : au-delà de 500 Mo de pack (ou 50 Mo par mois), passer les images en `actions/cache`.

## Jeux à venir

Un jeu dont `release_date` est future reste au catalogue (tant qu'aucune version PC n'est sortie) avec un badge « Sortie le JJ/MM/AAAA », en plus de son statut PC. La date de référence est celle du build ; entre deux builds, `app.js` et `game.js` retirent le badge dès que la date est passée (date locale du visiteur). Grand Theft Auto VI (19/11/2026) est référencé dans son édition PS5 ; l'édition Xbox Series ferait une seconde entrée (une entrée = une référence achetable).

## Prix : relevé automatique

Chaque build complet (cron du lundi et `workflow_dispatch`, jamais sur push ni `--offline`) relève les prix sur les sources activées dans `data/sources.config.yaml` : **E.Leclerc, Pixmania** (Boulanger désactivé : HTTP 400 depuis les IP de GitHub Actions). Cadre légal, preuves et sources exclues : [docs/sources.md](docs/sources.md). Aucune saisie : ni prix, ni URL, ni EAN.

- **Découverte** (sans URL saisie, uniquement par des chemins autorisés par robots.txt), dans cet ordre : pages catégories E.Leclerc (`/cat/jeux-ps5`, `jeux-switch`, `jeux-switch-2`, `jeux-xbox-series`, retrouvées dans le sitemap de navigation ; nom et EAN de chaque carte, `gtin13` vérifié sur la fiche), sitemaps produits de Pixmania (slugs lisibles, EAN lu dans le `gtin13` de la fiche), puis fiche E.Leclerc ouverte directement par un EAN venu de Pixmania (`/fp/x-<EAN>`, le site redirige vers la fiche). Une catégorie n'est lue que si une de ses éditions attend une découverte, au plus une fois par run (au pire 138 pages, environ 2 min 20 et 115 Mo ; aucune quand tout est trouvé). Pagination `?page=N` jusqu'à une page vide, sans tri ni filtre (interdits par robots.txt, lignes 14 à 23) ; elle est instable (pages répétées), et un produit manqué est recherché à nouveau 14 jours plus tard. Détails : [docs/sources.md](docs/sources.md). La recherche interne de Leclerc est interdite par son robots.txt et ses sitemaps ne contiennent que des URL `/fp/<EAN>`, sans titre : c'est pourquoi l'EAN vient des pages catégories ou de Pixmania (ou du cache, pour les EAN trouvés via Boulanger avant sa désactivation). Les EAN (un ensemble par jeu : Mario Kart World en a deux selon les enseignes) et les URL sont mis en cache dans `data/discovered.json` ; une recherche infructueuse n'est relancée qu'après 14 jours, une fiche disparue (404) est recherchée à nouveau.
- **Boîte avec code** : un produit dont le nom mentionne « code in a box », « code dans la boîte », « code de téléchargement », « digital code »…, ou dont la description JSON-LD dit explicitement que la boîte ne contient qu'un code (« ne contiendra qu'un code », « aucun disque ne sera inclus »), prend le format `code_box`, affiché « Boîte avec code de téléchargement ». Une simple mention d'un code dans la description (bonus, pack console) ne suffit pas.
- **Correspondance stricte** : même EAN, ou titre + plateforme + édition standard (aucun mot en trop hors liste blanche : « deluxe », « collector », « pack », « steelbook », « code de téléchargement »… rejettent l'offre). Les noms alternatifs IGDB (`alternative_names`) sont acceptés comme titres (« GTA VI »), et les éditeurs et studios IGDB du jeu comme mots tolérés (« Sony Interactive Entertainment SAROS »). Sur Pixmania, un nom de produit sans plateforme prend celle du slug de l'URL, à condition que le slug en cite exactement une et que ce soit celle de l'entrée (`saros-ps5-528089`). Un nom avec un mot inconnu en tête (« Microids Astro Bot ») n'est rattaché que par un EAN déjà connu du jeu.
- **Limite** : les EAN de Pixmania (souvent des imports) ne correspondent pas toujours à ceux de Leclerc (Mario Kart World : `0045496312329` chez Pixmania, `0045496312336` chez Leclerc). Un jeu absent des catégories Leclerc (pagination instable, rupture) peut donc n'avoir que le prix Pixmania, voire aucun prix ; au 25/10/2026, 39 jeux sur 50 ont une offre.
- **Lecture** : JSON-LD `Product`/`Offer` (prix, devise, état, disponibilité, `gtin13`) ; vendeur dans le JSON-LD (Leclerc) ou le HTML (Boulanger, Pixmania).
- **Règle de plateforme de confiance** (`prices/trust.py`) : neuf, livrable en France, vendeur professionnel (l'enseigne, ou un vendeur de la place de marché de Pixmania, réservée aux pros), plateforme établie dans l'UE, jamais de revendeur de clés. Offre refusée sinon, ou sans vendeur identifié, ou indisponible.
- **Politesse** : User-Agent `HorsPC/<version> (+https://github.com/Mvth1s/hors-pc)`, robots.txt relu à chaque run (y compris après une redirection), 1 requête par seconde au plus par hôte, timeouts, nouvel essai sur 5xx uniquement. Une réponse 400, 401, 403, 429, une page de défi (captcha, anti-bot) ou un robots.txt non vérifiable (tout code autre que 200, 404 et 410, ou erreur réseau) marque la source **bloquée pour le run** : plus aucune requête, pas de nouvel essai, aucun contournement (ni proxy, ni changement d'User-Agent, ni navigateur headless, ni résolution de captcha).
- **Rupture** : une fiche trouvée sans offre en ligne est mémorisée dans `discovered.json` (`out_of_stock`, date du dernier constat) et relevée à chaque run ; sans autre offre, le site affiche « En rupture chez E.Leclerc, constaté le JJ/MM/AAAA » (`editions[].out_of_stock` dans `data.json`), et le prix réapparaît au retour du stock.
- **Historique** : chaque relevé est ajouté à `data/prices.scraped.jsonl` (une ligne par jeu, source et jour), versionné avec le site.
- **Bilan** : `--scrape-report <fichier>` écrit le bilan du run (relevés, sources bloquées, fiches sans JSON-LD, événements). `--no-scrape` fait un build complet sans relevé.
- **Couverture** : chaque build avec relevé ajoute une ligne à `data/coverage.jsonl` (par marchand : fiches suivies, prix relevés, ruptures du jour, offres écartées et leurs motifs principaux, erreurs, blocage). Le job `coverage` d'`update.yml` compare ce run au précédent (`uv run python -m horspc coverage`) et écrit le tableau dans le résumé du run. Une baisse d'au moins 30 % des prix relevés d'un marchand qui en avait au moins 10, un marchand suivi sans aucun prix, ou une source bloquée ouvrent l'issue « Couverture des prix en baisse » (label `couverture-prix`, commentée tant qu'elle reste ouverte) et envoient un message Discord. Seuils : `DROP_RATIO` et `MIN_BASE` dans `src/horspc/coverage.py`. Les lignes `backfill: true` ont été reconstituées à partir de `prices.scraped.jsonl` (prix relevés seulement).
- **Diagnostic depuis GitHub Actions** : Actions › Mise à jour › Run workflow, en cochant `scrape_dry_run`. Le job `probe` remplace alors le build (ni commit, ni déploiement, ni issue de fraîcheur) et écrit dans le résumé du run, pour chaque source activée, ce que voient les IP de GitHub Actions : robots.txt, code HTTP, page de défi éventuelle, JSON-LD lu (prix, vendeur), avec les mêmes règles que le relevé. En local : `uv run python -m horspc scrape-probe`.

Dans `data.json`, `offer.source` vaut `scraped` ou `manual`, et `offer.seller` nomme le vendeur pro d'une place de marché (`null` quand c'est l'enseigne) : le site affiche alors « ShopVite via Pixmania ».

## Correction d'urgence : prix manuel

`data/prices.manual.yaml` ne sert qu'à corriger un relevé automatique erroné ; rien sur le site n'en dépend. Un relevé manuel est **prioritaire** sur un relevé automatique de la même édition, du même marchand et du même jour. Champ `platform` : obligatoire si le jeu a plusieurs éditions, facultatif sinon. Les anciennes observations restent : elles forment l'historique.

`uv run python -m horspc price add` guide la saisie : jeu (liste numérotée ou slug, complétion avec Tab), édition (si le jeu en a plusieurs), marchand (liste blanche), format (déduit du marchand), prix, port (vide = inconnu), vente par l'enseigne (refus explicite sinon) et URL. `observed_at` vaut la date du jour. Le relevé est validé avec les mêmes modèles que le build et ajouté en fin de fichier, commentaires et ordre préservés (ruamel.yaml) ; rien n'est écrit si la validation échoue.

`uv run python -m horspc stale` liste les jeux à relever : sans aucun relevé, ou dont l'offre retenue est `stale` (aucun relevé de moins de 30 jours). Ils sont triés du plus ancien dernier relevé au plus récent (sans relevé en tête), avec la date et l'URL du dernier relevé et le dernier relevé de chaque marchand.

```yaml
- slug: astro-bot
  price: 53.30              # € TTC, article seul
  shipping: null            # frais de port en € ; 0 = offerts ; null = inconnus
  format: physical          # physical | digital
  condition: new
  merchant: amazon          # identifiant de la liste blanche ci-dessous
  sold_by_merchant: true    # vendu par l'enseigne elle-même, pas par un vendeur tiers
  url: https://www.amazon.fr/dp/…
  observed_at: 2026-10-20
```

Marchands admis (`MERCHANTS` dans `src/horspc/models.py`), le domaine de `url` devant correspondre :

| Format | Identifiants |
|---|---|
| physical | `amazon`, `cdiscount` (ecommerce) ; `fnac`, `darty`, `boulanger`, `cultura` (culture_tech) ; `micromania` (specialiste) ; `leclerc`, `auchan` (grande_distribution) |
| digital (officiel uniquement) | `playstation-store`, `nintendo-eshop` (store_officiel) |

Chaque marchand a une `category` (`grande_distribution`, `specialiste`, `culture_tech`, `ecommerce`, `store_officiel`).

**Règle : un relevé n'est valable que si le prix est accessible partout en France en livraison à domicile** (pas de prix de drive, de retrait ou de magasin). Enseignes écartées : Intermarché et Super U (prix du magasin choisi, livraison selon le magasin), Carrefour (aucune fiche de jeu vendue par Carrefour lui-même trouvée), Lidl (pas de jeux PS5/Switch en ligne).

Sont refusés à la validation, avec un message explicite : les marketplaces (`rakuten`, `ebay`), les revendeurs de clés (Instant Gaming, Eneba, G2A, Kinguin, CDKeys, Gamivo, K4G, HRK, etc.), toute observation avec `sold_by_merchant: false`, un marchand inconnu, une URL hors du domaine du marchand, et une date future.

### Règle de sélection

1. Pour chaque couple (marchand, format), seul le relevé le plus récent compte.
2. Parmi les relevés de **moins de 30 jours** : le **physique neuf** le moins cher ; à défaut, la **boîte avec code de téléchargement** (`code_box`) la moins chère ; à défaut, le **démat officiel** le moins cher.
3. La comparaison porte sur `price + shipping` quand le port est connu, sinon sur `price` seul.
4. Sans relevé récent : le relevé le plus récent, marqué `stale: true` (« Prix à vérifier » sur le site).
5. Égalité : relevé le plus récent, puis ordre alphabétique du marchand.

`discount_pct` = `round(100 × (1 − price / launch_price))`, port exclu, quel que soit `launch_price_kind` ; `null` sans prix de lancement. Le badge n'est affiché que si la réduction est positive.

## Schéma de `site/data.json` (v8)

Montants en centimes (entiers), dates ISO 8601, horodatages UTC (`Z`). Le formatage (`53,30 €`, `JJ/MM/AAAA`) est fait par le front. Le modèle de référence est `DataFile` dans `src/horspc/models.py`.

```json
{
  "schema_version": 8,
  "generated_at": "2026-10-26T06:17:42Z",
  "currency": "EUR",
  "games": [
    {
      "slug": "astro-bot",
      "title": "Astro Bot",
      "origin": "curated",
      "platforms": ["ps5"],
      "release_date": "2024-09-06",
      "release_date_source": "igdb",
      "launch_price_cents": 6999,
      "launch_price_kind": "manual",
      "igdb_id": 255340,
      "igdb_url": "https://www.igdb.com/games/astro-bot",
      "igdb_fetched_at": "2026-10-26T06:17:40Z",
      "cover_url": "covers/astro-bot.webp",
      "cover_image_id": "coba3k",
      "pc_status": "none",
      "pc_status_source": "igdb",
      "developers": ["Team Asobi"],
      "publishers": ["Sony Interactive Entertainment"],
      "summary": "Buckle up for some epic PlayStation camaraderie…",
      "summary_source": "igdb",
      "screenshots": [{"image_id": "scsiqf", "url": "screens/astro-bot/scsiqf.webp"}],
      "trailer_youtube_id": "wHMNQzLG_Jg",
      "editions": [
        {"platform": "ps5", "offer": {"platform": "ps5", "price_cents": 5330, "…": "…"},
         "sold_digital": true, "listed_physical": true}
      ],
      "best_offer": {
        "platform": "ps5",
        "price_cents": 5330,
        "shipping_cents": null,
        "discount_pct": 24,
        "format": "physical",
        "condition": "new",
        "merchant": "Pixmania",
        "seller": "ShopVite",
        "url": "https://www.pixmania.com/fr/fr/…",
        "observed_at": "2026-07-18",
        "source": "scraped",
        "stale": true
      }
    }
  ]
}
```

- `release_date` : plus ancienne sortie sur l'une des plateformes du jeu, parmi les dates IGDB en région `europe` ou `worldwide` et au statut « Full Release » ou sans statut (accès anticipé, Advanced Access, alpha, bêta, etc. sont écartés). Les ids de région et de statut sont lus par leur nom via `/release_date_regions` et `/release_date_statuses`. Si aucune date ne passe ces filtres, le build journalise le slug et le nombre de dates écartées par motif : en WARNING pour un jeu de `games.yaml` (ajouter alors un `release_date_override`), en INFO pour un jeu découvert, qui n'en a pas.
- `release_date_source` : `igdb`, `manual` (`release_date_override`) ou `null` si `release_date` est `null`. Ajouté en v2.
- `pc_status` : déduit des `release_dates` PC d'IGDB (toutes régions), les lignes au statut Cancelled étant ignorées. `released` si une ligne Full Release, Early Access, Advanced Access, Offline ou sans statut a une date passée ; `announced` pour toute autre ligne retenue (date future ou absente, ou statut Alpha, Beta…) ; `none` si aucune ligne PC n'est retenue, même si le PC figure dans les plateformes du jeu. `pc_status_source` vaut `manual` quand `pc_override` est utilisé.
- L'identifiant de la plateforme PC n'est pas codé en dur : il est lu via l'endpoint `platforms` d'IGDB (slug `win`).
- Si IGDB est injoignable, les champs IGDB (dont `igdb_fetched_at`) sont repris du `data.json` précédent ; le build n'échoue pas.
- `editions[].sold_digital` / `editions[].listed_physical` : preuves IGDB tirées d'`external_games` pour la plateforme de l'édition (vente sur un store officiel ou Amazon au format Digital ; entrée au format Physical). Le badge « Physique et numérique » n'est affiché que si `sold_digital` est vrai **et** qu'une preuve physique existe (`listed_physical`, ou une offre `physical` relevée ; une `code_box` ne compte pas). Aucun autre badge de format (jamais « Numérique uniquement » ni « Physique uniquement ») : l'absence d'une entrée IGDB ne prouve pas l'absence d'une édition. Champs ajoutés en v5 avec `false` par défaut.
- `price_history` (v8) : plus bas prix physique neuf relevé par jour, toutes éditions, port exclu (`[{"date", "price_cents"}]`, ordre chronologique), tiré de `prices.scraped.jsonl` par `prices/history.py`. Les boîtes avec code et le démat n'y entrent pas.
- `summary_fr` (v8) : traduction automatique de `summary` quand `summary_source` vaut `igdb`, `null` sinon (voir [Traduction des résumés](#traduction-des-résumés)).
- `launch_price_kind` (v8) : origine de `launch_price_cents`, `null` si et seulement s'il est `null`. `manual` : `launch_price` de `games.yaml` (avec sa source), seul présenté comme « Prix de lancement » ; sinon, déduit des relevés par `prices/launch.py` : `list_price`, prix barré publié par un marchand dans son JSON-LD (`priceSpecification` de type `StrikethroughPrice` ou `ListPrice`, le plus récent ; aucune source active ne le publie au 14/12/2026), affiché « Prix de référence (marchand) » ; à défaut `first_seen`, premier prix physique neuf relevé au plus 30 jours après la sortie (le moins cher ce jour-là), affiché « Prix relevé à la sortie ». Un jeu sorti avant le premier relevé (24/10/2026) n'en a donc pas, et le site n'affiche alors aucun prix de lancement. Un `data.json` v7 est migré à la lecture (`manual` si un prix existe), comme un v6 (chaîne v6 → v7 → v8).
- `origin` (v7) : `curated` pour un jeu de `games.yaml`, `discovered` pour un jeu de la [découverte automatique](#découverte-automatique-du-catalogue). Un `data.json` précédent en v6 est migré à la lecture (`origin: curated`, tous ses jeux venant de `games.yaml`), avec une ligne INFO : le `data.json` versionné reste ainsi lisible par le build hors ligne du push jusqu'au build complet suivant. Toute autre version est refusée.
- `editions` (v6) : une par console, avec son offre (`null` sans relevé) et ses preuves de format ; `platforms` en est dérivé (filtres) ; `best_offer` est la meilleure offre toutes éditions, avec sa `platform` : à jour avant « Prix à vérifier », puis physique, boîte avec code, démat, puis prix port compris.
- `offer.seller` : vendeur professionnel d'une place de marché (« ShopVite » sur Pixmania), `null` quand l'enseigne vend elle-même ; `offer.source` : `scraped` (relevé automatique) ou `manual` (correction d'urgence). Ajoutés en v5.
- `cover_url` : chemin relatif `covers/<slug>.webp`, ou `null` sans jaquette ; `cover_image_id` : `image_id` IGDB de la jaquette présente sur disque. Ajoutés en v3. Le site ne charge jamais d'image depuis `images.igdb.com`.

### Traduction des résumés

Les résumés IGDB sont en anglais. `src/horspc/translate.py` les traduit **hors ligne** avec le modèle `translate-en_fr` 1.9 d'[Argos Translate](https://github.com/argosopentech/argos-translate) : aucun service distant, aucune clé. La bibliothèque `argostranslate` n'est pas installée (elle tire PyTorch et CUDA, plusieurs Go, pour la seule découpe en phrases) : le modèle est lu directement avec `ctranslate2` (CPU, int8) et `sentencepiece`, groupe de dépendances `traduction` (`uv sync --group traduction`), et les phrases sont découpées par une expression régulière.

- Dans `update.yml`, le modèle (65 Mo) est téléchargé depuis `argos-net.com`, vérifié par son SHA-256, puis gardé par `actions/cache` ; `HORSPC_ARGOS_MODEL` pointe vers son dossier. Sans modèle (téléchargement en échec, push, `--offline`, poste local), le build ne traduit rien et reprend les traductions déjà faites.
- Cache `data/translations.fr.json`, indexé par l'empreinte SHA-256 du texte anglais : un résumé inchangé n'est jamais retraduit ; le cache est élagué au build complet. Le premier remplissage (153 résumés) a pris 116 s sur 2 cœurs.
- `summary_fr` (v8) n'existe que pour un résumé IGDB (`summary_source: igdb`) ; la page de jeu l'affiche à la place de l'anglais, la JSON-LD `description` aussi. La qualité est celle d'une traduction automatique (contresens possibles sur le vocabulaire du jeu vidéo) : `description_fr` dans `games.yaml` reste prioritaire pour corriger un jeu.
- En local : télécharger et dézipper le modèle, puis `HORSPC_ARGOS_MODEL=<dossier>/translate-en_fr-1_9 uv run --group traduction python -m horspc build`.

### Jaquettes

- Au build complet, `covers.py` récupère l'`image_id` de la cover IGDB de chaque jeu et télécharge `t_cover_big` (264 × 352) **directement en WebP** : IGDB sert ce format quand on demande l'extension `.webp`, aucune conversion ni dépendance n'est nécessaire. Le contenu est vérifié (en-tête `RIFF…WEBP`).
- Le fichier n'est retéléchargé que si l'`image_id` a changé par rapport au `data.json` précédent, ou s'il manque. En cas d'échec, l'ancien fichier est conservé ; si IGDB n'a plus de cover, le fichier est supprimé, ainsi que les jaquettes de jeux retirés du catalogue.
- Les fichiers ne sont écrits qu'après validation et écriture de `data.json` : un build refusé ne touche pas `site/covers/`.
- En `--offline` (ou si IGDB est indisponible), les fichiers déjà présents sont réutilisés tels quels ; rien n'est téléchargé ni supprimé.
- Le front affiche la jaquette (`width`/`height`, `loading="lazy"`) et retombe sur le visuel à initiales, avec la mention « Visuel provisoire », si `cover_url` est `null`.

## Mise à jour automatique et seuils de fraîcheur

`.github/workflows/update.yml` se comporte différemment selon l'événement :

| Événement | Build | Commit de `data.json` et `site/covers/` | Déploiement Pages | Job `freshness` |
|---|---|---|---|---|
| `schedule` (**lundi 06:17 UTC**) et `workflow_dispatch` | complet, avec IGDB (secrets) | oui, s'il a changé | oui | oui |
| `push` sur `main` touchant `site/`, `src/` ou `data/` | `--offline` (sans IGDB ni secrets) | **jamais** | oui, avec le `data.json` ainsi généré | non |

Le build complet commite aussi `data/discovered.json`, `data/prices.scraped.jsonl`, `data/games.discovered.yaml`, `data/discovery.cache.json` et `data/coverage.jsonl` ; le job est borné à 90 minutes (`timeout-minutes`).

Sur un push, le site est donc redéployé avec les prix et le code à jour, mais les champs IGDB viennent du `data.json` versionné. Ce `data.json` régénéré n'existe que dans l'artefact déployé : le dépôt n'est modifié que par le build planifié ou manuel. Le build `--offline` reprend aussi le `generated_at` du `data.json` versionné : un push ne rajeunit donc pas la date « Catalogue mis à jour le » et ne masque pas la bannière d'ancienneté, qui reflètent toujours le dernier build complet. Seul `offer.stale` est recalculé avec l'heure courante, si bien qu'un relevé peut passer en « Prix à vérifier » après un push.

Deux garde-fous vérifient qu'un push ne produit aucun commit du bot :

- `tests/test_workflows.py` évalue les conditions `if:` de `update.yml` pour chaque événement. Il vérifie que, sur un push, aucune étape exécutée ne contient `git commit` ou `git push`, que le seul build lancé est `--offline` sans secret, et que `freshness` ne tourne pas.
- Dans le workflow, l'étape « Vérifie qu'un push ne produit aucun commit » échoue si `HEAD` diffère du commit poussé.

Si la validation échoue, rien n'est commité ni déployé.

Deux seuils, volontairement distincts :

| Constante | Valeur | Où | Effet |
|---|---|---|---|
| `STALE_ISSUE_DAYS` | **8 jours** | `env` de `.github/workflows/update.yml` | ouvre une issue « Données obsolètes » (label `stale-data`, une seule à la fois) |
| `STALE_BANNER_DAYS` | **14 jours** | en tête de `site/app.js` | affiche une bannière d'alerte sous l'en-tête du site |

Le job d'alerte tourne même quand le build échoue (sur `schedule` et `workflow_dispatch` uniquement). Il ne peut pas, en revanche, détecter un cron désactivé par GitHub (après 60 jours sans activité sur le dépôt) : le commit hebdomadaire de `data.json` maintient normalement le dépôt actif, et la bannière du site reste le garde-fou indépendant d'Actions.

### Configuration du dépôt GitHub

1. Secrets `IGDB_CLIENT_ID` et `IGDB_CLIENT_SECRET` (Settings > Secrets and variables > Actions).
1. Facultatif : Settings > General > Pull Requests > **Automatically delete head branches** (les branches des PR fusionnées sont supprimées). L'auto-merge Dependabot (`dependabot-auto-merge.yml`, mises à jour mineures et correctives seulement) n'a besoin d'aucun réglage : il attend lui-même que le workflow CI soit vert sur le commit de la PR, puis fusionne (`--match-head-commit`).
1. Source GitHub Pages sur « GitHub Actions » :

   ```sh
   gh api -X POST repos/Mvth1s/hors-pc/pages -f build_type=workflow
   # si Pages est déjà activé avec une autre source :
   gh api -X PUT repos/Mvth1s/hors-pc/pages -f build_type=workflow
   ```

## SEO et rendu statique

Le build (complet ou `--offline`) écrit le catalogue en HTML : le site est **entièrement lisible sans JavaScript** ; `app.js` ne gère plus que les filtres, les tris et la bannière d'ancienneté sur les fiches déjà présentes, et plus aucune page ne charge `data.json`.

- `index.html` reste le gabarit : le build ne remplace que les zones `<!--horspc:head-->`, `updated`, `count` et `grid`. Les pages racine reçoivent leur zone `head` et la date du catalogue dans le pied de page.
- Carte : un badge par console ; prix = meilleure offre toutes éditions, avec « Sur PS5 » si le jeu a plusieurs éditions. Avec un filtre console actif, le prix affiché et le tri suivent la meilleure offre des éditions de cette console (filtre Switch 2 = éditions `switch` et `switch2`) : les blocs par filtre sont rendus au build (`data-views`), `app.js` ne fait que les afficher. Format court sur les cartes (« Code dans la boîte »).
- Page de jeu : « Offre retenue » (meilleure offre), puis tableau « Prix par édition » (console, prix, format, marchand, date, lien) ; JSON-LD `AggregateOffer` (lowPrice, highPrice, offerCount) si plusieurs éditions ont une offre à jour, `Offer` sinon.
- **Historique des prix** sur la page de jeu (à partir de 2 relevés) : courbe SVG générée au build (aucun JavaScript, aucune bibliothèque), résumé (plus bas, plus haut, dernier relevé) en `aria-label` et en légende, et tableau des relevés dans un `<details>`.
- Badge **« Plus bas historique »** (carte et page) : offre retenue à jour, physique, relevée au dernier jour de l'historique et strictement sous tous les relevés précédents (un prix stable n'en est pas un), avec au moins 4 jours de relevés (`HISTORIC_LOW_MIN_DAYS`).
- Flux RSS **`site/baisses.xml`** (déclaré par `<link rel="alternate">` sur l'accueil) : une entrée par jeu dont le dernier relevé est plus bas que le précédent, relevé de moins de 14 jours et offre à jour ; `guid` stable (slug et date), régénéré à chaque build.
- Une page par jeu : `site/jeux/<slug>/index.html` (titre, plateformes, date, statut PC, offre retenue et date de relevé, jaquette, lien vers le catalogue), construite sur le gabarit des pages légales. Les pages des jeux retirés sont supprimées.
- Page de jeu enrichie au build complet depuis IGDB : studio(s) et éditeur(s) (`involved_companies`), résumé (`description_fr` de `games.yaml` s'il est renseigné ; sinon `summary_fr`, traduction automatique du résumé IGDB, avec la mention « Résumé IGDB traduit automatiquement (Argos Translate) » ; à défaut `summary` en anglais avec la mention « Résumé IGDB (en anglais) », voir [Traduction des résumés](#traduction-des-résumés)), jusqu'à 4 captures officielles (`t_screenshot_big`, WebP dans `site/screens/<slug>/<image_id>.webp`, retéléchargées seulement si l'`image_id` change, réutilisées hors ligne) et la bande-annonce (première vidéo IGDB dont le nom contient « trailer »). La bande-annonce est une façade (image + bouton, `game.js`) : l'iframe `youtube-nocookie.com` n'est créée qu'au clic, aucune requête vers YouTube avant (test Playwright). `data.json` passe en `schema_version` 4 (`developers`, `publishers`, `summary`, `summary_source`, `screenshots`, `trailer_youtube_id`).
- Cartes du catalogue entièrement cliquables (lien du titre étendu à toute la carte, « Voir l'offre » reste au-dessus), légère élévation au survol et au focus, désactivée avec `prefers-reduced-motion`.
- Sur chaque page : `<link rel="canonical">` absolu, meta description, Open Graph et Twitter card (jaquette, ou `site/og-image.png` en 1200 × 630, générée par `uv run python scripts/og_image.py` avec les polices et les tokens de `style.css`), `lang="fr"`, un seul `h1`. Un test vérifie que tout fichier local référencé par une page (src, href, `og:image`, `twitter:image`, polices de `style.css`) existe.
- JSON-LD : `WebSite`, `Person` et `ItemList` sur l'accueil ; `VideoGame` sur chaque page de jeu, avec une `Offer` (prix, EUR, `priceValidUntil` = date du relevé + 30 jours, `InStock`, `NewCondition`) seulement si l'offre n'est pas `stale` : au-delà de 30 jours, le prix n'est plus garanti et n'est plus publié. Le stock n'est pas suivi : `InStock` signifie « offre disponible au moment du relevé ».
- `site/sitemap.xml` : accueil, pages racine et pages de jeux. `lastmod` réel : date du catalogue pour l'accueil, date « Dernière mise à jour » affichée pour les pages statiques, et pour une page de jeu la date du build où son contenu (`<main>`) a changé pour la dernière fois.
- Vérification Google Search Console : balise `google-site-verification` dans le `<head>` d'`index.html` uniquement (un test garantit qu'elle ne disparaît pas).

**Pas de `robots.txt` dans `site/`.** Les robots ne lisent `robots.txt` qu'à la racine du domaine (`https://mvth1s.github.io/robots.txt`), jamais dans un sous-chemin comme `/hors-pc/`. Deux options pour en avoir un :

1. **Domaine personnel** : configurer un domaine pour GitHub Pages ; le site est alors servi à la racine, `site/robots.txt` y serait lu (avec `Sitemap: https://<domaine>/sitemap.xml`). Les URL absolues (`SITE_URL` dans `src/horspc/render.py`) sont à mettre à jour.
2. **Dépôt `Mvth1s.github.io`** : il sert la racine `https://mvth1s.github.io/` ; y placer un `robots.txt` contenant `Sitemap: https://mvth1s.github.io/hors-pc/sitemap.xml`.

En attendant, déclarer `https://mvth1s.github.io/hors-pc/sitemap.xml` directement dans Search Console.

## Mesure d'audience (GA4, conforme CNIL)

`site/consent.js`, chargé sur toutes les pages, gère Google Analytics 4 (`G-TMFL6HQ430`) **sans le snippet standard de Google** :

- Aucun script ni requête Google avant un clic sur « Accepter » (pas de Consent Mode) : `gtag.js` est alors injecté dynamiquement, puis `gtag('config', …)` avec `allow_google_signals: false`, `allow_ad_personalization_signals: false` et des cookies `_ga` limités à 13 mois.
- Bandeau à la première visite : finalité, destinataire (Google, transferts hors UE), boutons « Refuser » et « Accepter » identiques, aucune case pré-cochée ; fermer (× ou Échap) vaut refus.
- Choix stocké en `localStorage` (`horspc-consent`, avec sa date), redemandé au bout de 6 mois.
- Lien « Gérer les cookies » (pied de page, FAQ, confidentialité) : rouvre le bandeau ; un retrait supprime les cookies `_ga*` et recharge la page sans GA.
- `tests/test_consent.py` (Playwright, Chromium headless, requêtes Google simulées) : aucune requête externe avant consentement ni après refus sur toutes les pages, `gtag.js` chargé après acceptation et aucun autre domaine, boutons de même taille, nouvelle demande après 6 mois, retrait. En local : `uv run playwright install --only-shell chromium` une fois.

## Notifications Discord

Tout passe par GitHub Actions et le secret `DISCORD_WEBHOOK_URL` (plus de webhook GitHub → Discord, qui s'affichait sous le nom « GitHub »). Aucun champ `username` n'est envoyé : c'est le nom du webhook configuré côté Discord qui apparaît. Si le secret est absent, rien n'est envoyé.

- **Activité du dépôt** (`.github/workflows/discord.yml`) : issues ouvertes, fermées ou rouvertes, nouveaux commentaires, PR ouvertes, fermées, fusionnées ou rouvertes (`pull_request`), versions publiées. Message en embed : type d'événement, numéro et titre, auteur, lien, extrait du corps ; couleur selon l'action (vert ouverture, rouge fermeture, orange réouverture, violet fusion). Les issues et commentaires créés par `github-actions[bot]` (alerte de fraîcheur) sont ignorés. Les PR de forks, sans accès au secret, ne sont pas notifiées ; celles de Dependabot le sont si `DISCORD_WEBHOOK_URL` est aussi enregistré dans Settings › Secrets and variables › Dependabot.
- **Échec du build planifié ou manuel** : le job `notify` d'`update.yml` (`if: failure()`, événements `schedule` et `workflow_dispatch`) poste le nom du workflow, l'événement et le lien du run. Un échec sur un simple push n'envoie rien : la CI le signale déjà sur le commit. Pour tester cette alerte : Actions › Mise à jour › Run workflow, en cochant `test_notification` ; la première étape du build échoue alors volontairement, avant tout build, commit et déploiement.
- **Relevé des prix incomplet** : après le build complet, l'étape « Alerte Discord si une source est bloquée ou cassée » lit le bilan du relevé (`horspc scrape-report`) et poste un message si une source a été bloquée (401, 403, 429, page de défi) ou si une fiche n'a plus de JSON-LD exploitable. Cette étape ne fait jamais échouer le build (`continue-on-error`, envoi en échec simplement signalé) : les autres sources et le site sont mis à jour normalement. Le même bilan est écrit dans le résumé du run.
- **Couverture des prix en baisse** : le job `coverage` d'`update.yml` (voir [Prix : relevé automatique](#prix--relevé-automatique)) poste la liste des marchands en baisse et le lien du run.
- **Audit mensuel des sources** ([`sources-audit.yml`](.github/workflows/sources-audit.yml), le 1er du mois ou à la demande) : `uv run python -m horspc sources-audit` contrôle, depuis les IP de GitHub, robots.txt, TDMRep, blocages, empreinte des clauses des CGU et JSON-LD des sources actives pour chaque enseigne de [`data/sources.audit.yaml`](data/sources.audit.yaml). L'état de référence `data/sources.audit.json` est commité par le bot ; un changement ouvre l'issue « Audit des sources : changements à relire » (label `sources-audit`, une seule ouverte) et envoie un message Discord, sinon un résumé va dans le résumé du run. Aucune source n'est activée ni désactivée automatiquement. Détails et contacts officiels pour une demande d'autorisation : [`docs/sources.md`](docs/sources.md#audit-mensuel).

Sécurité de `discord.yml` : `permissions: {}`, aucun checkout (le code d'une PR n'est jamais récupéré), déclencheur `pull_request` (GitHub bloque `pull_request_target` par défaut sur les dépôts publics et ne donne pas le secret aux forks), aucune expression `${{ github.event.* }}` dans les scripts (l'événement est lu par `jq` dans `$GITHUB_EVENT_PATH` et le JSON construit par `jq`), `allowed_mentions: {parse: []}`, titres tronqués à 256 caractères et extraits à 300. `tests/test_workflows.py` vérifie ces règles et le contenu des embeds.

## Pages légales

`site/faq.html` (questions en `<details>`, JSON-LD `FAQPage`), `site/mentions-legales.html`, `site/confidentialite.html` et `site/methodologie.html` sont statiques et liées depuis le pied de page de toutes les pages. `tests/test_site.py` vérifie qu'aucune page ne charge de ressource externe, que le pied de page lie les trois pages et qu'elles sont datées. **TODO bloquant** : `test_adresse_de_contact_renseignee` échoue tant que l'adresse de contact de l'éditeur n'est pas renseignée dans `mentions-legales.html`.

## Crédits

- Dates de sortie, statut PC et jaquettes : [IGDB.com](https://www.igdb.com), attribution dans le pied de page commun de chaque page (« Données de jeux et jaquettes via IGDB.com »), ainsi que dans les mentions légales, la FAQ et les pages de jeu (résumé IGDB). Les jaquettes et noms de jeux appartiennent à leurs éditeurs respectifs ; une demande de retrait peut être faite via une issue GitHub (lien dans le pied de page).
- Titres français : libellés [Wikidata](https://www.wikidata.org) (domaine public, CC0), trouvés via les liens Wikipédia d'IGDB.
- Traduction des résumés : modèle [Argos Translate](https://github.com/argosopentech/argos-translate) `translate-en_fr` (OpenNMT CTranslate2, SentencePiece), exécuté hors ligne.
- Polices auto-hébergées (aucun appel à Google Fonts) : Bricolage Grotesque et IBM Plex Sans, sous licence SIL Open Font License 1.1 (`site/fonts/OFL-*.txt`).
- HorsPC n'est affilié à aucun constructeur, éditeur ni marchand.
- Licence : [MIT](LICENSE) pour le code et la documentation ; jaquettes, captures (`site/covers/`, `site/screens/`), noms de jeux, marques et données IGDB en sont exclus (voir [`NOTICE`](NOTICE)).
