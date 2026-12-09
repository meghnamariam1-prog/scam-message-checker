"""The agent decides the route: classify directly, or translate first.

BERT was trained on English, Hindi and Hinglish only. The LLM agent calls
detect_language, then chooses: classify_message(source="original"), or
translate_to_english followed by classify_message(source="translation").
"""

import pytest

from app.agent import run_agent
from app.db import Database
from app.language import language_info

from conftest import FakeClassifier, FakeLLM, final_answer, text_answer, tool_use

TAMIL_MSG = "உங்கள் KYC இன்று காலாவதியாகிறது. உடனே புதுப்பிக்கவும், 9876543210 அழைக்கவும்"
TRANSLATION = "Your KYC expires today. Update immediately, call [PHONE]"
EN_MSG = "Your SBI KYC expires today. Update now or your account will be blocked"


def make_db():
    return Database("sqlite://")


# --- language_info -----------------------------------------------------------

@pytest.mark.parametrize("text, code", [
    (EN_MSG, "en"),
    ("आपका केवाईसी आज समाप्त हो जाएगा", "hi"),
    ("Aapka KYC aaj expire ho jayega, turant update karein", "hinglish"),
])
def test_languages_bert_was_trained_on_are_supported(text, code):
    info = language_info(text)
    assert info["language"] == code
    assert info["bert_supported"] is True


@pytest.mark.parametrize("text, code, name", [
    (TAMIL_MSG, "ta", "Tamil"),
    ("আপনার KYC আজ শেষ হচ্ছে, এখনই আপডেট করুন", "bn", "Bengali"),
    ("మీ KYC ఈరోజు ముగుస్తుంది, వెంటనే అప్‌డేట్ చేయండి", "te", "Telugu"),
])
def test_other_indian_scripts_are_detected_and_not_supported(text, code, name):
    info = language_info(text)
    assert info["language"] == code
    assert info["name"] == name
    assert info["bert_supported"] is False


# --- the agent picks the route -----------------------------------------------

def test_supported_language_is_classified_directly():
    clf = FakeClassifier("kyc_update")
    llm = FakeLLM([
        tool_use("detect_language", {}, "a"),
        tool_use("classify_message", {"source": "original"}, "b"),
        final_answer(["Urgent deadline"]),
    ])
    result = run_agent(EN_MSG, clf, llm, make_db())

    assert [c["name"] for c in result["tool_calls"]] == ["detect_language", "classify_message"]
    assert result["tool_calls"][0]["output"]["bert_supported"] is True
    assert all(c["by"] == "agent" for c in result["tool_calls"])
    assert clf.calls == [EN_MSG]          # BERT sees the original text, on our server
    assert result["label"] == "kyc_update"
    assert result["translation"] is None
    assert result["message_language"]["language"] == "en"


def test_unsupported_language_is_translated_then_classified():
    clf = FakeClassifier("kyc_update")
    llm = FakeLLM([
        tool_use("detect_language", {}, "a"),
        tool_use("translate_to_english", {}, "b"),
        text_answer(TRANSLATION),                       # the translation call itself
        tool_use("classify_message", {"source": "translation"}, "c"),
        final_answer(["Urgent deadline"]),
    ])
    result = run_agent(TAMIL_MSG, clf, llm, make_db())

    names = [c["name"] for c in result["tool_calls"]]
    assert names == ["detect_language", "translate_to_english", "classify_message"]
    assert result["tool_calls"][0]["output"]["bert_supported"] is False
    assert clf.calls == [TRANSLATION]     # BERT classified the English translation
    assert result["translation"] == TRANSLATION
    assert result["message_language"]["language"] == "ta"
    assert result["label"] == "kyc_update"


def test_translation_call_gets_masked_text_and_no_tools():
    llm = FakeLLM([
        tool_use("translate_to_english", {}, "a"),
        text_answer(TRANSLATION),
        tool_use("classify_message", {"source": "translation"}, "b"),
        final_answer(["x"]),
    ])
    run_agent(TAMIL_MSG, FakeClassifier("kyc_update"), llm, make_db())

    translate_request = llm.requests[1]
    assert translate_request["tools"] == []
    sent = str(translate_request["messages"])
    assert "9876543210" not in sent
    assert "[PHONE]" in sent


def test_classifying_a_translation_that_does_not_exist_returns_an_error_to_the_agent():
    clf = FakeClassifier("kyc_update")
    llm = FakeLLM([
        tool_use("classify_message", {"source": "translation"}, "a"),
        tool_use("classify_message", {"source": "original"}, "b"),
        final_answer(["x"]),
    ])
    result = run_agent(EN_MSG, clf, llm, make_db())

    assert "error" in result["tool_calls"][0]["output"]
    assert clf.calls == [EN_MSG]


def test_app_classifies_if_the_agent_skips_it():
    clf = FakeClassifier("kyc_update")
    result = run_agent(EN_MSG, clf, FakeLLM([final_answer(["x"])]), make_db())

    assert clf.calls == [EN_MSG]
    assert result["label"] == "kyc_update"
    safety = [c for c in result["tool_calls"] if c["by"] == "app"]
    assert [c["name"] for c in safety] == ["classify_message"]


def test_without_an_llm_the_app_runs_the_steps_itself():
    clf = FakeClassifier("kyc_update")
    result = run_agent(EN_MSG, clf, None, make_db())

    assert result["llm_used"] is False
    assert clf.calls == [EN_MSG]
    names = [c["name"] for c in result["tool_calls"]]
    assert names[:2] == ["detect_language", "classify_message"]
    assert all(c["by"] == "app" for c in result["tool_calls"])


def test_repeat_message_reuses_the_cached_route_and_label():
    db = make_db()
    clf = FakeClassifier("kyc_update")
    llm = FakeLLM([
        tool_use("detect_language", {}, "a"),
        tool_use("translate_to_english", {}, "b"),
        text_answer(TRANSLATION),
        tool_use("classify_message", {"source": "translation"}, "c"),
        final_answer(["x"]),
    ])
    first = run_agent(TAMIL_MSG, clf, llm, db)
    calls_before = len(llm.requests)
    second = run_agent(TAMIL_MSG, clf, llm, db)

    assert second["cached"] is True
    assert len(llm.requests) == calls_before   # no new Bedrock calls
    assert clf.calls == [TRANSLATION]           # BERT not run again
    assert second["label"] == first["label"]
    assert second["translation"] == TRANSLATION
    assert second["tool_calls"] == first["tool_calls"]


def test_gpt_oss_format_tokens_in_tool_names_are_removed():
    # Seen live: gpt-oss-20b on Bedrock sometimes appends "<|channel|>commentary".
    clf = FakeClassifier("kyc_update")
    llm = FakeLLM([
        tool_use("detect_language<|channel|>commentary", {}, "a"),
        tool_use("classify_message<|channel|>commentary", {"source": "original"}, "b"),
        final_answer(["x"]),
    ])
    result = run_agent(EN_MSG, clf, llm, make_db())

    assert [c["name"] for c in result["tool_calls"]] == ["detect_language", "classify_message"]
    assert all("error" not in c["output"] for c in result["tool_calls"])
    # The cleaned name is what goes back to Bedrock in the conversation history.
    assert "<|" not in str(llm.requests[-1]["messages"])
    assert result["llm_used"] is True
