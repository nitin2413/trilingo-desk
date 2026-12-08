"""Each row is one issue in five writing styles. Labels precede the translations."""

import json
from pathlib import Path
from random import Random

issues = """Billing|Medium|Charged twice for one order|एक ही ऑर्डर के पैसे दो बार कट गए|একই অর্ডারের টাকা দুবার কেটেছে|Ek order ke paise do baar kat gaye|Ekta order er taka dubar keteche
Billing|Low|I need a GST invoice|मुझे जीएसटी वाला बिल चाहिए|আমার জিএসটি বিল দরকার|Mujhe GST invoice chahiye|Amar GST bill dorkar
Billing|Medium|Payment failed but money was deducted|भुगतान नहीं हुआ पर पैसे कट गए|পেমেন্ট হয়নি অথচ টাকা কেটে গেছে|Payment fail hua par paise kat gaye|Payment hoyni kintu taka kete geche
Billing|Medium|Refund missing after cancellation|रद्द करने के बाद रिफंड नहीं मिला|বাতিল করার পরেও টাকা ফেরত পাইনি|Cancel karne ke baad refund nahi mila|Cancel korar por refund paini
Technical|High|Service is down for the entire team|पूरी टीम के लिए सर्वर बंद है|পুরো দলের জন্য সার্ভার বন্ধ|Sabke liye server down hai|Sobar jonno server down hoyeche
Technical|Medium|App crashes when I open a file|फ़ाइल खोलते ही ऐप बंद हो जाता है|ফাইল খুললেই অ্যাপ বন্ধ হয়ে যায়|File kholte hi app crash hota hai|File khullei app bondho hoye jay
Technical|Low|Download button does nothing|डाउनलोड बटन काम नहीं कर रहा|ডাউনলোড বোতাম কাজ করছে না|Download button kaam nahi karta|Download button kaj korche na
Technical|Medium|Website shows a blank page|वेबसाइट पर खाली पेज दिखता है|ওয়েবসাইটে ফাঁকা পাতা দেখাচ্ছে|Website pe khali page dikh raha hai|Website e faka page dekhachhe
Security|Critical|Someone hacked my account|मेरा खाता हैक हो गया है|আমার অ্যাকাউন্ট হ্যাক হয়েছে|Mera account hack ho gaya hai|Amar account hack hoye geche
Security|Critical|Ransomware encrypted our files|रैनसमवेयर ने हमारी फ़ाइलें लॉक कर दीं|র‍্যানসমওয়্যার আমাদের ফাইল আটকে দিয়েছে|Ransomware ne files lock kar di hain|Ransomware amader file lock koreche
Security|Critical|Unauthorized login from another city|किसी और ने मेरे खाते में लॉगिन किया|অন্য কেউ আমার অ্যাকাউন্টে ঢুকেছে|Kisi aur ne login kiya hai|Onno keu amar account e dhukeche
Security|High|Suspicious phishing email asking for an OTP|संदिग्ध ईमेल में ओटीपी माँगा गया|সন্দেহজনক ইমেলে ওটিপি চাইছে|Fake email mein OTP maang rahe hain|Bhuyo mail e OTP chaichhe
Account|Medium|I forgot my password|मैं पासवर्ड भूल गया हूँ|আমি পাসওয়ার্ড ভুলে গেছি|Main password bhool gaya|Ami password bhule gechi
Account|Medium|Unable to sign in to my account|मैं लॉगिन नहीं कर पा रही हूँ|আমি লগইন করতে পারছি না|Login nahi ho raha hai|Login korte parchhi na
Account|Low|How can I change my phone number?|फ़ोन नंबर कैसे बदलूँ?|ফোন নম্বর কীভাবে বদলাব?|Phone number kaise badlu?|Phone number ki bhabe bodlabo?
Account|Medium|My verification code never arrives|मुझे ओटीपी नहीं मिल रहा|আমার ওটিপি আসছে না|Mera OTP nahi aa raha|Amar OTP asche na
Other|Low|When does your office open?|आपका दफ़्तर कब खुलता है?|আপনাদের অফিস কখন খোলে?|Aapka office kab khulta hai?|Apnader office kokhon khole?
Other|Low|Do you offer training sessions?|क्या आप प्रशिक्षण देते हैं?|আপনারা কি প্রশিক্ষণ দেন?|Kya aap training dete hain?|Apnara ki training den?
Other|Low|Where is your nearest branch?|नज़दीकी शाखा कहाँ है?|কাছের শাখা কোথায়?|Paas wali branch kahan hai?|Kacher branch kothay?
Other|Low|I would like to share feedback|मैं सुझाव देना चाहता हूँ|আমি মতামত জানাতে চাই|Mujhe feedback dena hai|Ami feedback dite chai"""
contexts = """Please help me with this.|कृपया मेरी मदद करें।|দয়া করে আমাকে সাহায্য করুন।|Meri help kar dijiye.|Ektu sahajyo korben.
Can you tell me what to do next?|अब मुझे क्या करना चाहिए?|এখন আমার কী করা উচিত?|Ab mujhe kya karna chahiye?|Ekhon amar ki kora uchit?
This is for our Kolkata office.|यह हमारे कोलकाता दफ़्तर के लिए है।|এটা আমাদের কলকাতা অফিসের জন্য।|Ye hamare Kolkata office ke liye hai.|Eta amader Kolkata office er jonno.
Please reply by email.|जवाब ईमेल पर भेजें।|ইমেলে উত্তর দেবেন।|Email pe jawab bhej dijiye.|Email e uttor deben.
I contacted support yesterday too.|मैंने कल भी संपर्क किया था।|গতকালও যোগাযোগ করেছিলাম।|Kal bhi maine contact kiya tha.|Kal o jogajog korechhilam.
My colleague has the same question.|मेरे साथी का भी यही सवाल है।|আমার সহকর্মীরও একই প্রশ্ন।|Mere colleague ka bhi yahi sawal hai.|Amar colleague er o eki proshno."""
rows = []
rng = Random(82)
for i, line in enumerate(issues.splitlines()):
    category, urgency, *subjects = line.split("|")
    for j, subject in enumerate(subjects):
        for k, context in enumerate(contexts.splitlines()):
            rows.append(
                {
                    "intent": i,
                    "subject": subject,
                    "body": context.split("|")[j],
                    "language": ["English", "Hindi", "Bangla", "Hindi", "Bangla"][j],
                    "script": ["Latin", "Devanagari", "Bengali", "Latin", "Latin"][j],
                    "category": category,
                    "urgency": urgency,
                    "style": ["English", "Hindi", "Bangla", "Hinglish", "Banglish"][j],
                }
            )
rng.shuffle(rows)
for row in rows:
    row["split"] = (
        "test"
        if row["intent"] in (3, 6, 13)
        else "validation"
        if row["intent"] in (1, 5, 17)
        else "train"
    )
Path(__file__).with_name("tickets.json").write_text(
    json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8"
)
