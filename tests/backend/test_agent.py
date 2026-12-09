"""The agent: classifier label first, then an LLM that may call tools to explain it."""

from app.agent import MAX_TOOL_ROUNDS, run_agent
from app.db import Database
from app.tools import get_advice

from conftest import FakeClassifier, FakeLLM, final_answer, tool_use

KYC_MSG = "Your SBI KYC expires today. Update at https://sbi-kyc-update.in/x or call 9876543210"


def make_db():
    return Database("sqlite://")


def test_label_comes_from_classifier_and_steps_from_templates_not_llm():
    llm = FakeLLM([final_answer(["Urgent deadline", "Fake SBI link"])])
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())

    assert result["label"] == "kyc_update"
    assert result["verdict"] == "scam"
    assert result["red_flags"] == ["Urgent deadline", "Fake SBI link"]
    assert result["next_steps"] == get_advice("kyc_update", result["language"])["steps"]
    assert result["llm_used"] is True


def test_llm_tool_calls_are_executed_and_logged():
    llm = FakeLLM([
        tool_use("check_url", {"url": "https://sbi-kyc-update.in/x"}, "a"),
        tool_use("lookup_reports", {"scam_type": "kyc_update"}, "b"),
        final_answer(["Fake SBI link"]),
    ])
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())

    names = [c["name"] for c in result["tool_calls"]]
    # This agent skipped classify_message, so the app ran BERT itself afterwards.
    assert names == ["check_url", "lookup_reports", "classify_message"]
    assert [c["by"] for c in result["tool_calls"]] == ["agent", "agent", "app"]
    assert result["tool_calls"][0]["output"]["risk"] == "high"
    # The tool result was sent back to the LLM in the next request.
    last_user = llm.requests[-1]["messages"][-1]
    assert last_user["role"] == "user"
    assert "toolResult" in last_user["content"][0]


def test_personal_data_is_masked_before_reaching_the_llm():
    llm = FakeLLM([final_answer(["x"])])
    run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())
    sent = str(llm.requests[0]["messages"])
    assert "9876543210" not in sent
    assert "[PHONE]" in sent


def test_classifier_sees_the_original_text():
    clf = FakeClassifier("kyc_update")
    run_agent(KYC_MSG, clf, FakeLLM([final_answer(["x"])]), make_db())
    assert clf.calls == [KYC_MSG]


def test_disagreement_between_classifier_and_llm_is_flagged_uncertain():
    llm = FakeLLM([final_answer(["Prize claim"], llm_label="lottery")])
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())
    assert result["label"] == "kyc_update"  # classifier label is shown
    assert result["uncertain"] is True
    assert result["llm_label"] == "lottery"


def test_low_classifier_confidence_is_flagged_uncertain():
    llm = FakeLLM([final_answer(["x"], llm_label="kyc_update")])
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update", confidence=0.4), llm, make_db())
    assert result["uncertain"] is True


def test_llm_failure_falls_back_to_template_answer():
    llm = FakeLLM(error=RuntimeError("Bedrock throttled"))
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())
    assert result["llm_used"] is False
    assert result["label"] == "kyc_update"
    assert result["next_steps"]
    assert result["red_flags"]  # rule-based red flags still shown


def test_unparseable_llm_answer_falls_back():
    bad = {"stopReason": "end_turn", "output": {"message": {"role": "assistant",
           "content": [{"text": "Sorry, I cannot help with that."}]}}}
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), FakeLLM([bad]), make_db())
    assert result["llm_used"] is False
    assert result["next_steps"]


def test_endless_tool_calls_are_stopped():
    llm = FakeLLM([tool_use("lookup_reports", {"scam_type": "kyc_update"}, str(i))
                   for i in range(MAX_TOOL_ROUNDS + 5)])
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())
    assert len(llm.requests) <= MAX_TOOL_ROUNDS + 1
    assert result["next_steps"]


def test_unknown_tool_name_returns_an_error_to_the_llm_not_a_crash():
    llm = FakeLLM([tool_use("delete_database", {}), final_answer(["x"])])
    result = run_agent(KYC_MSG, FakeClassifier("kyc_update"), llm, make_db())
    assert result["tool_calls"][0]["output"] == {"error": "unknown tool: delete_database"}


def test_genuine_message_still_gets_safe_advice():
    llm = FakeLLM([final_answer([], summary="Normal message.", llm_label="genuine")])
    result = run_agent("Your order has shipped.", FakeClassifier("genuine"), llm, make_db())
    assert result["verdict"] == "not_scam"
    assert result["next_steps"] == get_advice("genuine", "en")["steps"]


def test_language_detection_for_hindi_and_hinglish():
    db = make_db()
    hi = run_agent("आपका केवाईसी आज समाप्त हो जाएगा", FakeClassifier("kyc_update"), FakeLLM(), db)
    hing = run_agent("Aapka KYC aaj expire ho jayega, turant update karein", FakeClassifier("kyc_update"), FakeLLM(), db)
    assert hi["language"] == "hi"
    assert hing["language"] == "hinglish"
