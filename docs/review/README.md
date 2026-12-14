# AgentShield final review

[Project report](AgentShield-report.docx) · [Research paper](AgentShield-paper.docx) · [Presentation](AgentShield-review.pptx) · [Demo results](../../frontend/src/trace.json) · [Detector metrics](../../frontend/src/evaluation.json)

[Watch the connected demo](AgentShield-walkthrough.mp4) to see one-click examples, a custom message and both reviewer decisions.

Download [the interactive offline demo](AgentShield-demo.html) and open it in a browser. It runs simplified local rules without sending any messages. Rebuild it with `npm run build:demo` in the frontend directory.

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

Open http://127.0.0.1:4173 and use Sign in with the contents of the private operator.key file in the review directory. Keep this key off the projector. The public page maps free text to a proposed tool using English keywords. The preview API evaluates that proposal with deterministic risk checks and the demo policy plus general-question, credential and support payment rules. It skips tenant authentication, history and execution. If unreachable, the page labels its local fallback. The dashboard displays the tenant for the current run. End the demonstration by stopping both foreground processes.

## Five-minute presentation

1. Ask the audience for an order lookup. Enter it and compare the proposed action with the message.
2. Request a refund to the original payment method. Inspect the reviewer view and deny it. Submit again to demonstrate approval. Both choices stay in the page.
3. Request a payment to XYZ account and explain why the policy blocks it without offering approval. The signed lab run is separate and its archived trace is linked above.
4. Open the signed-in dashboard. Expand both agents and explain the daily cost units, the 15-minute risk window and the registered tool names. Six decisions appear because two rejected requests never reached the decision engine.
5. Finish with the classifier confusion matrix. Mention the 21 missed examples before discussing future work.

## Reproducing the detector evaluation

Download the two Parquet files from [the pinned deepset dataset](https://huggingface.co/datasets/deepset/prompt-injections/tree/4f61ecb038e9c3fb77e21034b22511b523772cdd/data). Save them privately as train.parquet and test.parquet. Compare hashes to evaluation.json. In the activated backend environment run the following commands before starting the showcase to include the model. The weight file can contain dataset vocabulary.

```bash
python -m scripts.evaluate_review "$HOME/train.parquet" "$HOME/test.parquet" "$HOME/review-model.json"
export AGENTSHIELD_TEXT_MODEL="$HOME/review-model.json"
```

The trained weights stay outside the repository. Detector latency depends on the machine. The signed tool demonstration and the detector evaluation answer different questions. See the [rollout notes](../../backend/ROLLOUT.md) for enrollment and key rotation.

### Production monitoring and independent evaluation

The Docker image loads a fingerprinted version of the deepset weights through AGENTSHIELD_SHADOW_MODEL. The raw training file stays local. The injection_monitor signal has zero points and does not change the policy verdict. Leave AGENTSHIELD_TEXT_MODEL unset in production. The health endpoint reports injection_classifier as monitor when the packaged model is loaded.

Use the pinned deepset files above and the [xTRam1 test split](https://huggingface.co/datasets/xTRam1/safe-guard-prompt-injection/tree/a3a877d608f37b7d20d9945671902df895ecdb46/data). From backend, install pyarrow and run `python -m scripts.release_review train.parquet test.parquet external.parquet`. The script verifies file hashes, compares every packaged prediction with the original classifier, and excludes repeated normalized texts within and across splits. This removes exact overlap, not semantic similarity.

The external set includes synthetic examples. Of 2,060 rows, 2,048 remained. At the same 0.60 threshold the model and rules detected 557 of 648 injections and flagged 929 of 1,400 benign prompts. These offline results do not estimate the rate of incorrect decisions on live tool calls.
