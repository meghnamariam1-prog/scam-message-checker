"""The agent's tools: check_url, lookup_reports, get_advice."""

import pytest

from app.advice import LANGUAGES, SCAM_HELPLINE
from app.labels import LABELS
from app.tools import check_url, extract_urls, get_advice


# --- check_url ---------------------------------------------------------------

def test_brand_name_on_unofficial_domain_is_high_risk():
    r = check_url("https://hdfc-rewards-update.in/login")
    assert r["risk"] == "high"
    assert any("hdfc" in reason.lower() for reason in r["reasons"])


def test_official_bank_domain_is_low_risk():
    r = check_url("https://www.hdfcbank.com/personal/pay")
    assert r["risk"] == "low"


def test_url_shortener_hides_destination():
    r = check_url("https://bit.ly/3xYz12")
    assert r["risk"] in ("medium", "high")
    assert any("shortener" in reason.lower() for reason in r["reasons"])


def test_ip_address_and_plain_http_are_flagged():
    r = check_url("http://192.168.10.5/kyc")
    assert r["risk"] == "high"


def test_punycode_lookalike_is_flagged():
    r = check_url("https://xn--sbi-k0a.com/verify")
    assert r["risk"] == "high"


def test_url_without_scheme_is_parsed():
    r = check_url("www.parcel-redelivery-fee.top/pay")
    assert r["domain"] == "www.parcel-redelivery-fee.top"
    assert r["risk"] in ("medium", "high")


def test_check_url_never_fetches_the_link(monkeypatch):
    import socket

    def no_network(*a, **k):
        raise AssertionError("check_url must not open network connections")

    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    check_url("https://bit.ly/anything")


def test_extract_urls_finds_links_with_and_without_scheme():
    urls = extract_urls("Visit https://a.example/x or www.b.example/y today.")
    assert urls == ["https://a.example/x", "www.b.example/y"]


def test_extract_urls_finds_bare_domains_common_in_scam_sms():
    urls = extract_urls("शुल्क भरें: bit.ly/3abcd और sbi-kyc.top पर जाएं")
    assert urls == ["bit.ly/3abcd", "sbi-kyc.top"]


def test_extract_urls_ignores_email_domains_and_upi_ids():
    assert extract_urls("Mail rahul.k@gmail.com or pay job.pay@okaxis") == []


# --- get_advice --------------------------------------------------------------

@pytest.mark.parametrize("label", LABELS)
@pytest.mark.parametrize("language", LANGUAGES)
def test_advice_exists_for_every_label_and_language(label, language):
    advice = get_advice(label, language)
    assert advice["label"] == label
    assert advice["language"] == language
    assert len(advice["steps"]) >= 2
    assert all(isinstance(s, str) and s.strip() for s in advice["steps"])


@pytest.mark.parametrize("label", [l for l in LABELS if l != "genuine"])
def test_scam_advice_includes_the_national_helpline(label):
    steps = " ".join(get_advice(label, "en")["steps"])
    assert SCAM_HELPLINE in steps


def test_unknown_language_falls_back_to_english():
    assert get_advice("lottery", "ta")["language"] == "en"


def test_unknown_label_is_rejected():
    with pytest.raises(ValueError):
        get_advice("electricity_bill", "en")
