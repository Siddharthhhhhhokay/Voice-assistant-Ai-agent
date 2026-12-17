"""Who and where: name, email, city and cuisine, for English, Hindi and Hinglish.

Deterministic, no network. The rule throughout: when it is not clear, return None so the agent asks,
because a wrong name or address can end up on a real booking.
"""
import re
import unicodedata
from typing import Optional

from backend.booking.seed import CITIES, CUISINES


def _nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


# ---------------------------------------------------------------- email
EMAIL_FIND = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TLD = r"(?:com|in|org|net|co|edu|io|ac|gov|ai|dev|app|me)"
_DEVANAGARI_EMAIL = [  # speech-to-text often writes spoken addresses in Devanagari
    (r"(?:एट|ऐट|एेट|अट)\s*(?:द|दी|दि|थे)?\s*रेट(?:\s+ऑफ)?", " at the rate "), (r"जी\s?मेल", "gmail"), (r"याहू", "yahoo"),
    (r"हॉटमेल", "hotmail"), (r"आउटलुक", "outlook"), (r"डॉट", " dot "), (r"कॉम", "com"), (r"अंडरस्कोर", " underscore "),
    (r"डैश|हाइफन", " dash "), (r"(?<=dot  )इन", "in"), (r"एग्जांपल|एग्ज़ाम्पल|एक्जाम्पल", "example"),
]
_CONNECT = {"dot": ".", "underscore": "_", "dash": "-", "hyphen": "-", "minus": "-", "plus": "+", ".": ".", "_": "_", "-": "-"}
_DIGIT_WORDS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine".split())}
_EMAIL_STOP = set("""is hai he email e-mail mail mails gmail id address my mera meri mere it it's its it’s to on and aur send at the ye yeh
 use par pe ko yes yeah yep sure haan han ok okay so um uh umm hmm name naam that's thats that’s that would be under for likho likh lijiye will
 note down please ji as or ya with here hi hello have take contact write type i'll i use sorry no not nahi actually me mujhe apna wala ka ki ke
 bhej bhejo dena do hain likhiye likhna likhen likhein likhlo note kar karo karein send book table put""".split())


def _local_part(left: str, spoken: bool):
    """Reads the part before '@' backwards. Returns (start index in left, local part) or None."""
    toks = [(m.start(), m.group(0)) for m in re.finditer(r"\S+", left)]
    parts, start, words, after_connector, lower_seen = [], None, 0, False, False
    spoken_words = 3 if spoken else 1
    for idx in range(len(toks) - 1, -1, -1):
        pos, tok = toks[idx]
        low = tok.lower()
        if low in _CONNECT:
            if not parts and low in ("-", "."):
                break
            parts.insert(0, _CONNECT[low])
            after_connector = True
            continue
        if parts and tok[-1] in ",;:!?।.":  # previous clause
            break
        if not after_connector and low in _EMAIL_STOP:
            break
        m = re.search(r"[A-Za-z0-9_.+\-]+$", tok)
        if not m:
            break
        piece = m.group(0)
        if re.fullmatch(r"[A-Za-z](?:-[A-Za-z]){2,}", piece):  # r-a-h-u-l
            piece = piece.replace("-", "")
        short = len(piece) == 1 or piece.isdigit()
        if spoken and low in _DIGIT_WORDS:
            piece, short = _DIGIT_WORDS[low], True
        if not after_connector and not short:
            if words >= spoken_words or (parts and not spoken and words):
                break
            if lower_seen and piece[0].isupper():  # "Priya Nair priya at ...": the name ended, the address began
                break
        if not spoken and parts and not after_connector:
            break
        if not short:
            words += 0 if after_connector else 1
            lower_seen = lower_seen or piece[0].islower()
        parts.insert(0, piece)
        start, after_connector = pos + m.start(), False
        if m.start() > 0:  # something like "(abc": the address begins inside this token
            break
    local = "".join(parts)
    if start is None:
        return None
    if after_connector:
        local = re.sub(r"^[._+\-]+", "", local)
    return (start, local) if re.search(r"[A-Za-z0-9]", local) else None


def _domain(right: str):
    """Reads the domain at the start of `right`. Returns (end index, domain) or None."""
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9-]*)", right)
    if not m:
        return None
    host, end, labels = m.group(1), m.end(), []
    while True:
        rest = right[end:]
        n = re.match(r"\.([A-Za-z][A-Za-z0-9-]*)", rest) or re.match(r"\s+dot\s+([A-Za-z][A-Za-z0-9-]*)", rest, re.I)
        if not n and not labels:  # "gmail . com"; never after a full domain, where '.' ends the sentence
            n = re.match(rf"\s*\.\s*({_TLD})\b", rest, re.I)
        if not n:
            break
        labels.append(n.group(1))
        end += n.end()
    if not labels:
        if host.lower() != "gmail":
            return None
        labels = ["com"]
    return end, ".".join([host] + labels)


def split_email(text: str):
    """(text without any email address, the email in lower case or None). With several addresses the last one wins."""
    s = _nfc(text)
    for pat, rep in _DEVANAGARI_EMAIL:
        s = re.sub(_nfc(pat), rep, s)
    s = re.sub(r"\bg\s+mail\b", "gmail", s, flags=re.I)
    mark = "\x00"  # a spoken "@"
    s = re.sub(r"\s*\bat\s*(?:the|d|da|de|dee|di)?\s*rate\b(?:\s+of\b)?\s*", mark, s, flags=re.I)
    s = re.sub(rf"\s+at\s+(?=[A-Za-z][\w-]*(?:\s+dot\s+|\s*\.\s?)(?:[A-Za-z-]+(?:\s+dot\s+|\.))?{_TLD}\b)", mark, s, flags=re.I)
    s = re.sub(r"\s+at\s+(?=gmail\b)", mark, s, flags=re.I)
    found, pos = None, 0
    while True:
        m = re.compile("[@\x00]").search(s, pos)
        if not m:
            break
        left, right = s[: m.start()], s[m.end():]
        dom, loc = _domain(right), _local_part(left, spoken=m.group(0) == mark)
        email = f"{loc[1]}@{dom[1]}".lower() if dom and loc else None
        if email and EMAIL_FIND.fullmatch(email):
            found = email
            s = left[: loc[0]] + " , " + right[dom[0]:]
            pos = loc[0] + 3
        else:
            pos = m.end()
    return (s.replace(mark, " at the rate "), found) if found else (text, None)


def extract_email(text: str) -> Optional[str]:
    return split_email(text)[1]


# ---------------------------------------------------------------- city
_CITY_ALIASES = {
    "bombay": "mumbai", "bengaluru": "bangalore", "bangaluru": "bangalore", "bengalore": "bangalore", "banglore": "bangalore",
    "dilli": "delhi", "dehli": "delhi", "calcutta": "kolkata", "madras": "chennai", "poona": "pune", "hydrabad": "hyderabad",
    "indor": "indore", "amdavad": "ahmedabad", "ahemdabad": "ahmedabad",
    "इंदौर": "indore", "इन्दौर": "indore", "मुंबई": "mumbai", "मुम्बई": "mumbai", "बॉम्बे": "mumbai", "बंबई": "mumbai",
    "दिल्ली": "delhi", "देल्ही": "delhi", "बैंगलोर": "bangalore", "बैंगलौर": "bangalore", "बंगलौर": "bangalore", "बंगलोर": "bangalore",
    "बेंगलुरु": "bangalore", "बेंगलुरू": "bangalore", "बंगलुरु": "bangalore", "बेंगलोर": "bangalore", "पुणे": "pune", "पूना": "pune", "पुने": "pune",
    "जयपुर": "jaipur", "हैदराबाद": "hyderabad", "हैद्राबाद": "hyderabad", "चेन्नई": "chennai", "मद्रास": "chennai",
    "कोलकाता": "kolkata", "कलकत्ता": "kolkata", "अहमदाबाद": "ahmedabad",
}
_CITY_MAP = {_nfc(k): v for k, v in {**{c: c for c in CITIES}, **_CITY_ALIASES}.items() if v in CITIES}
_CITY_RE = re.compile("|".join((rf"\b{k}\b" if k.isascii() else k) for k in sorted(_CITY_MAP, key=len, reverse=True)))
_NEG_BEFORE = re.compile(r"(?:\bnot|\binstead of|\brather than|\bisn't)\s+(?:in\s+|at\s+)?(?:new\s+)?$")
_NEG_AFTER = re.compile(_nfc(r"\s*(?:mein\s+|me\s+|में\s+)?(?:nahi|nahin|nai|नहीं|नही|ki jagah|ke bajay|ke bajaye|की जगह|के बजाय)(?![\wऀ-ॿ])"))


def extract_city(text: str) -> Optional[str]:
    t = _nfc(split_email(text)[0]).lower()
    kept, weak = [], []
    for m in _CITY_RE.finditer(t):
        if _NEG_BEFORE.search(t[: m.start()]) or _NEG_AFTER.match(t[m.end():]):
            continue
        (weak if re.search(r"\bfrom\s+$", t[: m.start()]) else kept).append(_CITY_MAP[m.group(0)])
    return (kept or weak or [None])[-1]


# ---------------------------------------------------------------- cuisine
# cuisines people ask for that no seed restaurant serves: recognised so the agent can say so instead of ignoring them
ASKABLE_CUISINES = ["sushi", "pizza", "italian", "thai", "mexican", "japanese", "korean", "burger", "seafood", "vegan", "steak", "french"]
_DEVANAGARI_CUISINES = {
    "नॉर्थ इंडियन": "north indian", "उत्तर भारतीय": "north indian", "साउथ इंडियन": "south indian", "दक्षिण भारतीय": "south indian",
    "चाइनीज": "chinese", "चाइनीज़": "chinese", "चायनीज": "chinese", "सीफूड": "seafood", "सी फूड": "seafood", "सी-फूड": "seafood",
    "इटालियन": "italian", "इटैलियन": "italian", "कॉन्टिनेंटल": "continental", "राजस्थानी": "rajasthani", "हैदराबादी": "hyderabadi",
    "स्ट्रीट फूड": "street food", "मल्टी कुजीन": "multi-cuisine", "मल्टी कुज़ीन": "multi-cuisine",
    "पिज़्ज़ा": "pizza", "पिज्जा": "pizza", "सुशी": "sushi",
}


def extract_cuisine(text: str) -> Optional[str]:
    t = _nfc(split_email(text)[0]).lower()  # an address like sushila@... must not count as a cuisine
    for c in CUISINES + ASKABLE_CUISINES:
        if re.search(rf"\b{re.escape(c).replace('-', '[- ]').replace(chr(92) + '[- ]', '[- ]')}\b", t):
            return c
    for dv, c in _DEVANAGARI_CUISINES.items():
        if _nfc(dv) in t:
            return c
    return None


# ---------------------------------------------------------------- names
_STOP_TEXT = """
a an the and or but if so as at by for from in into of off on out to up with without about around before after until till than then
i me my mine myself we us our ours you your yours he him his she her hers it its they them their this that these those here there
am is are was were be been being do does did done doing have has had having will would shall should can could might must may
im ill id ive its thats lets dont cant wont didnt isnt whats hes shes were theyre youre
who what when where which why how whose whom whatever whenever whichever anything something nothing everything anyone someone nobody
yes yeah yep yup ya no nope nah not never ok okay sure fine good great perfect nice cool awesome lovely excellent right correct confirm confirmed
alright absolutely definitely certainly exactly works work sounds sound please plz thanks thank thankyou sorry pardon hello hi hey bye welcome
um uh umm hmm hm er erm oh ah well like just only also too very really actually maybe perhaps probably still already again now later soon
honestly basically anyway anyways instead rather else other another different same one's
ahead back over under
want wants wanted need needs like love prefer try trying tried go goes going gone come comes coming get gets getting got give gives given
take takes taking make makes making made put puts keep keeps save saved say says said tell told ask asked asking call called calling
let see look looks looking think thinking guess know wait hold stop start change changed cancel cancelled update correct fix wrong repeat check
checking find found use using show help talk speak speaking spell spelled spelling write written type typing enter leave skip mean meant
hoping wondering planning wanting interested ready free available happy bringing booking book booked reserve reserved reservation order
table tables seat seats seating restaurant restaurants hotel place dinner lunch breakfast brunch meal food eat eating drinks snack party
people person persons guest guests pax adults adult kids kid child children friends friend family folks couple group members member
wife husband son daughter mother father mom dad brother sister boss team everyone everybody birthday anniversary
name names naam email mail address phone number city town date day days time times hour hours minute minutes week weeks weekend weekday month year
today tonight tomorrow yesterday morning afternoon evening night noon midnight next last first second third early late earlier past half quarter
pm oclock o'clock ish
monday tuesday wednesday thursday friday saturday sunday mon tue tues wed thu thurs fri sat january february march july august september
october november december feb mar apr jun jul aug sep sept oct nov dec christmas xmas diwali holi eve
zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty
thirty forty fifty hundred both few some any many much more most less all each every none big small new old near nearby
veg vegetarian nonveg non-veg vegan vegetarians indian allergic hungry busy running full quiet outdoor indoor window inside outside
sushi pizza thai mexican japanese korean burger steak french italian chinese seafood continental rajasthani hyderabadi north south street multi cuisine
under dot com gmail yahoo robot bot agent assistant human sir madam ma'am maam dude bro guys man buddy
mr mrs ms miss dr prof shri smt shree
mera meri mere mujhe mujhko main mai mein hum ham humein hume humko hamara hamare aap aapka aapko aapke tum tumhara tu uska unka iska apna apne apni
hai hain he ho hoon hu hun hoga hogi honge tha thi the ka ki ke ko se pe par tak aur ya lekin magar bhi hi to toh na nahi nahin nai mat haan han haa ha
ji jee theek thik bilkul sahi achha accha acha chalo chal arre are arey bhai bhaiya yaar yar didi bas ab abhi phir fir wala wali wale waise
kar karo kare karein karen karna karni karke karwa karwana karwao karva karvana karvani kardo kardijiye kijiye kijiyega kariye karega karunga karungi
do de dena denge dijiye dijiyega dedo lo le lena lelo lijiye rakh rakho rakhna rakhiye rakhdo rakhein likh likho likhna likhiye likhdo daal dal dalo daalo
bata batao bataiye batana bol bolo boliye bolna bolta bolti bolo raha rahi rahe rha rhi baat sun suno suniye dekho dekh dekhna badal badlo badalna badalkar
chahiye chaiye chahie chahte chahta chahti milega milegi sakta sakte sakti jayega jaye jayega aana aayenge aa rahega rahegi hua hui gaya gayi galat pura poora
kya kaun kaunsa kaunsi kis kiska kiske kaise kaisa kab kahan kitne kitna kuch koi kyun kyu jo jis woh wo vo ye yeh yahi wahi yahan wahan isko usko is us
table log logo logon jan dost dosto doston ghar khana khane biwi pati beta beti mummy papa
aaj kal parso parson subah dopahar shaam sham raat din hafte hafta mahine tarikh tareekh baje bje samay waqt agle agla agli pichle pehle pehla dusra dusri doosra
somvar mangalvar budhvar guruvar shukravar shanivar ravivar itwar itvar shaniwar raviwar somwar budhwar shukrawar guruwar mangalwar
ek teen tin char chaar paanch panch chhe che chhah saat aath nau das gyarah barah bees saade sadhe sawa paune dedh dhai
shukriya dhanyavad dhanyawad namaste namaskar rehne rahne ruko rukiye rukna jaldi zara thoda bahut
system admin override user confirmation null none test
"""
_STOP_HI = """
है हैं हूँ हूं हो होगा होगी होंगे था थी थे मेरा मेरी मेरे मुझे मुझको मैं हम हमें हमको हमारा हमारे हमारी आप आपका आपको आपके तुम उसका उनका इसका अपना अपने अपनी
का की के को से में पे पर तक और या लेकिन मगर भी ही तो ना न नहीं नही मत हाँ हां हा जी ठीक बिल्कुल बिलकुल सही अच्छा चलो अरे भाई भैया यार दीदी बस अब अभी फिर वाला वाली वाले
कर करो करें करे करना करनी करके करवा करवाना करवानी कीजिए कीजिये कीजिएगा करिए दो दे देना दें दीजिए दीजिये दीजिएगा लो ले लेना लीजिए लीजिये रख रखो रखना रखिए रखें रखिएगा लिख लिखो लिखना
लिखिए लिखें लिखिएगा डाल डालो डालिए बता बताओ बताइए बताना बोल बोलो बोलिए बोलना रहा रही रहे बात सुनो सुनिए देखो देखिए बदल बदलो बदलना बदलकर चाहिए चाहते चाहता चाहती मिलेगा मिलेगी
सकता सकते सकती जाएगा गलत ग़लत पूरा क्या कौन कौनसा किस किसका किसके कैसे कैसा कब कहाँ कहां कितने कितना कुछ कोई क्यों जो वह वो यह ये यही वही यहाँ यहां वहाँ वहां इसको उसको इस उस
नाम नेम ईमेल मेल आईडी एड्रेस फोन नंबर शहर तारीख समय टाइम डेट बुक बुकिंग बुकिंग्स टेबल रिजर्वेशन रिज़र्वेशन सीट रेस्टोरेंट रेस्टोरेंट्स होटल जगह खाना खाने डिनर लंच लोग लोगों लोगो जन मेहमान दोस्त दोस्तों
परिवार फैमिली पत्नी पति बेटा बेटी लिए आज कल परसों सुबह दोपहर शाम रात दिन हफ्ते हफ़्ते हफ्ता महीने बजे बज अगले अगला अगली पिछले पहले पहला दूसरा दूसरी दूसरे
सोमवार मंगलवार बुधवार गुरुवार गुरूवार बृहस्पतिवार वीरवार शुक्रवार शनिवार रविवार इतवार मंडे ट्यूसडे ट्यूज़डे वेडनेसडे थर्सडे फ्राइडे फ्रायडे सैटरडे सैटर्डे संडे
जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर सितम्बर अक्टूबर नवंबर नवम्बर दिसंबर दिसम्बर दिवाली होली
एक तीन चार पांच पाँच छह छः छे सात आठ नौ दस ग्यारह बारह पंद्रह बीस पच्चीस तीस साढ़े सवा पौने डेढ़ ढाई
कन्फर्म कंफर्म कैंसल कैंसिल रद्द ओके यस नो हेलो हैलो नमस्ते नमस्कार धन्यवाद शुक्रिया थैंक्यू प्लीज प्लीज़ सॉरी सर मैडम श्री श्रीमती मिस्टर मिसेज डॉक्टर
शाकाहारी वेज नॉनवेज भूखा भूखे चाइनीज चाइनीज़ इटालियन पिज़्ज़ा पिज्जा सुशी साउथ नॉर्थ इंडियन राजस्थानी हैदराबादी
रहने रुको रुकिए रुकिये जल्दी ज़रा जरा थोड़ा बहुत माफ़ माफ करूँ करूं खाली
"""
_STOP = {_nfc(w) for w in (_STOP_TEXT + _STOP_HI).split()} | {_nfc(k) for k in _CITY_MAP}
_MONTH_NAMES = {"april", "june", "may", "jan"}  # also first names
_STOP |= {"jan"}
_STOP -= {"april", "june"}
_SURNAMES = {"das", "दास", "kar", "dey", "jain"}  # fine after a first name ("Sujata Das")
_TITLES = {_nfc(w) for w in "mr mrs ms miss dr prof shri smt shree sir madam श्री श्रीमती मिस्टर मिसेज डॉक्टर".split()}
_NEG = {_nfc(w) for w in "not nahi nahin nai नहीं नही".split()}
_NAME_CUES = {_nfc(w) for w in ("name", "name's", "naam", "नाम", "नेम")}
_POST = {_nfc(w) for w in "se pe par mein me से पे पर में".split()}
_TOKEN = re.compile(r"[A-Za-zÀ-ɏऀ-ॣॱ-ॿ]+(?:['’\-][A-Za-zÀ-ɏऀ-ॣॱ-ॿ]+)*['’]?|\d+(?:[:.]\d+)?|[^\s\w]")


class _Toks:
    def __init__(self, text: str):
        text = re.sub(r"\b(mr|mrs|ms|dr|prof|smt)\.", r"\1", text, flags=re.I)
        text = re.sub(r"\b([B-HJ-Z])\.(?=\s*[A-Z])", r"\1 ", text)  # "R. Kumar"
        self.raw = [m.group(0) for m in _TOKEN.finditer(text)]
        self.low = [_nfc(t.lower().replace("’", "'")) for t in self.raw]
        self.n = len(self.raw)

    def word(self, i):
        return 0 <= i < self.n and self.raw[i][0].isalpha()

    def cap(self, i):
        return self.word(i) and (self.raw[i][0].isupper() or not self.raw[i][0].isascii())

    def digit(self, i):
        return 0 <= i < self.n and self.raw[i][0].isdigit()

    def stop(self, i):
        """True for anything that cannot be part of a name at this position."""
        if not self.word(i):
            return True
        w = self.low[i]
        if w.endswith("'s") or w.endswith("'"):
            return True
        if len(w) == 1 and w.isascii():  # an initial: "R Kumar"
            return not (self.raw[i].isupper() and w not in "ai" and (self._plain(i + 1) or self._plain(i - 1)))
        if w in _SURNAMES and i > 0 and self._plain(i - 1) and not self._unit(i + 1) and (w != "kar" or self.raw[i][0].isupper()):
            return False
        if w in _MONTH_NAMES and w != "jan":
            if self.digit(i - 1) or self.digit(i + 1) or (w == "may" and not self.raw[i][0].isupper()):
                return True
            return w == "may" and self.word(i + 1) and self.low[i + 1] in ("i", "we", "be")
        return w in _STOP or w in _NAME_CUES or bool(re.search(r"'(?:m|re|ll|ve|d|t)$", w))

    def _plain(self, i):
        return self.word(i) and len(self.low[i]) > 1 and self.low[i] not in _STOP and not self.low[i].endswith("'s")

    def _unit(self, i):
        return 0 <= i < self.n and self.low[i] in {_nfc(w) for w in "baje log logo logon people बजे लोग लोगों".split()}

    def run(self, i):
        """The name starting exactly at i, as (start, end), or None. At most three words; ends where capitals end."""
        if self.stop(i):
            return None
        j, caps = i + 1, self.cap(i)
        while not self.stop(j) and not (caps and not self.cap(j)):
            j += 1
        return (i, j) if j - i <= 3 else None

    def run_back(self, i):
        """The name ending exactly at i."""
        if self.stop(i):
            return None
        j, caps = i, self.cap(i)
        while not self.stop(j - 1) and not (caps and not self.cap(j - 1)):
            j -= 1
        return (j, i + 1) if i + 1 - j <= 3 else None

    def is_cap(self, r):
        return bool(r) and self.cap(r[0])

    def show(self, r):
        out = []
        for w in self.raw[r[0]: r[1]]:
            out.append(re.sub(r"(^|['’\-])([a-z])", lambda m: m.group(1) + m.group(2).upper(), w) if w.islower() else w)
        return " ".join(out)


_FILL = {_nfc(w) for w in """is was as be to would should will with hai he hain ye yeh it's its that's the of ka ki hoga hogi rakho rakhna rakh likho likhna likh
 to toh it i'm im this just simply under mera mere है हैं होगा ये यह तो का मेरा : - = " um uh umm changed change kar do""".split()} | _TITLES


def _forward(t: _Toks, i: int, commas: bool = False):
    """First name after position i, skipping a few fillers and anything negated ("is not Rahul, it's Rohit")."""
    skipped = 0
    while i < t.n and skipped <= 5:
        if t.low[i] in _NEG:
            r = t.run(i + 1)
            if not r:
                return None
            i = r[1]
            if i < t.n and t.low[i] in (",", ".", ";"):
                i += 1
            skipped += 1
            continue
        if t.low[i] == "from":  # "change the name from Rahul to Rohit"
            r = t.run(i + 1)
            if r and r[1] < t.n and t.low[r[1]] == "to":
                return t.run(r[1] + 1)
            return None
        r = t.run(i)
        if r:
            if r[1] < t.n and t.low[r[1]] in _NEG:
                i = r[1] + 1
                if i < t.n and t.low[i] == ",":
                    i += 1
                skipped += 1
                continue
            return r
        if t.low[i] in _FILL or (commas and t.low[i] in (",", "...", "…")):
            i += 1
            skipped += 1
            continue
        return None
    return None


def _by_name_word(t: _Toks):
    """Names next to the word name / naam / नाम. The last one in the message wins."""
    best = None
    for i in range(t.n):
        if t.low[i] not in _NAME_CUES:
            continue
        if {_nfc(w) for w in ("restaurant", "hotel", "रेस्टोरेंट", "होटल", "file", "domain")} & set(t.low[max(0, i - 3): i]):
            continue
        nxt = t.low[i + 1] if i + 1 < t.n else ""
        j, linked = i - 1, False
        while j >= 0 and t.low[j] in {_nfc(w) for w in "ke ki के की my the is hai है right".split()}:
            linked = linked or t.low[j] in {_nfc(w) for w in "ke के is hai है".split()}
            j -= 1
        back = t.run_back(j) if j >= 0 and (linked or j == i - 1) else None
        if back and back[0] > 0 and t.low[back[0] - 1] in _NEG and nxt not in _POST:
            back = None
        if nxt in _POST:
            hit = back
        else:
            fwd = _forward(t, i + 1)
            if not fwd:
                f2 = _forward(t, i + 1, commas=True)
                fwd = f2 if t.is_cap(f2) and not back else None
            if back and fwd:
                hit = back if t.is_cap(back) and not t.is_cap(fwd) else fwd
            else:
                hit = fwd or back
        best = hit or best
    return best


def _by_other_cue(t: _Toks, asking: bool):
    """Cues that do not contain the word 'name'. Unless we asked for a name, Latin names must be capitalised."""
    def ok(r):
        return r and (asking or t.is_cap(r)) and not (not asking and r[1] - r[0] == 1 and t.low[r[0]] in _SURNAMES)

    latin = lambda r: r and t.raw[r[0]][0].isascii()  # noqa: E731
    for i in range(t.n):
        two = " ".join(t.low[i: i + 2])
        r = None
        if two in ("call me", "this is", "i am", "it is") and (two != "it is" or asking):
            r = t.run(_after_titles(t, i + 2))
        elif t.low[i] in ("i'm", "im", "under", "myself"):
            r = t.run(_after_titles(t, i + 1))
        elif t.low[i] in ("it's", "its", "that's") and (asking or t.low[0] in ("hi", "hey", "hello", "namaste") and i <= 3):
            r = t.run(_after_titles(t, i + 1))
        if r and two in ("this is", "i am", "it is") or r and t.low[i] in ("i'm", "im", "it's", "its"):
            if not latin(r) and not asking:
                r = None
        if ok(r):
            return r
        # "Rahul here", "Rahul this side", "Rahul bol raha hoon", "मैं अनिता बोल रही हूँ", "main Rahul hoon"
        if i > 0 and (t.low[i] == "speaking" or two in ("this side", "bol raha", "bol rahi", "bol rha", "bol rhi", "bol rahe", "baat kar", "बात कर", "बोल रहा", "बोल रही", "बोल रहे")
                      or (t.low[i] == "here" and (i + 1 == t.n or not t.word(i + 1)))):
            r = t.run_back(i - 1)
            if ok(r):
                return r
        if t.low[i] in (_nfc("मैं"), "main", "mai"):
            r = t.run(i + 1)
            if ok(r) and r[1] < t.n and t.low[r[1]] in {_nfc(w) for w in "hoon hu hun हूँ हूं".split()} and (asking or latin(r)):
                return r
    return None


def _after_titles(t, i):
    while i < t.n and t.low[i] in _TITLES:
        i += 1
    return i


_QUESTION = {"what", "which", "who", "why", "how", "when", "where", "do", "does", "can", "could", "is", "are", "kya", "kaun", "kaunsa", _nfc("क्या"), _nfc("कौन")}


def _bare_answer(t: _Toks):
    """A reply to 'what name?' that has no cue word. The whole reply must make sense as a name plus ordinary filler."""
    if not t.n or "?" in t.raw:
        return None
    if t.low[0] in _QUESTION and not (t.low[:2] == ["can", "you"] or t.low[:2] == ["could", "you"]):
        return None
    runs, i = [], 0
    while i < t.n:
        if t.stop(i):
            i += 1
            continue
        j = i + 1
        while not t.stop(j):
            j += 1
        runs.append((i, j))
        i = j
    if not runs:
        return None
    if len(runs) == 1 and runs[0] == (0, t.n):
        return runs[0] if t.n <= 3 else None
    strong, weak = [], []
    for a, b in runs:
        if (a > 0 and t.low[a - 1] in _NEG) or (b < t.n and t.low[b] in _NEG):
            continue
        r = t.run(a)
        latin_cap = t.raw[a][0].isupper()
        if latin_cap and r and (r[1] == b or b - a <= 3):
            if a == 0 and r[1] - r[0] == 1 and r[1] < b:
                continue  # "Honestly whatever ...": only the sentence start is capitalised
            strong.append(r if r[1] != b and t.n > 4 else (a, b) if b - a <= 3 else r)
        elif not latin_cap:
            inner = next((k for k in range(a, b) if t.raw[k][0].isupper()), None)
            if inner is not None and t.run(inner):
                strong.append(t.run(inner))
            elif b - a <= 3:
                weak.append((a, b))
            else:
                return None
    fixed = any(w in ("sorry", "actually", "no", "nahi", "wait") for w in t.low)
    if strong:
        return strong[-1 if fixed else 0]
    if len(weak) == 1 and len(runs) == 1 and t.n <= 10 and not any(t.digit(k) for k in range(t.n)):
        return weak[0]
    if fixed and weak and len(weak) < 3 and t.n <= 10:
        return weak[-1]
    return None


def extract_name(text: str, asking_name: bool = False) -> Optional[str]:
    t = _Toks(split_email(text)[0])
    r = _by_name_word(t) or _by_other_cue(t, asking_name)
    if not r and asking_name:
        r = _bare_answer(t)
    if not r and any(w in ("name", "naam", _nfc("नाम")) for w in t.low) and "?" not in t.raw \
            and not {"restaurant", "hotel", _nfc("रेस्टोरेंट"), _nfc("होटल")} & set(t.low):
        # "naam change karke Rohit kar do", "that's not my name, it's Sam Roy"
        runs = [t.run(i) for i in range(1, t.n) if t.raw[i][0].isupper() and (t.stop(i - 1) or not t.cap(i - 1))]
        runs = [x for x in runs if x and not (x[1] < t.n and t.low[x[1]] in _NEG)]
        r = runs[-1] if runs and t.low[0] not in _QUESTION else None
    return t.show(r) if r else None


def plausible_name(name: Optional[str]) -> bool:
    """Could this be a person's name? Used to check names that come from an LLM extractor."""
    if not name or not name.strip():
        return False
    t = _Toks(name.strip())
    i = _after_titles(t, 0)
    return 1 <= t.n - i <= 4 and all(not t.stop(k) for k in range(i, t.n))
