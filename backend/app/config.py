"""Settings from environment variables. No secrets have defaults here."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    model_dir: str
    model_s3_uri: str
    database_url: str
    llm_provider: str
    bedrock_model_id: str
    aws_region: str
    static_dir: str

    @classmethod
    def from_env(cls):
        return cls(
            model_dir=os.getenv("MODEL_DIR", "models/run1"),
            model_s3_uri=os.getenv("MODEL_S3_URI", ""),
            database_url=os.getenv("DATABASE_URL", "sqlite:///./local.db"),
            # "none" by default so local runs never call (or pay for) Bedrock by accident.
            llm_provider=os.getenv("LLM_PROVIDER", "none"),
            bedrock_model_id=os.getenv("BEDROCK_MODEL_ID", "openai.gpt-oss-20b-1:0"),
            aws_region=os.getenv("AWS_REGION", "ap-south-1"),
            static_dir=os.getenv("STATIC_DIR", "static"),
        )
