# Scam Message Checker

An agent that tells a person, in seconds, whether a forwarded SMS or WhatsApp message is a scam, which kind, and what to do next.

- **Classifier:** multilingual BERT, fine-tuned on 7 classes, exported to ONNX and run with onnxruntime.
- **Agent:** gpt-oss-20b on Amazon Bedrock decides which tools to call: it detects the language, translates if the classifier doesn't know it, runs the classifier, checks links and explains the red flags.
- **Stack:** FastAPI + React (Vite) in one Docker container on Amazon EC2, Amazon RDS for PostgreSQL, Caddy for HTTPS, region `ap-south-1`. Code and CI on GitHub.

## Labels

`genuine`, `kyc_update`, `fake_bank`, `fake_job`, `lottery`, `parcel`, `loan`

## Data

`data/raw/` holds the prepared dataset exactly as received (1,011 rows; English, Hindi and Hinglish). Read `data/raw/DATASET_PREPARATION_REPORT.md` first.

> **Every row is synthetic.** Scores on the test split measure performance on held-out synthetic messages, not on real forwarded messages.

`data/splits/` holds the fixed train / validation / test split (80 / 10 / 10), produced by:

```bash
python ml/split_data.py
```

Split rules:
- Stratified by label and language.
- The 35 `new_synthetic` rows go to training only.
- Messages that are identical after normalisation (case, digits, URLs, punctuation) stay in the same split.
- Fixed seed, so the split is reproducible.

## Training (Google Colab)

Model: `distilbert-base-multilingual-cased` (134M parameters).

1. Open `ml/train_classifier.ipynb` in Colab (*File → Open notebook → GitHub*, authorise access to this private repo).
2. *Runtime → Change runtime type → T4 GPU*, then *Runtime → Run all*.
3. Upload `train.csv`, `validation.csv` and `test.csv` from `data/splits/` when asked.
4. Download `scam_classifier_artifacts.zip`: int8 ONNX model, tokenizer, `labels.json`, `metrics.json`.

The model file is not committed to Git (see `.gitignore`); it will be stored in S3. Commit `metrics.json` to `ml/results/`.

## How a check works

`POST /api/check {"text": "..."}`

1. Phone numbers, emails, UPI IDs, PAN, Aadhaar, card and account digits are masked. Money amounts and link domains are kept. Only masked text ever leaves the server.
2. If this message was checked before, the cached result is reused (no LLM call).
3. Otherwise the LLM agent (gpt-oss-20b on Bedrock, Converse API with tool use) decides which tools to call. The LLM only asks for a tool by name; the server runs it and sends the result back.
   - `detect_language`: the language and script, and whether the classifier was trained on it (English, Hindi, Hinglish)
   - `translate_to_english`: a separate gpt-oss-20b call, used only when the classifier doesn't know the language
   - `classify_message`: the fine-tuned BERT on this server, on the `original` text or the `translation`
   - `check_url`: rule-based link check; never opens the link
   - `lookup_reports`: how often this scam type has been checked
   - `get_advice`: the fixed advice, so the LLM doesn't contradict it
4. If the agent never classifies the message, the app runs the classifier itself. Every step is logged as chosen by the agent or run by the app, and shown under "How we checked".
5. Next steps always come from fixed templates in English, Hindi or Hinglish, never from the LLM.
6. If the LLM is off or fails, the app runs the steps itself and uses rule-based red flags. If the classifier and LLM disagree, or confidence is below 60%, the result is marked uncertain.
7. Every check is stored (masked text, label, tool calls) for tracing and scam-trend counts.

Why the routing matters: without translation, the classifier labels a Tamil KYC scam as genuine (67%), because it never saw Tamil in training. The agent sees `bert_supported: false`, translates first, and classifies the English text instead.

Other endpoints: `POST /api/chat` (follow-up questions about a check), `GET /api/stats`, `GET /api/health`.

Each check also returns 8 named **signals** (pattern match, pressure, link, money, OTP/PIN, phone number, prize, AI review), each marked *held*, *reacted* or *skipped*, and a 5-step **scale**: Safe, Probably fine, Be careful, Likely scam, Scam.

## Web app

One page: a check box with examples; a verdict card with the 5-step scale, one dot per check and live progress; evidence in two columns (warning signs / looks fine); fixed next steps; an **"Ask about this message"** chat with suggested questions; this week's scam counts; how the checks work; the six scam types with try-it examples; and where to get help (1930, cybercrime.gov.in, Sanchar Saathi).

## Run locally

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements-dev.txt
pytest

# API with the trained model in models/run1 and the LLM off (no AWS calls):
.venv/bin/uvicorn app.main:create_app --factory --app-dir backend --reload
```

Settings (environment variables): `MODEL_DIR`, `MODEL_S3_URI`, `DATABASE_URL`, `LLM_PROVIDER` (`none` by default, `bedrock` in production), `BEDROCK_MODEL_ID`, `AWS_REGION`, `STATIC_DIR`.

## Container

```bash
docker build -t scam-checker .
docker run -p 8000:8000 -v "$PWD/models/run1:/app/model:ro" scam-checker
```

The image builds the React page and serves it with the API from one container. GitHub Actions runs the tests, builds the image and smoke-tests it on every push.

## Deploying to AWS (Mumbai)

The college account allows CLI work only from **AWS CloudShell** (console login with MFA). Its guardrails also rule out CloudFront, load balancers, Budgets and access keys, so the design is:

| Piece | Setting |
|---|---|
| EC2 | `t4g.small` (ARM), 20 GB gp3, Elastic IP, IMDSv2, access through SSM only |
| HTTPS | Caddy on the server, free Let's Encrypt certificate for `<ip>.sslip.io` |
| Database | RDS PostgreSQL `db.t4g.micro`, private, single zone, password kept by RDS in Secrets Manager |
| Model | private S3 bucket, downloaded by the app at start-up |
| IAM | server role with the `tapmi-boundary` boundary: gpt-oss-20b, model read, DB secret, logs, SSM only |
| Deploy | CI moves the `deploy` branch after tests and the container check pass on `main`; the server pulls it every minute with a read-only deploy key and rolls back if the new version is unhealthy |

```bash
# In CloudShell (Actions -> Upload file: infra/provision.sh)
bash provision.sh                                              # creates everything, prints the deploy key
bash provision.sh upload-model scam_classifier_artifacts.zip   # after uploading the zip to CloudShell
bash teardown.sh                                               # removes everything (asks first)
```

Estimated cost: about $36 per month (EC2 ~$15, RDS ~$18, the rest a few dollars).

## Results

### Classifier vs gpt-oss-20b zero-shot (test split, 101 messages)

| Measure | Fine-tuned classifier | gpt-oss-20b zero-shot |
|---|---:|---:|
| Accuracy | 0.931 | 0.752 |
| Macro F1 | 0.914 | 0.766 |
| Scam recall | 0.957 | 1.000 |
| Genuine marked as scam | 7.3% | 38.2% |
| Time per message, median | 11 ms | 230 ms |
| Time per message, p95 | 16 ms | 372 ms |

**Production choice:** use the fine-tuned classifier for the verdict. It is more accurate (macro F1 0.91 vs 0.77), wrongly flags far fewer real messages (7% vs 38%), is about 20 times faster, and costs nothing per message. gpt-oss-20b is kept for explaining the red flags, and a disagreement between the two marks the result as uncertain.

Details: `ml/results/comparison.md`. Reproduce: `ml/llm_zero_shot.py` (CloudShell) then `python ml/compare.py ml/results/llm_zero_shot_predictions.csv`.

### Against the one-pager targets

| Target | Result | Met? |
|---|---|---|
| Macro F1 >= 0.85 | 0.914 (deployed model, test split) | Yes |
| Scam recall >= 0.95 | 0.957 | Yes |
| p95 latency < 1 s (classifier path) | 16 ms | Yes |
| ONNX model about 100 MB | 136 MB | No: see below |

**Threshold.** A message is called genuine only if the classifier is at least 58% sure; otherwise it gets the most likely scam type. The threshold was chosen on the validation split only (`ml/tune_threshold.py`), lifting validation scam recall from 0.935 to 0.957 at the cost of two more false alarms. On test it left recall unchanged and added one false alarm.

**Batched vs per-message scores.** The Colab notebook scored test messages in padded batches of 32 and reported macro F1 0.900 and recall 0.935 for the int8 model. One message at a time, as the app runs it, the same model scores 0.923 and 0.957 before the threshold. Dynamic int8 quantisation is slightly sensitive to padding, so the per-message numbers are the ones that describe production.

**Model size.** The int8 model is 136 MB instead of about 100 MB because about 92 MB of it is the multilingual vocabulary, which is what lets one model read English, Hindi in Devanagari and Hinglish. It still loads in under a second and labels a message in about 11 ms on a laptop CPU, so we kept the vocabulary rather than trim it and risk Hindi accuracy.

> All data is synthetic: these scores describe held-out synthetic messages, not real forwarded ones. The test split has 46 scams, so one message moves recall by about 2 points.

## Changes from the one-pager

| One-pager | This build | Why |
|---|---|---|
| 6 labels | 7 labels: adds `fake_bank` | The prepared dataset separates fake bank alerts from KYC scams |
| UCI SMS Spam Collection + Indian examples | 1,011 synthetic English, Hindi and Hinglish messages | The dataset supplied for the project; its report is in `data/raw/` |
| English DistilBERT, multilingual as a stretch | Multilingual DistilBERT from the start | About three quarters of the data (752 of 1,011) is Hindi or Hinglish |
| 150-200 hand-checked test messages | 101 held-out synthetic messages | Hand-checked set still to be built |
| ONNX model about 100 MB | 136 MB | Multilingual vocabulary; see Results |
| CloudFront for the public HTTPS link | Caddy on the server with a Let's Encrypt certificate | The college account's guardrails deny CloudFront |
| Sarvam translation (22 languages) | The agent translates with gpt-oss-20b on Bedrock when the classifier doesn't know the language | Keeps everything inside the college AWS account, with no extra key. Advice and replies stay in English, Hindi or Hinglish; reviewed advice in more languages is future work |
| AWS Budgets spend alerts | Not available | Denied by the guardrails; cost is checked by hand |
| Bedrock quota increase before the demo | Not available | Denied by the guardrails; the answer cache and template fallback cover throttling |
| Mask names before the LLM and database | Numbers, emails, UPI IDs, PAN, Aadhaar and card digits are masked; names are not | Reliable name detection in Hindi and Hinglish needs a separate model |

## Status

| Step | State |
|---|---|
| 1. Repo, data split, tests, CI | Done |
| 2. Fine-tune multilingual BERT, export to ONNX | Done; recall target met with a validation-tuned threshold; size trade-off documented |
| 3. FastAPI agent, tools, React page, Docker | Done; tested end to end with gpt-oss-20b on Bedrock |
| 4. AWS infrastructure | Live at https://13-126-219-153.sslip.io (Mumbai) |
| 5. Deploy on merge, BERT vs LLM evaluation | Done (see Results) |
