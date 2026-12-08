# Scam Message Checker

An agent that tells a person, in seconds, whether a forwarded SMS or WhatsApp message is a scam, which kind, and what to do next.

- **Classifier:** multilingual BERT, fine-tuned on 7 classes, exported to ONNX and run with onnxruntime.
- **Agent:** an LLM on Amazon Bedrock explains red flags and calls tools (`check_url`, `lookup_reports`, `get_advice`).
- **Stack:** FastAPI + React (Vite) in one Docker container on Amazon EC2, Amazon RDS for PostgreSQL, CloudFront, region `ap-south-1`. Code and CI on GitHub.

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

## Development

```bash
pip install -r requirements-dev.txt
pytest
```

GitHub Actions runs the tests on every push and pull request.

## Status

| Step | State |
|---|---|
| 1. Repo, data split, tests, CI | Done |
| 2. Fine-tune multilingual BERT, export to ONNX | Notebook ready; awaiting Colab run |
| 3. FastAPI agent, tools, React page, Docker | Not started |
| 4. AWS infrastructure | Not started |
| 5. Deploy on merge, BERT vs LLM evaluation | Not started |
