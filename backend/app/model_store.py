"""Download the model from S3 at start-up if it is not already on disk."""

import logging
from pathlib import Path

log = logging.getLogger(__name__)
REQUIRED = ("model_int8.onnx", "labels.json", "tokenizer/tokenizer.json")


def model_present(model_dir) -> bool:
    return all((Path(model_dir) / f).exists() for f in REQUIRED)


def download_model(s3_uri: str, model_dir, region: str) -> None:
    """Copy every object under ``s3://bucket/prefix/`` into ``model_dir``."""
    import boto3

    if not s3_uri.startswith("s3://"):
        raise ValueError("MODEL_S3_URI must look like s3://bucket/prefix/")
    bucket, _, prefix = s3_uri[5:].partition("/")
    prefix = prefix.rstrip("/") + "/" if prefix else ""
    s3 = boto3.client("s3", region_name=region)
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            rel = obj["Key"][len(prefix):]
            if not rel or rel.endswith("/"):
                continue
            dest = Path(model_dir) / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            log.info("Downloading s3://%s/%s", bucket, obj["Key"])
            s3.download_file(bucket, obj["Key"], str(dest))
