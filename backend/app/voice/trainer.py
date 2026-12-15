"""
Guided Voice Trainer: original recording scripts (written for Cinesaturn) in 14 categories, with English, Hindi,
Gujarati and code-mixed lines, and a coverage report per profile.

What the trainer does: collects clean, transcribed recordings of one speaker across languages and speaking styles,
so that good reference clips can be prepared for every language. What it does NOT do: it does not train or
fine-tune a model. The recordings are stored as a dataset (audio + transcript + language + style per clip) that a
future fine-tuning engine could read; no such engine is installed.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.voice_studio import VoiceStudioProfile, VoiceStudioRecording

CATEGORIES = [
    ("warmup", "Warm-up", "neutral"), ("everyday", "Everyday sentences", "conversational"),
    ("numbers", "Numbers, dates and times", "neutral"), ("questions", "Questions", "questions"),
    ("narration", "Narration", "narration"), ("instructions", "Step-by-step instructions", "formal"),
    ("safety", "Safety messages", "formal"), ("corporate", "Corporate / presentation", "formal"),
    ("emotion_positive", "Warm and positive", "emotional"), ("emotion_serious", "Serious and calm", "calm"),
    ("energetic", "Energetic / marketing", "energetic"), ("dialogue", "Dialogue lines", "conversational"),
    ("names_terms", "Names and technical terms", "neutral"), ("code_mixed", "Mixed-language lines", "conversational"),
]

# id: (category, language, text). Original sentences; 3-12 s each when read at a natural pace.
PROMPTS = {
    "en-warmup-1": ("warmup", "en", "Good morning. I am reading these lines in my normal, relaxed speaking voice."),
    "en-warmup-2": ("warmup", "en", "The weather is clear today, so the team will start the outdoor work a little earlier."),
    "en-everyday-1": ("everyday", "en", "I left my notebook on the second shelf, next to the blue folder."),
    "en-everyday-2": ("everyday", "en", "We can meet after lunch if the meeting room is free."),
    "en-numbers-1": ("numbers", "en", "The delivery is due on the fourteenth of March at half past three."),
    "en-numbers-2": ("numbers", "en", "Batch number 2048 passed all twelve checks with a score of ninety-six percent."),
    "en-questions-1": ("questions", "en", "Have you checked the pressure gauge before opening the valve?"),
    "en-questions-2": ("questions", "en", "Which route should we take if the main road is closed?"),
    "en-narration-1": ("narration", "en", "Long before the factory opened, this valley was known for its quiet rivers and green fields."),
    "en-narration-2": ("narration", "en", "Every change begins with a small decision, made by someone who chose to look a little closer."),
    "en-instructions-1": ("instructions", "en", "First, switch off the main power. Then lock the isolator and attach your personal tag."),
    "en-safety-1": ("safety", "en", "Stop work immediately if you notice a gas smell, and report it to your supervisor."),
    "en-corporate-1": ("corporate", "en", "This quarter, our teams reduced waste by eighteen percent while keeping every delivery on time."),
    "en-emotion_positive-1": ("emotion_positive", "en", "Thank you all for your hard work. This success truly belongs to every one of you."),
    "en-emotion_serious-1": ("emotion_serious", "en", "Today we remember why these rules exist, and the people they are meant to protect."),
    "en-energetic-1": ("energetic", "en", "It is faster, lighter and easier to use than ever before. Try it today!"),
    "en-dialogue-1": ("dialogue", "en", "Wait, are you sure? I thought the inspection was scheduled for tomorrow."),
    "en-names_terms-1": ("names_terms", "en", "The hydrogen sulphide detector, model GX-7, must be calibrated every ninety days."),
    "hi-warmup-1": ("warmup", "hi", "नमस्ते। ये पंक्तियाँ मेरी सामान्य आवाज़ में रिकॉर्ड हो रही हैं।"),
    "hi-everyday-1": ("everyday", "hi", "आज दोपहर को बारिश हो सकती है, इसलिए छाता साथ रखना।"),
    "hi-everyday-2": ("everyday", "hi", "मेरी चाबियाँ मेज़ पर नीली फ़ाइल के पास रखी हैं।"),
    "hi-numbers-1": ("numbers", "hi", "माल की डिलीवरी चौदह मार्च को साढ़े तीन बजे होगी।"),
    "hi-questions-1": ("questions", "hi", "क्या आपने वाल्व खोलने से पहले दबाव गेज देखा था?"),
    "hi-narration-1": ("narration", "hi", "कारखाना बनने से बहुत पहले, यह घाटी अपनी शांत नदियों और हरे खेतों के लिए जानी जाती थी।"),
    "hi-instructions-1": ("instructions", "hi", "पहले मुख्य बिजली बंद करें। फिर आइसोलेटर पर ताला लगाएँ और अपना टैग लगाएँ।"),
    "hi-safety-1": ("safety", "hi", "अगर आपको गैस की गंध आए तो तुरंत काम रोकें और अपने सुपरवाइज़र को बताएँ।"),
    "hi-corporate-1": ("corporate", "hi", "इस तिमाही में हमारी टीमों ने हर डिलीवरी समय पर रखते हुए कचरा अठारह प्रतिशत घटाया।"),
    "hi-emotion_positive-1": ("emotion_positive", "hi", "आप सबकी मेहनत के लिए धन्यवाद। यह सफलता आप सभी की है।"),
    "hi-emotion_serious-1": ("emotion_serious", "hi", "आज हम याद करते हैं कि ये नियम क्यों बने हैं, और किनकी रक्षा के लिए हैं।"),
    "hi-energetic-1": ("energetic", "hi", "यह पहले से तेज़, हल्का और आसान है। आज ही आज़माइए!"),
    "hi-dialogue-1": ("dialogue", "hi", "रुको, क्या तुम्हें पक्का पता है? मुझे लगा था कि निरीक्षण कल है।"),
    "gu-warmup-1": ("warmup", "gu", "નમસ્તે. આ પંક્તિઓ મારા સામાન્ય અવાજમાં રેકોર્ડ થઈ રહી છે."),
    "gu-everyday-1": ("everyday", "gu", "આજે બપોરે વરસાદ પડી શકે છે, એટલે છત્રી સાથે રાખજો."),
    "gu-everyday-2": ("everyday", "gu", "મારી ચાવીઓ ટેબલ પર વાદળી ફાઇલની પાસે મૂકેલી છે."),
    "gu-numbers-1": ("numbers", "gu", "માલની ડિલિવરી ચૌદ માર્ચે સાડા ત્રણ વાગ્યે થશે."),
    "gu-questions-1": ("questions", "gu", "શું તમે વાલ્વ ખોલતાં પહેલાં દબાણ ગેજ જોયું હતું?"),
    "gu-narration-1": ("narration", "gu", "કારખાનું બન્યું તેના ઘણા સમય પહેલાં, આ ખીણ તેની શાંત નદીઓ અને લીલાં ખેતરો માટે જાણીતી હતી."),
    "gu-instructions-1": ("instructions", "gu", "પહેલાં મુખ્ય વીજળી બંધ કરો. પછી આઇસોલેટર પર તાળું મારો અને તમારો ટેગ લગાવો."),
    "gu-safety-1": ("safety", "gu", "જો તમને ગેસની ગંધ આવે તો તરત કામ બંધ કરો અને તમારા સુપરવાઇઝરને જાણ કરો."),
    "gu-corporate-1": ("corporate", "gu", "આ ત્રિમાસિકમાં અમારી ટીમોએ દરેક ડિલિવરી સમયસર રાખીને કચરો અઢાર ટકા ઘટાડ્યો."),
    "gu-emotion_positive-1": ("emotion_positive", "gu", "તમારી મહેનત માટે આપ સૌનો આભાર. આ સફળતા તમારા બધાની છે."),
    "gu-emotion_serious-1": ("emotion_serious", "gu", "આજે આપણે યાદ કરીએ છીએ કે આ નિયમો શા માટે બન્યા છે."),
    "gu-energetic-1": ("energetic", "gu", "તે પહેલાં કરતાં ઝડપી, હલકું અને વાપરવામાં સરળ છે. આજે જ અજમાવો!"),
    "gu-dialogue-1": ("dialogue", "gu", "ઊભા રહો, તમને ખાતરી છે? મને લાગ્યું કે તપાસ કાલે છે."),
    "mix-hi-1": ("code_mixed", "hi", "आज की meeting में हम new safety procedure discuss करेंगे।"),
    "mix-hi-2": ("code_mixed", "hi", "Report submit करने से पहले सारे numbers एक बार check कर लेना।"),
    "mix-gu-1": ("code_mixed", "gu", "આજે આપણે new safety procedure વિશે discuss કરીશું."),
    "mix-gu-2": ("code_mixed", "gu", "Report submit કરતાં પહેલાં બધા numbers એક વાર check કરી લેજો."),
}
TARGET_SECONDS = {"reference": 10, "good": 60, "extended": 300}   # per language, of accepted recordings


def scripts(language: str | None = None) -> dict:
    cats = {c: {"id": c, "label": label, "style": style} for c, label, style in CATEGORIES}
    items = [{"id": pid, "category": c, "language": lang, "text": t, "style": cats[c]["style"]}
             for pid, (c, lang, t) in PROMPTS.items() if language in (None, lang)]
    return {"categories": list(cats.values()), "prompts": items, "targets": TARGET_SECONDS}


def prompt(prompt_id: str) -> dict | None:
    if prompt_id not in PROMPTS:
        return None
    c, lang, t = PROMPTS[prompt_id]
    return {"id": prompt_id, "category": c, "language": lang, "text": t,
            "style": next(s for cid, _, s in CATEGORIES if cid == c)}


def progress(db: Session, p: VoiceStudioProfile) -> dict:
    recs = db.scalars(select(VoiceStudioRecording).where(VoiceStudioRecording.profile_id == p.id,
                                                        VoiceStudioRecording.status.in_(["ok", "warning"]))).all()
    done = {r.prompt_id for r in recs if r.prompt_id}
    per_lang: dict[str, dict] = {}
    for pid, (c, lang, _t) in PROMPTS.items():
        row = per_lang.setdefault(lang, {"prompts": 0, "recorded": 0, "seconds": 0.0, "categories": set(), "covered": set()})
        row["prompts"] += 1
        row["categories"].add(c)
        if pid in done:
            row["recorded"] += 1
            row["covered"].add(c)
    for r in recs:
        if r.language in per_lang:
            per_lang[r.language]["seconds"] = round(per_lang[r.language]["seconds"] + r.duration_s, 1)
    out = {}
    for lang, row in per_lang.items():
        secs = row["seconds"]
        level = ("extended" if secs >= TARGET_SECONDS["extended"] else "good" if secs >= TARGET_SECONDS["good"]
                 else "reference" if secs >= TARGET_SECONDS["reference"] else "not enough")
        out[lang] = {"prompts": row["prompts"], "recorded": row["recorded"], "seconds": secs, "level": level,
                     "missing_categories": sorted(row["categories"] - row["covered"])}
    return {"languages": out, "recorded_prompt_ids": sorted(done)}
