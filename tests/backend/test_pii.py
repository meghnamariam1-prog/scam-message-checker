"""PII masking runs before any text reaches the LLM, translation or the database."""

from app.pii import mask_pii


def test_masks_indian_mobile_numbers():
    out = mask_pii("Call 9876543210 or +91 98765 43210 or +91-9876543210 now")
    assert "9876543210" not in out
    assert "98765 43210" not in out
    assert out.count("[PHONE]") == 3


def test_masks_email_and_upi_ids():
    out = mask_pii("Send to rahul.k@gmail.com or pay rahul99@okaxis")
    assert "[EMAIL]" in out and "[UPI_ID]" in out
    assert "rahul" not in out


def test_masks_pan_aadhaar_and_card_numbers():
    out = mask_pii("PAN ABCDE1234F, Aadhaar 1234 5678 9012, card 4111 1111 1111 1111")
    assert "ABCDE1234F" not in out
    assert "1234 5678 9012" not in out
    assert "4111" not in out
    assert "[PAN]" in out and "[AADHAAR]" in out and "[CARD]" in out


def test_masks_account_and_otp_digits():
    out = mask_pii("Rs debited from a/c ending 4921. Your OTP is 583920")
    assert "4921" not in out and "583920" not in out


def test_keeps_money_amounts_because_they_are_red_flags():
    out = mask_pii("Earn ₹5,000 a day. Rs 14,899 debited. Pay INR 499 fee.")
    assert "₹5,000" in out
    assert "Rs 14,899" in out
    assert "INR 499" in out


def test_keeps_url_domain_and_path_but_drops_query_string():
    out = mask_pii("Click https://hdfc-rewards-update.in/login?user=9876543210&id=77")
    assert "https://hdfc-rewards-update.in/login" in out
    assert "user=" not in out and "9876543210" not in out


def test_email_is_still_masked_when_bare_domains_are_detected():
    out = mask_pii("Write to priya.s@gmail.com and visit bit.ly/x?u=9876543210")
    assert "[EMAIL]" in out and "priya" not in out
    assert "bit.ly/x" in out and "9876543210" not in out


def test_keeps_devanagari_and_hinglish_words():
    text = "आपका खाता बंद हो जाएगा, turant KYC update karein"
    assert mask_pii(text) == text
