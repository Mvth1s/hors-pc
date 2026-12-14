"""Traduction hors ligne des résumés IGDB (anglais → français), modèle Argos Translate.

Aucun service distant : le modèle `translate-en_fr` d'Argos Translate (OpenNMT CTranslate2 +
SentencePiece, licence CC0 côté modèle Argos) tourne sur le runner. La bibliothèque
`argostranslate` n'est pas utilisée : elle tire PyTorch et CUDA (plusieurs Go) pour la seule
découpe en phrases ; on lit directement le modèle avec `ctranslate2` et `sentencepiece` (groupe
de dépendances `traduction`, installé par update.yml seulement).

Chaque traduction est mise en cache dans data/translations.fr.json, indexée par l'empreinte du
texte anglais : un résumé inchangé n'est jamais retraduit, et un build sans le modèle (push,
--offline, poste local) reprend les traductions du cache. Un résumé sans traduction reste en
anglais, avec la mention existante.
"""

import hashlib
import json
import logging
import os
import re
from pathlib import Path
from typing import Protocol

log = logging.getLogger(__name__)

MODEL_ENV = "HORSPC_ARGOS_MODEL"  # dossier dézippé de translate-en_fr-1_9.argosmodel
MODEL_ID = "argos-translate-en_fr-1.9"
# Fin de phrase suivie d'un début de phrase (majuscule, chiffre, guillemet, parenthèse).
SENTENCE_END = re.compile(r"(?:(?<=[.!?…])|(?<=[.!?…][”\"»)]))\s+(?=[\"“«(\[A-Z0-9À-Ý])")


class Translator(Protocol):
    def translate(self, sentences: list[str]) -> list[str]: ...


def key(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


def split_sentences(paragraph: str) -> list[str]:
    return [s for s in SENTENCE_END.split(paragraph.strip()) if s]


def translate_text(text: str, translator: Translator) -> str:
    """Paragraphes conservés (lignes vides), phrase par phrase."""
    paragraphs = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    out = []
    for paragraph in paragraphs:
        sentences = split_sentences(" ".join(paragraph.split()))
        out.append(" ".join(translator.translate(sentences)))
    return "\n\n".join(out)


class ArgosTranslator:
    """Modèle Argos lu avec ctranslate2 (CPU, int8) et sentencepiece."""

    def __init__(self, model_dir: Path) -> None:
        import ctranslate2
        import sentencepiece

        self._sp = sentencepiece.SentencePieceProcessor(
            model_file=str(model_dir / "sentencepiece.model")
        )
        self._model = ctranslate2.Translator(
            str(model_dir / "model"), device="cpu", compute_type="int8"
        )

    def translate(self, sentences: list[str]) -> list[str]:
        tokens = [self._sp.encode(s, out_type=str) for s in sentences]
        results = self._model.translate_batch(tokens, beam_size=4, max_decoding_length=256)
        # Même détokenisation qu'Argos : pièces jointes, « ▁ » remplacé par une espace.
        return ["".join(r.hypotheses[0]).replace("▁", " ").strip() for r in results if r.hypotheses]


def load_translator() -> Translator | None:
    """Traducteur si le modèle (variable HORSPC_ARGOS_MODEL) et les dépendances sont là."""
    path = os.environ.get(MODEL_ENV)
    if not path:
        return None
    model_dir = Path(path)
    if not (model_dir / "model" / "model.bin").exists():
        log.warning("%s=%s : modèle Argos introuvable, résumés non traduits", MODEL_ENV, path)
        return None
    try:
        return ArgosTranslator(model_dir)
    except ImportError as exc:
        log.warning("Traduction indisponible (%s) : uv sync --group traduction", exc)
        return None


class Cache:
    """data/translations.fr.json : empreinte du texte anglais → traduction et modèle."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.entries: dict[str, dict[str, str]] = {}
        if path is not None and path.exists():
            self.entries = json.loads(path.read_text(encoding="utf-8"))
        self.used: set[str] = set()
        self.added = 0

    def get(self, text: str) -> str | None:
        entry = self.entries.get(key(text))
        if entry is None:
            return None
        self.used.add(key(text))
        return entry["fr"]

    def put(self, text: str, french: str) -> None:
        self.entries[key(text)] = {"fr": french, "model": MODEL_ID}
        self.used.add(key(text))
        self.added += 1

    def write(self) -> None:
        """Écrit le cache, sans les traductions de résumés qui ne sont plus au catalogue."""
        if self.path is None:
            return
        kept = {k: v for k, v in sorted(self.entries.items()) if k in self.used}
        text = json.dumps(kept, ensure_ascii=False, indent=2, sort_keys=True)
        self.path.write_text(text + "\n", encoding="utf-8")


def french_summaries(
    summaries: dict[str, str], cache: Cache, translator: Translator | None
) -> dict[str, str]:
    """Par slug : résumé français (cache, sinon traduit si le modèle est là)."""
    out: dict[str, str] = {}
    for slug, text in summaries.items():
        french = cache.get(text)
        if french is None and translator is not None:
            try:
                french = translate_text(text, translator)
            except Exception as exc:  # modèle natif : une erreur ne doit pas casser le build
                log.warning("Traduction impossible pour %s : %s", slug, exc)
                continue
            if french:
                cache.put(text, french)
        if french:
            out[slug] = french
    if cache.added:
        log.info("Traduction : %d nouveaux résumés traduits (%s)", cache.added, MODEL_ID)
    return out
