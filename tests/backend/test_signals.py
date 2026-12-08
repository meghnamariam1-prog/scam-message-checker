"""Named checks shown as evidence ("looks fine" / "warning sign"), and the 5-step verdict scale."""

from app.signals import SCALE, SIGNAL_NAMES, compute_signals, verdict_scale
from app.tools import check_url

KYC = "Your SBI KYC expires today. Update at https://sbi-kyc-verify.top/x or call [PHONE]. Share OTP."
LUNCH = "Hi, are we still meeting for lunch tomorrow at 1?"


def by_key(signals):
    return {s["key"]: s for s in signals}


def test_every_signal_is_named_and_has_a_status_and_detail():
    signals = compute_signals(KYC, "kyc_update", 0.95, [check_url("https://sbi-kyc-verify.top/x")],
                              llm_used=True, llm_label="kyc_update", summary="Phishing.")
    assert [s["key"] for s in signals] == list(SIGNAL_NAMES)
    for s in signals:
        assert s["name"] == SIGNAL_NAMES[s["key"]]
        assert s["status"] in ("held", "reacted", "skipped")
        assert s["detail"]


def test_scam_message_reacts_on_the_right_checks():
    s = by_key(compute_signals(KYC, "kyc_update", 0.95, [check_url("https://sbi-kyc-verify.top/x")],
                               llm_used=True, llm_label="kyc_update", summary="Phishing."))
    for key in ("classifier", "urgency", "link", "secrets", "phone", "ai_review"):
        assert s[key]["status"] == "reacted", key
    assert s["prize"]["status"] == "held"


def test_normal_message_holds_on_every_check():
    s = by_key(compute_signals(LUNCH, "genuine", 0.97, [], llm_used=True,
                               llm_label="genuine", summary="Normal."))
    assert all(v["status"] == "held" for v in s.values())
    assert s["link"]["detail"] == "No link in the message"


def test_official_link_holds_and_ai_review_skipped_without_llm():
    s = by_key(compute_signals("Pay your bill at https://www.hdfcbank.com/pay", "genuine", 0.9,
                               [check_url("https://www.hdfcbank.com/pay")],
                               llm_used=False, llm_label=None, summary=""))
    assert s["link"]["status"] == "held"
    assert s["ai_review"]["status"] == "skipped"


def test_scale_has_five_steps_in_order():
    assert [k for k, _ in SCALE] == ["safe", "probably_fine", "careful", "likely_scam", "scam"]


def test_confident_scam_is_top_of_scale():
    assert verdict_scale("kyc_update", 0.95, uncertain=False, reacted=6)["key"] == "scam"


def test_less_confident_scam_is_likely_scam():
    assert verdict_scale("lottery", 0.70, uncertain=False, reacted=2)["key"] == "likely_scam"


def test_uncertain_scam_is_capped_at_likely_scam():
    assert verdict_scale("loan", 0.95, uncertain=True, reacted=5)["key"] == "likely_scam"


def test_low_confidence_scam_is_careful():
    assert verdict_scale("parcel", 0.45, uncertain=True, reacted=1)["key"] == "careful"


def test_clean_genuine_message_is_safe():
    assert verdict_scale("genuine", 0.95, uncertain=False, reacted=0)["key"] == "safe"


def test_genuine_with_some_warning_signs_is_probably_fine_or_careful():
    assert verdict_scale("genuine", 0.95, uncertain=False, reacted=2)["key"] == "probably_fine"
    assert verdict_scale("genuine", 0.95, uncertain=False, reacted=3)["key"] == "careful"
    assert verdict_scale("genuine", 0.80, uncertain=True, reacted=0)["key"] == "careful"


def test_scale_reports_step_index_and_label():
    s = verdict_scale("kyc_update", 0.95, uncertain=False, reacted=6)
    assert s == {"step": 4, "key": "scam", "label": "Scam"}
