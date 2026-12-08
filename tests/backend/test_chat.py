"""Follow-up chat about a checked message: /api/chat."""

import pytest
from fastapi.testclient import TestClient

from app.llm import BedrockLLM
from app.main import create_app

from conftest import FakeClassifier, FakeLLM

MSG = "Your KYC expires today, update at sbi-kyc.top or call 9876543210"


def text_reply(text):
    return {"stopReason": "end_turn", "output": {"message": {"role": "assistant", "content": [
        {"reasoningContent": {"reasoningText": {"text": "thinking"}}}, {"text": text}]}}}


@pytest.fixture
def setup():
    llm = FakeLLM()
    app = create_app(classifier=FakeClassifier(), llm=llm, database_url="sqlite://")
    with TestClient(app) as client:
        check_id = client.post("/api/check", json={"text": MSG}).json()["check_id"]
        llm.requests.clear()
        yield client, llm, check_id


def test_chat_answers_about_the_checked_message(setup):
    client, llm, check_id = setup
    llm.responses = [text_reply("Don't click it. Call 1930 if you shared details.")]
    r = client.post("/api/chat", json={"check_id": check_id, "question": "I clicked it, what now?"})
    assert r.status_code == 200
    body = r.json()
    assert body["answer"] == "Don't click it. Call 1930 if you shared details."
    assert body["llm_used"] is True


def test_chat_context_has_masked_message_label_and_fixed_steps(setup):
    client, llm, check_id = setup
    llm.responses = [text_reply("ok")]
    client.post("/api/chat", json={"check_id": check_id, "question": "Is this real?"})
    request = llm.requests[0]
    assert "kyc_update" in request["system"]
    assert "[PHONE]" in request["system"] and "9876543210" not in request["system"]
    assert "1930" in request["system"]                      # fixed advice is given as context
    assert request["tools"] == []                           # chat does not call tools


def test_chat_masks_personal_data_in_the_question(setup):
    client, llm, check_id = setup
    llm.responses = [text_reply("ok")]
    client.post("/api/chat", json={"check_id": check_id,
                                   "question": "I sent money to 9123456780 and rahul@okaxis"})
    sent = str(llm.requests[0]["messages"])
    assert "9123456780" not in sent and "rahul@okaxis" not in sent


def test_chat_history_is_sent_in_order_and_ends_with_the_question(setup):
    client, llm, check_id = setup
    llm.responses = [text_reply("third")]
    history = [{"role": "user", "content": "first q"}, {"role": "assistant", "content": "first a"}]
    client.post("/api/chat", json={"check_id": check_id, "question": "second q", "history": history})
    msgs = llm.requests[0]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[-1]["content"][0]["text"] == "second q"


def test_chat_drops_history_that_breaks_turn_order(setup):
    client, llm, check_id = setup
    llm.responses = [text_reply("ok")]
    history = [{"role": "assistant", "content": "starts with assistant"},
               {"role": "user", "content": "q1"}, {"role": "user", "content": "q2"}]
    client.post("/api/chat", json={"check_id": check_id, "question": "q3", "history": history})
    roles = [m["role"] for m in llm.requests[0]["messages"]]
    assert roles[0] == "user" and roles[-1] == "user"
    assert all(a != b for a, b in zip(roles, roles[1:]))


def test_chat_falls_back_to_fixed_steps_when_llm_fails(setup):
    client, llm, check_id = setup
    llm.error = RuntimeError("throttled")
    body = client.post("/api/chat", json={"check_id": check_id, "question": "What now?"}).json()
    assert body["llm_used"] is False
    assert "1930" in body["answer"]


def test_chat_works_without_llm():
    app = create_app(classifier=FakeClassifier(), llm=None, database_url="sqlite://")
    with TestClient(app) as c:
        check_id = c.post("/api/check", json={"text": MSG}).json()["check_id"]
        body = c.post("/api/chat", json={"check_id": check_id, "question": "What now?"}).json()
    assert body["llm_used"] is False and body["answer"]


def test_unknown_check_id_is_404(setup):
    client, _, _ = setup
    assert client.post("/api/chat", json={"check_id": 999, "question": "hi"}).status_code == 404


@pytest.mark.parametrize("payload", [
    {"check_id": 1, "question": ""},
    {"check_id": 1, "question": "x" * 501},
    {"check_id": 1, "question": "ok", "history": [{"role": "user", "content": "x"}] * 21},
    {"check_id": 1, "question": "ok", "history": [{"role": "system", "content": "x"}]},
])
def test_invalid_chat_input_is_rejected(setup, payload):
    client, _, _ = setup
    assert client.post("/api/chat", json=payload).status_code == 422


class _StubBedrock:
    def __init__(self):
        self.kwargs = None

    def converse(self, **kwargs):
        self.kwargs = kwargs
        return {}


def test_bedrock_client_omits_tool_config_when_there_are_no_tools():
    llm = BedrockLLM.__new__(BedrockLLM)
    llm.model_id, llm.max_tokens, llm.client = "m", 100, _StubBedrock()
    llm.converse("sys", [{"role": "user", "content": [{"text": "hi"}]}], [])
    assert "toolConfig" not in llm.client.kwargs
    llm.converse("sys", [{"role": "user", "content": [{"text": "hi"}]}], [{"toolSpec": {}}])
    assert llm.client.kwargs["toolConfig"] == {"tools": [{"toolSpec": {}}]}
