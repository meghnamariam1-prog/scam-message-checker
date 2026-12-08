"""The 7 classes, in the same order as the trained model's output."""

LABELS = ("genuine", "kyc_update", "fake_bank", "fake_job", "lottery", "parcel", "loan")
SCAM_LABELS = tuple(l for l in LABELS if l != "genuine")

DESCRIPTIONS = {
    "genuine": "a normal, legitimate message",
    "kyc_update": "fake KYC / account-update request",
    "fake_bank": "fake bank alert (debit, card block, OTP, reward points)",
    "fake_job": "fake job or work-from-home offer",
    "lottery": "fake lottery, prize or reward win",
    "parcel": "fake parcel, courier or customs fee",
    "loan": "fake instant loan or credit offer",
}
