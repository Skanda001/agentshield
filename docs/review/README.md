# AgentShield final review

[Project report](AgentShield-report.docx) · [Research paper](AgentShield-paper.docx) · [Presentation](AgentShield-review.pptx) · [Demo results](../../frontend/src/trace.json) · [Detector metrics](../../frontend/src/evaluation.json)

Download [the offline replay](AgentShield-demo.html) and open the saved HTML file in a browser to inspect the recorded outcomes without credentials.

## Running the demonstration

Use a disposable local PostgreSQL instance and Redis. The default development Compose file starts them on 5433 and 6379. The commands below assume Bash, Python 3.12 and Node 24. Use a fresh directory for each run. Each run creates one tenant with two simulated agents, one operator and fresh secrets. The process keeps signing secrets in memory. The temporary directory holds the local operator credential. Keep it outside the checkout.

```bash
docker compose up -d postgres redis
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt pyarrow
export DATABASE_URL=postgresql+psycopg://agentshield:agentshield@127.0.0.1:5433/agentshield
export REDIS_URL=redis://127.0.0.1:6379/0
export PYTHONPATH=.:sdk/python_sdk
export CORS_ORIGINS=http://127.0.0.1:4173
export AGENTSHIELD_JWT_SECRET=$(python -c 'import secrets;print(secrets.token_hex(32))')
export API_KEY_HMAC_SECRET=$(python -c 'import secrets;print(secrets.token_hex(32))')
export AUDIT_HMAC_SECRET=$(python -c 'import secrets;print(secrets.token_hex(32))')
alembic upgrade head
python -m scripts.showcase "$HOME/agentshield-review-01" --stay
```

In a second terminal, start in the repository root.

```bash
cd frontend
npm ci
VITE_API_URL=http://127.0.0.1:8000 npm run build
npm run preview -- --host 127.0.0.1
```

Open http://127.0.0.1:4173 and use Sign in with the contents of the private operator.key file in the review directory. Keep this key off the projector. The public page always shows a prior recording. The dashboard displays the tenant for the current run. End the demonstration by stopping both foreground processes.

## Five-minute presentation

1. Use the Support filter on the recorded run. Compare the unsigned order lookup with its signed counterpart. Only the latter reaches the policy engine.
2. Select the report request to explain why prior activity matters. It reached review. A human must decide whether to authorize it.
3. Switch to Finance. Show the invoice lookup and the policy denial. The tools use fixture records. No real funds move.
4. Open the signed-in dashboard. Expand both agents and explain the daily cost units, the 15-minute risk window and the registered tool names. Six decisions appear because two rejected requests never reached the decision engine.
5. Finish with the classifier confusion matrix. Mention the 21 missed examples before discussing future work.

## Reproducing the detector evaluation

Download the two Parquet files from [the pinned deepset dataset](https://huggingface.co/datasets/deepset/prompt-injections/tree/4f61ecb038e9c3fb77e21034b22511b523772cdd/data). Save them privately as train.parquet and test.parquet. Compare hashes to evaluation.json. In the activated backend environment run the following commands before starting the showcase to include the model. The weight file can contain dataset vocabulary.

```bash
python -m scripts.evaluate_review "$HOME/train.parquet" "$HOME/test.parquet" "$HOME/review-model.json"
export AGENTSHIELD_TEXT_MODEL="$HOME/review-model.json"
```

The trained weights stay outside the repository. Detector latency depends on the machine. The signed tool demonstration and the detector evaluation answer different questions. See the [rollout notes](../../backend/ROLLOUT.md) for enrollment and key rotation.
