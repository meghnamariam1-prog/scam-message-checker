# Classifier vs gpt-oss-20b zero-shot (test split, 101 messages)

| Measure | Fine-tuned classifier | gpt-oss-20b zero-shot |
|---|---:|---:|
| Accuracy | 0.931 | 0.752 |
| Macro F1 | 0.914 | 0.766 |
| Scam recall | 0.957 | 1.000 |
| Genuine marked as scam | 7.3% | 38.2% |
| Unusable answers | 0 | 1 |
| Time per message, median | 11 ms | 230 ms |
| Time per message, p95 | 16 ms | 372 ms |

The two agree on 78% of messages. LLM tokens per message: about 238 in, 88 out.

Classifier timing: x86_64 CPU, 2 threads, one message at a time. LLM timing: CloudShell in ap-south-1, one Bedrock call per message.

> Synthetic test set (101 messages, 46 scams); one message moves recall by about 2 points.

## Where the LLM goes wrong

Of the 55 genuine messages, gpt-oss-20b called 21 scams: 7 parcel, 6 fake bank, 5 KYC, 1 job, 1 loan, and gave 1 empty answer. Real delivery, bank and OTP notifications look like scams to it without examples. On scam messages it was right 42 of 46 times and never called a scam genuine.

## Production choice

**Use the fine-tuned classifier for the verdict**: it is more accurate (macro F1 0.91 vs 0.77), wrongly flags far fewer real messages (7% vs 38%), answers in about 11 ms instead of about 230 ms, and costs nothing per message; keep gpt-oss-20b for what it does well here, explaining the red flags, where its caution does little harm and a disagreement marks the result as uncertain.
