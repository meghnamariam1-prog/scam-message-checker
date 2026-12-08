"""Zero-shot baseline: ask gpt-oss-20b on Bedrock to label each test message.

Standalone so it can run in AWS CloudShell (python3 + boto3, no repo needed):

    python3 llm_zero_shot.py test.csv            # writes llm_zero_shot_predictions.csv

One Bedrock call per message (101 calls for the test split), temperature 0.
No examples are given to the model: only the label names and one-line meanings.
"""

import csv
import json
import sys
import time

MODEL_ID = "openai.gpt-oss-20b-1:0"
REGION = "ap-south-1"
LABELS = ("genuine", "kyc_update", "fake_bank", "fake_job", "lottery", "parcel", "loan")
DESCRIPTIONS = {
    "genuine": "a normal, legitimate message",
    "kyc_update": "fake KYC / account-update request",
    "fake_bank": "fake bank alert (debit, card block, OTP, reward points)",
    "fake_job": "fake job or work-from-home offer",
    "lottery": "fake lottery, prize or reward win",
    "parcel": "fake parcel, courier or customs fee",
    "loan": "fake instant loan or credit offer",
}
SYSTEM = (
    "You classify SMS and WhatsApp messages received in India (English, Hindi or Hinglish).\n"
    "Choose exactly one label:\n"
    + "\n".join(f"- {l}: {DESCRIPTIONS[l]}" for l in LABELS)
    + '\nReply with ONLY this JSON and nothing else: {"label": "<one label>"}'
)


def classify(client, text):
    started = time.perf_counter()
    for attempt in range(5):
        try:
            r = client.converse(
                modelId=MODEL_ID,
                system=[{"text": SYSTEM}],
                messages=[{"role": "user", "content": [{"text": text}]}],
                inferenceConfig={"maxTokens": 500, "temperature": 0.0},
            )
            break
        except client.exceptions.ThrottlingException:
            time.sleep(2 ** attempt)
    else:
        return "", 0.0, 0, 0
    latency = (time.perf_counter() - started) * 1000
    answer = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    return answer, latency, r["usage"]["inputTokens"], r["usage"]["outputTokens"]


def main(path):
    import boto3

    client = boto3.client("bedrock-runtime", region_name=REGION)
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    out = open("llm_zero_shot_predictions.csv", "w", encoding="utf-8", newline="")
    w = csv.writer(out)
    w.writerow(["message_id", "target_label", "raw_answer", "latency_ms", "input_tokens", "output_tokens"])
    for i, r in enumerate(rows, 1):
        answer, ms, tin, tout = classify(client, r["message_text"])
        w.writerow([r["message_id"], r["target_label"], answer.strip()[:300], round(ms, 1), tin, tout])
        out.flush()
        print(f"{i:>3}/{len(rows)}  {ms:6.0f} ms  {answer.strip()[:60]!r}")
    out.close()
    print("\nWrote llm_zero_shot_predictions.csv. Download it: Actions -> Download file.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test.csv")
