from pathlib import Path

import pytest

from horspc import translate


class Fake:
    """Traducteur de test : préfixe chaque phrase, compte les appels."""

    def __init__(self) -> None:
        self.calls = 0

    def translate(self, sentences: list[str]) -> list[str]:
        self.calls += 1
        return [f"FR({s})" for s in sentences]


class Broken:
    def translate(self, sentences: list[str]) -> list[str]:
        raise RuntimeError("modèle corrompu")


def test_decoupe_en_phrases_et_paragraphes() -> None:
    text = "Astro is back. Join the crew!\n\nA new adventure… “Small is mighty.” 300 years later."
    assert translate.translate_text(text, Fake()) == (
        "FR(Astro is back.) FR(Join the crew!)\n\n"
        "FR(A new adventure…) FR(“Small is mighty.”) FR(300 years later.)"
    )


def test_abreviation_sans_majuscule_ne_coupe_pas() -> None:
    assert translate.split_sentences("It costs approx. ten coins.") == [
        "It costs approx. ten coins."
    ]


def test_cache_evite_une_seconde_traduction(tmp_path: Path) -> None:
    path = tmp_path / "translations.fr.json"
    fake = Fake()
    cache = translate.Cache(path)
    assert translate.french_summaries({"astro": "Hello."}, cache, fake) == {"astro": "FR(Hello.)"}
    cache.write()
    again = translate.Cache(path)
    assert translate.french_summaries({"astro": "Hello."}, again, fake) == {"astro": "FR(Hello.)"}
    assert fake.calls == 1


def test_sans_modele_seul_le_cache_sert(tmp_path: Path) -> None:
    cache = translate.Cache(tmp_path / "absent.json")
    assert translate.french_summaries({"astro": "Hello."}, cache, None) == {}


def test_ecriture_elague_les_resumes_disparus(tmp_path: Path) -> None:
    path = tmp_path / "t.json"
    cache = translate.Cache(path)
    translate.french_summaries({"a": "One.", "b": "Two."}, cache, Fake())
    cache.write()
    cache = translate.Cache(path)
    translate.french_summaries({"a": "One."}, cache, Fake())
    cache.write()
    assert list(translate.Cache(path).entries) == [translate.key("One.")]


def test_erreur_du_modele_n_arrete_pas_le_build(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    cache = translate.Cache(tmp_path / "t.json")
    assert translate.french_summaries({"a": "One."}, cache, Broken()) == {}
    assert "Traduction impossible pour a" in caplog.text


def test_variable_sans_modele(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(translate.MODEL_ENV, str(tmp_path))
    assert translate.load_translator() is None
    monkeypatch.delenv(translate.MODEL_ENV)
    assert translate.load_translator() is None


@pytest.mark.skipif(not translate.load_translator(), reason="modèle Argos absent")
def test_modele_reel() -> None:
    translator = translate.load_translator()
    assert translator is not None
    french = translate.translate_text("The game takes place on an island.", translator)
    assert "jeu" in french.lower() and "▁" not in french
