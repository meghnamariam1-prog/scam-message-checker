"""HTTP API: /api/check, /api/stats, /api/health."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

from conftest import FakeClassifier, FakeLLM, final_answer, tool_use

MSG = "Congratulations! You won the KBC lottery of Rs 25,00,000. Pay Rs 999 fee to claim."


@pytest.fixture
def llm():
    return FakeLLM()


@pytest.fixture
def client(llm):
    app = create_app(classifier=FakeClassifier(), llm=llm, database_url="sqlite://")
    with TestClient(app) as c:
        yield c


def test_health_reports_model_and_llm(client):
    body = client.get("/api/health").json()
    assert body == {"status": "ok", "model_loaded": True, "llm_enabled": True}


def test_check_returns_verdict_label_flags_and_steps(client):
    r = client.post("/api/check", json={"text": MSG})
    assert r.status_code == 200
    body = r.json()
    assert body["label"] == "lottery"
    assert body["verdict"] == "scam"
    assert set(body) >= {"label", "verdict", "confidence", "probabilities", "red_flags",
                         "summary", "next_steps", "uncertain", "language", "tool_calls",
                         "cached", "check_id"}
    assert body["cached"] is False


def test_same_message_twice_uses_cache_and_skips_llm(client, llm):
    client.post("/api/check", json={"text": MSG})
    calls_after_first = len(llm.requests)
    second = client.post("/api/check", json={"text": "  " + MSG.upper() + " "}).json()
    assert second["cached"] is True
    assert len(llm.requests) == calls_after_first


def test_each_check_is_stored_and_counted_in_stats(client):
    client.post("/api/check", json={"text": MSG})
    client.post("/api/check", json={"text": "Your KYC expires today"})
    client.post("/api/check", json={"text": "See you at 6pm for dinner"})
    stats = client.get("/api/stats").json()
    assert stats["total_checks"] == 3
    assert stats["by_label"]["lottery"] == 1
    assert stats["by_label"]["kyc_update"] == 1
    assert stats["by_label"]["genuine"] == 1


def test_check_returns_named_signals_and_verdict_scale(client):
    body = client.post("/api/check", json={"text": MSG}).json()
    assert len(body["signals"]) == 8
    assert body["scale"]["key"] in ("safe", "probably_fine", "careful", "likely_scam", "scam")
    assert 0 <= body["scale"]["step"] <= 4


def test_stats_include_last_7_days_and_top_scam(client):
    client.post("/api/check", json={"text": MSG})
    client.post("/api/check", json={"text": "You won a lottery prize"})
    client.post("/api/check", json={"text": "Your KYC expires today"})
    stats = client.get("/api/stats").json()
    assert stats["last_7_days"]["lottery"] == 2
    assert stats["top_scam_7_days"] == "lottery"


def test_lookup_reports_tool_sees_previous_checks(llm):
    app = create_app(classifier=FakeClassifier(), llm=llm, database_url="sqlite://")
    with TestClient(app) as c:
        c.post("/api/check", json={"text": MSG})
        llm.responses = [tool_use("lookup_reports", {"scam_type": "lottery"}), final_answer(["x"])]
        body = c.post("/api/check", json={"text": "You won a lottery, pay now"}).json()
    report = body["tool_calls"][0]["output"]
    assert report["scam_type"] == "lottery"
    assert report["all_time"] == 1


@pytest.mark.parametrize("payload", [{"text": ""}, {"text": "   "}, {"text": "x" * 2001}, {}])
def test_invalid_input_is_rejected(client, payload):
    assert client.post("/api/check", json=payload).status_code == 422


def test_stored_text_is_masked(client):
    body = client.post("/api/check", json={"text": "Your KYC expires, call 9876543210"}).json()
    app = client.app
    row = app.state.db.get_check(body["check_id"])
    assert "9876543210" not in row["masked_text"]


def test_missing_model_returns_503():
    app = create_app(classifier=None, llm=FakeLLM(), database_url="sqlite://")
    with TestClient(app) as c:
        assert c.get("/api/health").json()["model_loaded"] is False
        assert c.post("/api/check", json={"text": MSG}).status_code == 503


def test_works_without_llm_using_templates():
    app = create_app(classifier=FakeClassifier(), llm=None, database_url="sqlite://")
    with TestClient(app) as c:
        body = c.post("/api/check", json={"text": MSG}).json()
    assert body["llm_used"] is False
    assert body["next_steps"]
