"""Fixed, reviewed next-step advice. The LLM never writes these steps.

Reporting channels (India):
* 1930 — National Cyber Crime Helpline (call quickly after a fraud).
* cybercrime.gov.in — National Cyber Crime Reporting Portal.
* Sanchar Saathi (Chakshu) — report suspected fraud calls, SMS and WhatsApp messages.
"""

SCAM_HELPLINE = "1930"
LANGUAGES = ("en", "hi", "hinglish")

_COMMON = {
    "en": [
        "Do not click any link or call any number in this message.",
        "Never share your OTP, PIN, CVV or passwords. No bank or company asks for them.",
        "Report it: call 1930 (National Cyber Crime Helpline) or file a complaint at "
        "cybercrime.gov.in. Report the sender on Sanchar Saathi (Chakshu).",
        "If you already paid or shared details, call 1930 and your bank immediately to "
        "block your account or card.",
    ],
    "hi": [
        "इस संदेश में दिए गए किसी भी लिंक पर क्लिक न करें और किसी भी नंबर पर कॉल न करें।",
        "अपना OTP, PIN, CVV या पासवर्ड किसी के साथ साझा न करें। कोई बैंक या कंपनी ये नहीं मांगती।",
        "शिकायत करें: 1930 (राष्ट्रीय साइबर अपराध हेल्पलाइन) पर कॉल करें या cybercrime.gov.in पर "
        "शिकायत दर्ज करें। भेजने वाले की शिकायत संचार साथी (चक्षु) पर करें।",
        "अगर आपने पैसे भेज दिए हैं या जानकारी दे दी है, तो तुरंत 1930 और अपने बैंक को कॉल करके "
        "खाता या कार्ड ब्लॉक कराएं।",
    ],
    "hinglish": [
        "Is message mein diye gaye kisi bhi link par click na karein aur kisi number par call na karein.",
        "Apna OTP, PIN, CVV ya password kisi ke saath share na karein. Koi bank ya company yeh nahi maangti.",
        "Report karein: 1930 (National Cyber Crime Helpline) par call karein ya cybercrime.gov.in par "
        "complaint karein. Sender ko Sanchar Saathi (Chakshu) par report karein.",
        "Agar aapne paise bhej diye hain ya details de di hain, to turant 1930 aur apne bank ko call "
        "karke account ya card block karwayein.",
    ],
}

_SPECIFIC = {
    "kyc_update": {
        "en": "Banks never ask you to update KYC through an SMS or WhatsApp link. Visit your branch or use the official app.",
        "hi": "बैंक कभी भी SMS या WhatsApp लिंक से KYC अपडेट करने को नहीं कहते। अपनी शाखा में जाएं या आधिकारिक ऐप का उपयोग करें।",
        "hinglish": "Bank kabhi bhi SMS ya WhatsApp link se KYC update karne ko nahi kehte. Branch jaayein ya official app use karein.",
    },
    "fake_bank": {
        "en": "Call your bank only on the number printed on your card or its official website, not the number in this message.",
        "hi": "अपने बैंक को केवल कार्ड पर छपे नंबर या आधिकारिक वेबसाइट वाले नंबर पर ही कॉल करें, इस संदेश वाले नंबर पर नहीं।",
        "hinglish": "Apne bank ko sirf card par likhe number ya official website wale number par hi call karein, is message wale number par nahi.",
    },
    "fake_job": {
        "en": "Real employers do not charge you to start work. Do not pay any 'registration', 'deposit' or 'task' money.",
        "hi": "असली नौकरी देने वाले काम शुरू करने के लिए पैसे नहीं मांगते। कोई 'रजिस्ट्रेशन', 'डिपॉज़िट' या 'टास्क' फीस न दें।",
        "hinglish": "Asli employer kaam shuru karne ke liye paise nahi maangte. Koi 'registration', 'deposit' ya 'task' fee na dein.",
    },
    "lottery": {
        "en": "You cannot win a lottery or prize you never entered. Do not pay any 'tax' or 'processing fee' to claim it.",
        "hi": "जिस लॉटरी या इनाम में आपने भाग ही नहीं लिया, उसे आप जीत नहीं सकते। इनाम पाने के लिए कोई 'टैक्स' या 'प्रोसेसिंग फीस' न दें।",
        "hinglish": "Jis lottery ya prize mein aapne hissa hi nahi liya, woh aap jeet nahi sakte. Prize ke liye koi 'tax' ya 'processing fee' na dein.",
    },
    "parcel": {
        "en": "Check delivery status only on the courier's official website or app with your own tracking number. Do not pay 'redelivery' or 'customs' fees through a link.",
        "hi": "डिलीवरी की स्थिति केवल कूरियर की आधिकारिक वेबसाइट या ऐप पर अपने ट्रैकिंग नंबर से जांचें। किसी लिंक से 'री-डिलीवरी' या 'कस्टम' फीस न भरें।",
        "hinglish": "Delivery status sirf courier ki official website ya app par apne tracking number se check karein. Kisi link se 'redelivery' ya 'customs' fee na bharein.",
    },
    "loan": {
        "en": "Borrow only from RBI-registered lenders. Do not pay an upfront fee, and do not let a loan app access your contacts or photos.",
        "hi": "केवल RBI से पंजीकृत संस्थाओं से ही लोन लें। पहले से कोई फीस न दें और किसी लोन ऐप को अपने कॉन्टैक्ट या फोटो की अनुमति न दें।",
        "hinglish": "Sirf RBI-registered lenders se hi loan lein. Pehle se koi fee na dein aur kisi loan app ko contacts ya photos ka access na dein.",
    },
}

_GENUINE = {
    "en": [
        "This message does not look like a scam, but stay careful.",
        "Still, never share your OTP, PIN or passwords with anyone.",
        "If anything feels off, confirm with the sender on a number you already know.",
    ],
    "hi": [
        "यह संदेश धोखाधड़ी जैसा नहीं लगता, फिर भी सावधान रहें।",
        "फिर भी अपना OTP, PIN या पासवर्ड किसी के साथ साझा न करें।",
        "अगर कुछ भी अजीब लगे, तो भेजने वाले से उस नंबर पर बात करके पुष्टि करें जो आपके पास पहले से है।",
    ],
    "hinglish": [
        "Yeh message scam jaisa nahi lagta, phir bhi saavdhaan rahein.",
        "Phir bhi apna OTP, PIN ya password kisi ke saath share na karein.",
        "Agar kuch bhi ajeeb lage, to sender se us number par baat karke confirm karein jo aapke paas pehle se hai.",
    ],
}


def advice_steps(label: str, language: str) -> list:
    if label == "genuine":
        return list(_GENUINE[language])
    return [_SPECIFIC[label][language]] + list(_COMMON[language])
