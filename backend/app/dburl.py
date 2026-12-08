"""Work out the database URL.

Order of precedence:
1. ``DATABASE_URL`` if set (tests, local Postgres).
2. ``DB_SECRET_ARN`` + ``DB_HOST``: the RDS-managed secret in Secrets Manager
   holds the username and password; nothing secret is stored in env files.
3. A local SQLite file.
"""

import json
import os
from urllib.parse import quote


def resolve_database_url(secrets_client=None) -> str:
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit

    secret_arn = os.getenv("DB_SECRET_ARN")
    if not secret_arn:
        return "sqlite:///./local.db"

    host = os.getenv("DB_HOST")
    if not host:
        raise ValueError("DB_SECRET_ARN is set but DB_HOST is not")
    if secrets_client is None:
        import boto3
        secrets_client = boto3.client("secretsmanager",
                                      region_name=os.getenv("AWS_REGION", "ap-south-1"))

    secret = json.loads(secrets_client.get_secret_value(SecretId=secret_arn)["SecretString"])
    user, password = secret.get("username"), secret.get("password")
    if not user or not password:
        raise ValueError("database secret must contain 'username' and 'password'")

    port = os.getenv("DB_PORT", "5432")
    name = os.getenv("DB_NAME", "scamcheck")
    return (f"postgresql+psycopg://{quote(user, safe='')}:{quote(password, safe='')}"
            f"@{host}:{port}/{name}?sslmode=require")
