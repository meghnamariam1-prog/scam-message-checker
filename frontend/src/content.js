// Static text and examples. All examples are made up: no real numbers or links.

export const LABELS = {
  genuine: { name: "Looks genuine", short: "Genuine" },
  kyc_update: { name: "Fake KYC update", short: "KYC" },
  fake_bank: { name: "Fake bank alert", short: "Bank" },
  fake_job: { name: "Fake job offer", short: "Job" },
  lottery: { name: "Fake lottery or prize", short: "Lottery" },
  parcel: { name: "Fake parcel or courier fee", short: "Parcel" },
  loan: { name: "Fake loan offer", short: "Loan" },
};

export const SCALE = [
  { key: "safe", label: "Safe" },
  { key: "probably_fine", label: "Probably fine" },
  { key: "careful", label: "Be careful" },
  { key: "likely_scam", label: "Likely scam" },
  { key: "scam", label: "Scam" },
];

// Same order as the backend's signals.
export const CHECKS = [
  { key: "classifier", name: "Pattern match" },
  { key: "urgency", name: "Pressure" },
  { key: "link", name: "Link" },
  { key: "money", name: "Money" },
  { key: "secrets", name: "OTP / PIN" },
  { key: "phone", name: "Phone number" },
  { key: "prize", name: "Prize or reward" },
  { key: "ai_review", name: "AI review" },
];

export const CHECK_GROUPS = [
  { title: "Words", note: "How it talks to you", checks: [
    ["Pressure", "Deadlines, threats to block your account, “today only”"],
    ["Prize or reward", "Lotteries, cashback or gifts you never entered for"],
  ] },
  { title: "Money", note: "What it wants from you", checks: [
    ["Money", "Fees, deposits or payments to unlock something"],
    ["OTP / PIN", "Requests for an OTP, PIN, CVV or password"],
  ] },
  { title: "Contact", note: "Where it sends you", checks: [
    ["Link", "Look-alike bank names, shorteners, risky domain endings. Never opened"],
    ["Phone number", "Asks you to call or message an unknown number"],
  ] },
  { title: "AI", note: "Two independent reads", checks: [
    ["Pattern match", "Our model, trained on Hindi, English and Hinglish scams"],
    ["AI review", "A language model explains the red flags and double-checks the label"],
  ] },
];

export const SCAM_TYPES = [
  { key: "kyc_update", icon: "id", line: "Your KYC is pending. Update today or your account will be blocked.",
    example: "Dear customer, your SBI account will be blocked today. Update KYC now at sbi-kyc-verify.top/login" },
  { key: "fake_bank", icon: "bank", line: "Rs 14,899 debited. If not you, call this number to reverse it.",
    example: "Rs 14,899 has been debited from your HDFC a/c. If not done by you, call 9000000000 immediately to block your card." },
  { key: "fake_job", icon: "briefcase", line: "Work from home, earn ₹5,000 a day. Pay a small registration fee.",
    example: "Work from home job! Earn ₹5,000 daily by liking videos. Pay Rs 499 registration to start today." },
  { key: "lottery", icon: "gift", line: "Congratulations! You won ₹25 lakh. Pay the processing fee to claim.",
    example: "Congratulations! You won the KBC lottery of Rs 25,00,000. Pay Rs 999 processing fee to claim your prize." },
  { key: "parcel", icon: "box", line: "Your parcel is held at customs. Pay ₹49 to release it.",
    example: "Aapka parcel customs mein ruka hai. Rs 49 fee bharein: bit.ly/parcel-fee-in" },
  { key: "loan", icon: "coins", line: "Instant ₹5 lakh loan approved. No documents needed.",
    example: "Aapko 5 lakh ka instant loan approve hua hai, abhi apply karein bina documents. Processing fee sirf Rs 999." },
];

export const EXAMPLES = [
  { label: "Fake KYC", text: SCAM_TYPES[0].example },
  { label: "Parcel (Hinglish)", text: SCAM_TYPES[4].example },
  { label: "Normal message", text: "Hi, are we still meeting for lunch tomorrow at 1? I'll book the table." },
];

export const SUGGESTIONS = {
  scam: [
    "I already clicked the link. What now?",
    "Why is this a scam?",
    "I shared my OTP. What should I do?",
    "How do I report this?",
  ],
  safe: [
    "Why do you think this is safe?",
    "What should I still watch out for?",
    "How can I confirm it's really from them?",
  ],
};
