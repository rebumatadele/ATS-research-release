"""
Download the external corpora the NER trainer depends on.

Fetches
-------
- ANEC v2 (Amharic NER corpus, Apache-2.0) — Jibril & Tantug 2023
  https://github.com/Ebrahimc/ANEC-An-Amharic-Named-Entity-Corpus-
  -> data/raw/anec_v2/amharic_ner_corpus.txt   (CoNLL: token<TAB>tag, blank line between sentences)
- FastText crawl vectors cc.am.300.bin / cc.en.300.bin (CC-BY-SA 3.0)
  https://fasttext.cc/docs/en/crawl-vectors.html
  -> embeddings/cc.{am,en}.300.bin

Usage
-----
    python -m scripts.dataset.download_external [--skip-embeddings]
"""

from __future__ import annotations

import argparse
import gzip
import logging
import shutil
import urllib.request
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]

ANEC_BASE = "https://raw.githubusercontent.com/Ebrahimc/ANEC-An-Amharic-Named-Entity-Corpus-/main"
ANEC_FILES = {
    "amharic_ner_corpus.txt": f"{ANEC_BASE}/Amharic%20NER%20Corpus.txt",
    "LICENSE": f"{ANEC_BASE}/LICENSE",
}
FASTTEXT_BASE = "https://dl.fbaipublicfiles.com/fasttext/vectors-crawl"
FASTTEXT_LANGS = ("am", "en")


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        log.info("Exists, skipping: %s", dest)
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    log.info("Downloading %s -> %s", url, dest)
    tmp = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)  # noqa: S310 — fixed https hosts above
    tmp.rename(dest)


def gunzip(src: Path, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        log.info("Exists, skipping: %s", dest)
        return
    log.info("Decompressing %s -> %s", src, dest)
    with gzip.open(src, "rb") as f_in, open(dest, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out, length=1 << 24)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download ANEC v2 + FastText embeddings.")
    parser.add_argument("--skip-embeddings", action="store_true",
                        help="Only fetch ANEC (embeddings are ~11 GB uncompressed).")
    args = parser.parse_args()

    anec_dir = REPO_ROOT / "data" / "raw" / "anec_v2"
    for name, url in ANEC_FILES.items():
        download(url, anec_dir / name)

    if not args.skip_embeddings:
        emb_dir = REPO_ROOT / "embeddings"
        for lang in FASTTEXT_LANGS:
            gz = emb_dir / f"cc.{lang}.300.bin.gz"
            download(f"{FASTTEXT_BASE}/cc.{lang}.300.bin.gz", gz)
            gunzip(gz, emb_dir / f"cc.{lang}.300.bin")

    log.info("Done.")


if __name__ == "__main__":
    main()
