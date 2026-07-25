# Pipeline Module — End-to-end Orchestrator

I wire all components together in `end_to_end.py`. The single entry point is `ATSPipeline.match(resume_text, job, candidate_id, job_id, language)` which returns a `PipelineResult` dataclass containing the blended score, sub-scores, missing skills, bilingual explanation, SHAP top features, fairness flags and per-stage timings.

## Files

| File | Purpose |
|------|---------|
| `end_to_end.py` | `ATSPipeline` class + CLI entry point |

## Run a single match

```bash
# run by file path — the ai-pipeline directory name cannot be a module path
python services/ai-pipeline/pipeline/end_to_end.py \
    --resume ./examples/resume.am.txt \
    --job    ./examples/job.en.json \
    --output ./out/match.json
```

## Result schema

See `PipelineResult` in `end_to_end.py` for the canonical schema. The HTTP wrapper that exposes `POST /api/v1/match` lives in `services/resume-api/main.py` (see thesis architecture chapter).

## Status

`build_default_pipeline()` currently wires `_StubGNN` (plain skill overlap)
in place of the R-GCN, and requires the NER checkpoint, QLoRA adapter, and
ranker artifacts to exist — only the NER checkpoint is being produced so far.
The scored path is not yet stub-free; see the project status table in the
root `README.md`.
