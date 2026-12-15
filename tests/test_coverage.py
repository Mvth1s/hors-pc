from datetime import date

from horspc import coverage
from horspc.__main__ import main

TODAY = date(2026, 12, 7)


def discovered(**sources: int) -> dict:
    """Cache de découverte avec, par marchand, autant d'éditions suivies que demandé."""
    games = {}
    for source, n in sources.items():
        for i in range(n):
            games.setdefault(f"jeu-{i}", {"switch": {"eans": [], "sources": {}, "checked": {}}})
            games[f"jeu-{i}"]["switch"]["sources"][source] = f"https://example.test/{source}/{i}"
    return {"schema": 2, "games": games}


def events(source: str, ok: int = 0, rejected: int = 0, motif: str = "indisponible") -> list:
    return [{"source": source, "kind": "ok", "url": "u", "detail": "1 €", "motif": "1 €"}] * ok + [
        {"source": source, "kind": "rejected", "url": "u", "detail": motif, "motif": motif}
    ] * rejected


def line(day: str, **ok: int) -> dict:
    snap = coverage.snapshot(
        [e for source, n in ok.items() for e in events(source, n)],
        {},
        discovered(**{s: max(n, 1) for s, n in ok.items()}),
        date.fromisoformat(day),
    )
    return snap


def test_snapshot_compte_par_marchand():
    cache = discovered(leclerc=3, pixmania=2)
    cache["games"]["jeu-0"]["switch"]["out_of_stock"] = {"leclerc": TODAY.isoformat()}
    cache["games"]["jeu-1"]["switch"]["out_of_stock"] = {"leclerc": "2026-11-30"}
    snap = coverage.snapshot(
        events("leclerc", ok=2, rejected=1) + events("pixmania", rejected=2, motif="vendeur"),
        {"pixmania": "HTTP 429"},
        cache,
        TODAY,
    )
    assert snap["date"] == "2026-12-07"
    leclerc = snap["merchants"]["leclerc"]
    assert (leclerc["tracked"], leclerc["ok"], leclerc["rejected"]) == (3, 2, 1)
    assert leclerc["out_of_stock"] == 1  # seule la rupture constatée ce jour compte
    assert snap["merchants"]["pixmania"]["blocked"] == "HTTP 429"
    assert snap["merchants"]["pixmania"]["motifs"] == {"vendeur": 2}


def test_baisse_franche_alerte():
    alerts = coverage.compare(line("2026-11-30", pixmania=44), line("2026-12-07", pixmania=20))
    assert len(alerts) == 1
    assert "20 prix relevés contre 44" in alerts[0].message
    assert "30/11/2026" in alerts[0].message
    assert "-55 %" in alerts[0].message


def test_baisse_legere_ou_petite_base_sans_alerte():
    assert not coverage.compare(line("2026-11-30", leclerc=71), line("2026-12-07", leclerc=60))
    assert not coverage.compare(line("2026-11-30", leclerc=5), line("2026-12-07", leclerc=1))


def test_source_bloquee_alerte():
    snap = coverage.snapshot([], {"pixmania": "HTTP 403"}, discovered(pixmania=2), TODAY)
    assert "bloquée" in coverage.compare(None, snap)[0].message


def test_append_remplace_le_meme_jour(tmp_path):
    path = tmp_path / "coverage.jsonl"
    coverage.append(path, line("2026-11-30", leclerc=10))
    coverage.append(path, line("2026-12-07", leclerc=10))
    coverage.append(path, line("2026-12-07", leclerc=12))
    runs = coverage.load(path)
    assert [r["date"] for r in runs] == ["2026-11-30", "2026-12-07"]
    assert runs[-1]["merchants"]["leclerc"]["ok"] == 12


def test_markdown_tableau_et_alertes():
    prev, cur = line("2026-11-30", pixmania=115), line("2026-12-07", pixmania=20)
    text = coverage.markdown(cur, prev, coverage.compare(prev, cur))
    assert "| Pixmania | 20 | 20 | 115 |" in text
    assert "### Alertes" in text


def test_cli_ecrit_les_alertes(tmp_path, capsys):
    path = tmp_path / "coverage.jsonl"
    coverage.append(path, line("2026-11-30", pixmania=115))
    coverage.append(path, line("2026-12-07", pixmania=20))
    alerts = tmp_path / "alerts.txt"
    args = ["coverage", "--path", str(path), "--alerts", str(alerts), "--run-url", "https://run"]
    assert main(args) == 0
    assert "Couverture du relevé" in capsys.readouterr().out
    assert alerts.read_text().endswith("https://run")


def test_cli_sans_alerte_n_ecrit_rien(tmp_path):
    path = tmp_path / "coverage.jsonl"
    coverage.append(path, line("2026-11-30", leclerc=70))
    coverage.append(path, line("2026-12-07", leclerc=71))
    alerts = tmp_path / "alerts.txt"
    assert main(["coverage", "--path", str(path), "--alerts", str(alerts)]) == 0
    assert not alerts.exists()


def test_cli_sans_historique(tmp_path, capsys):
    assert main(["coverage", "--path", str(tmp_path / "absent.jsonl")]) == 0
    assert "Pas encore" in capsys.readouterr().out


def test_source_desactivee_sans_alerte() -> None:
    """Fiches encore dans le cache, mais aucun événement : source non relevée (désactivée)."""
    snap = coverage.snapshot([], {}, discovered(boulanger=9), TODAY)
    assert snap["merchants"]["boulanger"]["tracked"] == 9
    assert coverage.compare(None, snap) == []


def test_releve_sans_aucun_prix_alerte() -> None:
    snap = coverage.snapshot(events("pixmania", rejected=3), {}, discovered(pixmania=3), TODAY)
    assert "aucun prix relevé" in coverage.compare(None, snap)[0].message
