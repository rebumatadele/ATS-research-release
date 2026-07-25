"""Fetch public, human-annotated résumé resources with provenance checks.

The resources are deliberately separated by what their labels mean:

* Mehyaar Annotated NER PDF Resumes: English IT-skill character spans.
* CareerCorpus: two expert continuous fit scores for each résumé's assigned
  occupational category.

Neither source supplies Amharic CV spans, candidate-job pairs, interview
outcomes, or a language-group fairness ground truth.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import requests


REPO = Path(__file__).resolve().parents[2]
CAREERCORPUS_API = "https://data.mendeley.com/public-api/datasets/wzzwn37gmd"
CAREERCORPUS_SHA256 = "97b1fa6cca1232912dd3f7bc312d71a2478249787168fd41dfbf6c1da90479d3"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download_mehyaar(root: Path) -> Path:
    from huggingface_hub import snapshot_download

    target = root / "mehyaar"
    snapshot_download(
        repo_id="Mehyaar/Annotated_NER_PDF_Resumes",
        repo_type="dataset",
        allow_patterns=["README.md", "ResumesJsonAnnotated.zip"],
        local_dir=target,
    )
    archive = target / "ResumesJsonAnnotated.zip"
    if not archive.exists():
        raise RuntimeError("Mehyaar download completed without the annotated JSON archive")
    return archive


def download_careercorpus(root: Path) -> Path:
    target = root / "careercorpus"
    target.mkdir(parents=True, exist_ok=True)
    response = requests.get(CAREERCORPUS_API, timeout=30)
    response.raise_for_status()
    files = response.json().get("files", [])
    source = next((item for item in files if item.get("filename") == "CareerCorpus.xlsx"), None)
    if not source:
        raise RuntimeError("CareerCorpus API did not expose CareerCorpus.xlsx")
    url = source["content_details"]["download_url"]
    output = target / "CareerCorpus.xlsx"
    with requests.get(url, timeout=60, stream=True) as download:
        download.raise_for_status()
        with output.open("wb") as handle:
            for block in download.iter_content(chunk_size=1 << 20):
                if block:
                    handle.write(block)
    observed = sha256(output)
    if observed != CAREERCORPUS_SHA256:
        output.unlink(missing_ok=True)
        raise RuntimeError(f"CareerCorpus SHA-256 mismatch: expected {CAREERCORPUS_SHA256}, got {observed}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=("all", "mehyaar", "careercorpus"), default="all")
    parser.add_argument("--output", type=Path, default=REPO / "data" / "external")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.source in {"all", "mehyaar"}:
        print(f"Mehyaar: {download_mehyaar(args.output)}")
    if args.source in {"all", "careercorpus"}:
        print(f"CareerCorpus: {download_careercorpus(args.output)}")


if __name__ == "__main__":
    main()
