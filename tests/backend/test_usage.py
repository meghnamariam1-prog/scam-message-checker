"""Token usage per check and per chat answer, so cost can be measured, not guessed."""

from app.agent import run_agent
from app.chat import run_chat
from app.db import Database

from conftest import FakeClassifier, FakeLLM, final_answer, text_answer, tool_use

TAMIL_MSG = "உங்கள் KYC இன்று காலாவதியாகிறது. உடனே புதுப்பிக்கவும்"


def with_usage(response, tokens_in, tokens_out):
    return {**response, "usage": {"inputTokens": tokens_in, "outputTokens": tokens_out,
                                  "totalTokens": tokens_in + tokens_out}}


def test_check_adds_up_tokens_over_every_bedrock_call_including_translation():
    llm = FakeLLM([
        with_usage(tool_use("detect_language", {}, "a"), 900, 40),
        with_usage(tool_use("translate_to_english", {}, "b"), 1000, 30),
        with_usage(text_answer("Your KYC expires today. Update now"), 120, 25),
        with_usage(tool_use("classify_message", {"source": "translation"}, "c"), 1100, 35),
        with_usage(final_answer(["Urgent"]), 1200, 150),
    ])
    result = run_agent(TAMIL_MSG, FakeClassifier("kyc_update"), llm, Database("sqlite://"))
    assert result["llm_usage"] == {"calls": 5, "input_tokens": 4320, "output_tokens": 280}


def test_cached_check_uses_no_tokens():
    db = Database("sqlite://")
    llm = FakeLLM([with_usage(final_answer(["x"]), 800, 100)])
    run_agent("Your KYC expires today", FakeClassifier("kyc_update"), llm, db)
    second = run_agent("Your KYC expires today", FakeClassifier("kyc_update"), llm, db)
    assert second["cached"] is True
    assert second["llm_usage"] == {"calls": 0, "input_tokens": 0, "output_tokens": 0}


def test_no_llm_means_no_tokens():
    result = run_agent("Your KYC expires today", FakeClassifier("kyc_update"), None,
                       Database("sqlite://"))
    assert result["llm_usage"] == {"calls": 0, "input_tokens": 0, "output_tokens": 0}


def test_chat_answer_reports_its_tokens():
    db = Database("sqlite://")
    check = run_agent("Your KYC expires today", FakeClassifier("kyc_update"), None, db)
    llm = FakeLLM([with_usage(text_answer("Don't click the link."), 600, 60)])
    reply = run_chat(db.get_check(check["check_id"]), "Is it safe?", [], llm)
    assert reply["llm_usage"] == {"calls": 1, "input_tokens": 600, "output_tokens": 60}
