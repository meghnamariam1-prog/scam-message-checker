"""Database URL: explicit DATABASE_URL, RDS-managed secret, or local SQLite."""

import json

import pytest

from app.dburl import resolve_database_url


class FakeSecrets:
    def __init__(self, secret):
        self.secret = secret
        self.asked = []

    def get_secret_value(self, SecretId):
        self.asked.append(SecretId)
        return {"SecretString": json.dumps(self.secret)}


def test_explicit_database_url_wins(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("DB_SECRET_ARN", "arn:secret")
    assert resolve_database_url() == "postgresql+psycopg://u:p@h/db"


def test_builds_postgres_url_from_rds_secret_with_tls(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_SECRET_ARN", "arn:aws:secretsmanager:ap-south-1:1:secret:rds!db-x")
    monkeypatch.setenv("DB_HOST", "db.example.ap-south-1.rds.amazonaws.com")
    monkeypatch.setenv("DB_NAME", "scamcheck")
    secrets = FakeSecrets({"username": "scamcheck", "password": "p@ss/w:rd?"})
    url = resolve_database_url(secrets_client=secrets)
    assert url == ("postgresql+psycopg://scamcheck:p%40ss%2Fw%3Ard%3F@"
                   "db.example.ap-south-1.rds.amazonaws.com:5432/scamcheck?sslmode=require")
    assert secrets.asked == ["arn:aws:secretsmanager:ap-south-1:1:secret:rds!db-x"]


def test_falls_back_to_local_sqlite(monkeypatch):
    for var in ("DATABASE_URL", "DB_SECRET_ARN", "DB_HOST"):
        monkeypatch.delenv(var, raising=False)
    assert resolve_database_url() == "sqlite:///./local.db"


def test_secret_without_password_is_an_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_SECRET_ARN", "arn:secret")
    monkeypatch.setenv("DB_HOST", "h")
    with pytest.raises(ValueError):
        resolve_database_url(secrets_client=FakeSecrets({"username": "u"}))


def test_secret_without_db_host_is_an_error(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DB_HOST", raising=False)
    monkeypatch.setenv("DB_SECRET_ARN", "arn:secret")
    with pytest.raises(ValueError):
        resolve_database_url(secrets_client=FakeSecrets({"username": "u", "password": "p"}))
