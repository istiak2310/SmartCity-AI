# Smart City AI implementation notes

## Architecture

The FastAPI modular monolith separates authentication, reporting, workflow, notifications, AI, jobs, analytics and the assistant. Next.js components provide the corresponding role-specific views. SQLAlchemy handles transactional access to PostgreSQL, and Alembic uses additive migrations. The worker claims pending jobs using row locks with SKIP LOCKED. Notifications are written inside the report mutation transaction and delivered through authenticated WebSockets, with periodic HTTP refresh as a fallback.

PostgreSQL is adequate for the current bounded geographic and semantic search workload. Geographic queries use latitude and longitude, distance checks and grid aggregation. Document vectors are stored as binary float32 embeddings, with semantic scoring in the application. PostGIS, pgvector, Redis and Celery remain options for larger workloads when performance measurements justify them.

## AI models and evaluation

| Capability | Implementation | Evaluation and limitations |
| --- | --- | --- |
| Report text classification | Civic text Naive Bayes, trained on 50 synthetic examples | Held-out examples for five categories and abstention checks. Field accuracy remains unmeasured. |
| Image classification | Pinned quantized CLIP, six prompts, 0.50 score threshold | CPU inference smoke checks. Representative labeled civic photos are needed for precision, recall and abstention evaluation. |
| Duplicate and retrieval embeddings | Pinned quantized MiniLM | Integration fixtures include similar and dissimilar reports, distant and unrelated reports, and permission boundaries. Field precision and recall remain unmeasured. |
| Summary and priority | Extractive summary and explainable priority rules | Regression assertions and administrator review. Priority rules require operational validation. |
| Document assistant | Pinned SmolLM2 instruction model, scoped semantic retrieval and verbatim answer validation | Tests cover authorized document retrieval, source grounding and cross-role isolation. Structured data answers use fixed query paths. |
| Forecasts | Weekly moving mean/last-day volume, median resolution duration, recent grid-cell counts | Temporal holdout errors for volume, duration and geographic grid counts. Forecasts require sufficient historical observations and should be evaluated on representative city history. |

All model scores are relative estimates. Administrators explicitly approve official triage decisions. Data retrieval is constrained by account role and ownership before any document text reaches the local language model.

Models are downloaded during setup and cached locally. Sources are [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2), [CLIP ONNX](https://huggingface.co/Xenova/clip-vit-base-patch32), and [SmolLM2](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct).

For field evaluation, collect consented labeled reports and photos across all categories, time periods and lighting conditions. Keep the evaluation data separate from training and prompt tuning. Record per-category precision, recall, abstention rate and duplicate false-positive rate. Use chronological holdouts for forecasting. Record results before changing thresholds.

To evaluate image classification, create a CSV manifest with `image,category` columns. Image paths are relative to the manifest location. Run `python -m app.evaluate_vision path/to/manifest.csv` from the backend after installing the models. The evaluator reports coverage, confusion counts, per-category precision and recall, and accuracy with abstention accepted for the Other category.

## Deployment verification

The local application uses PostgreSQL, FastAPI, Next.js and a worker. The integration suite runs against an isolated database, checks migration parity and rolls back fixture changes. A local database archive was restored into a separate PostgreSQL instance and upgraded to the application schema, recovering the existing reports. The Docker configurations and GitHub Actions workflow provide an infrastructure baseline. A staging deployment requires an authorized hosting environment.
