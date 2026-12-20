"""The confirm gate, and the small word-level readers around it.

  * classify(): reads a user turn as yes / no / unclear. A yes needs a clear affirmative and nothing else: every word
    of the reply must be a yes word, a yes phrase or a polite filler. A change, a condition, a question, a correction
    ("theek karo" = fix it) or any word we do not know makes it "unclear" and the agent asks again. Asking again is
    cheap, a booking on a wrong yes is not, so it never guesses a yes.
  * cancel_intent(): does this message ask to cancel a booking? Negated ("cancel mat karo"), hypothetical ("can I
    cancel later if plans change"), question and past forms are not a cancel.
  * leave_intent(): does the user want to drop what they are doing ("never mind", "start over", "rehne do")?
  * ConfirmationGate: remembers which proposals were shown and which were confirmed. The book tool refuses unless a
    confirmation exists for exactly that proposal, so a mistake in the graph or the LLM cannot book.

Works for English, Hindi (Devanagari), also Hindi in Roman letters ("haan", "nahi").
"""
import re
import secrets
import threading
import unicodedata
from typing import Optional

MAX_WORDS = 40  # a yes or no is short; anything longer is never read as one
_MAX_CHARS = 2000  # cancel_intent and leave_intent look at the start of very long text only

_ID_OR_EMAIL = re.compile(r"\bbk_[0-9a-f]{12}\b|\S+@\S+", re.I)
_WORD = re.compile(r"[\wऀ-ॿ]+|[^\w\sऀ-ॿ]")
_REPEAT = re.compile(r"(.)\1{2,}")
_STRIP = dict.fromkeys(map(ord, "़​‌‍️"))  # nukta, zero-width marks, emoji selector
_STRIP.update(dict.fromkeys(range(0x1F3FB, 0x1F400)))  # skin tones
_QUESTION = "?？؟"


def _norm(text: str) -> str:
    """One spelling for each word: lower case, no nukta (ज़ = ज), ँ = ं, no apostrophes, danda is a full stop."""
    t = unicodedata.normalize("NFKC", text or "").translate(_STRIP).lower()
    t = t.replace("ँ", "ं").replace("।", " . ").replace("॥", " . ")
    for q in "'’‘ʼ`":
        t = t.replace(q, "")
    return _REPEAT.sub(r"\1", t)  # yesss -> yes, okkk -> ok


def _prep(text: str):
    """Words of the text. Sentence breaks come out as "," and a question mark as "?"; other punctuation is dropped.
    An emoji or other symbol is a word of its own."""
    out = []
    for w in _WORD.findall(_norm(text)):
        if len(w) > 1 or w[0].isalnum() or "ऀ" <= w[0] <= "ॿ":
            out.append(w)
        elif w in _QUESTION:
            out.append("?")
        elif w in ",;.!:":
            out.append(",")
        elif unicodedata.category(w).startswith("S"):
            out.append(w)
    return out


# ---------------------------------------------------------------- the word lists
def _phrases(*groups: str):
    """Every line of every group is one word or phrase, spelled any way; each is run through _norm."""
    return [tuple(_prep(line)) for g in groups for line in g.strip().splitlines() if line.strip()]


_YES = _phrases("""
yes
yeah
yea
yep
yup
yupp
yess
ya
yah
y
ok
okay
okk
oki
okie
k
kk
sure
confirm
confirmed
correct
exactly
absolutely
definitely
certainly
agreed
affirmative
proceed
alright
perfect
great
fine
done
confirm it
confirm this
confirm booking
confirm the booking
confirm my booking
confirm the reservation
book it
book this
book that
book now
book it now
reserve it
do it
go ahead
go for it
lets go
lets do it
of course
sure thing
sounds good
sounds great
sounds perfect
sounds fine
looks good
looks great
looks fine
looks perfect
looks right
looks correct
all good
all set
all right
good to go
that works
this works
works for me
that will do
thats right
thats correct
thats fine
thats good
thats ok
thats okay
thats perfect
thats it
that is right
that is correct
that is fine
that is good
that is ok
that is okay
its right
its correct
its fine
its good
its ok
its okay
it is right
it is correct
it is fine
it is good
it is ok
it is okay
i confirm
i agree
i do
haan
han
haa
ha
hn
hnn
haanji
hanji
hnji
haji
haanjee
ji
jee
jii
theek
thik
thek
bilkul
bilkull
sahi
pakka
pakka kar do
zaroor
zarur
jaroor
jarur
jroor
chalega
chalta hai
theek rahega
thik rahega
kar do
kardo
kr do
krdo
kar dijiye
kardijiye
kar dijiyega
kar dijie
kar dena
kar lo
book kar do
book karo
book kijiye
book kar dijiye
ho jaye
ho jaaye
ho jayega
ho jaega
हाँ
हां
हा
हांजी
हाँजी
जी
जी हाँ
ठीक
ठीक रहेगा
बिल्कुल
बिलकुल
कन्फर्म
कंफर्म
कनफर्म
सही
ओके
ऑके
ओकै
येस
यस
यैस
पक्का
जरूर
चलेगा
चलता है
कर दो
कर दीजिए
कर दीजिये
कर देना
कर लो
हो जाए
हो जाये
बुक कर दो
बुक करो
बुक कीजिए
बुक कर दीजिए
👍
👌
✅
✔
☑
🆗
💯
""")
_FILLER = _phrases("""
please
plz
pls
pleaseee
thanks
thank you
thankyou
thanku
thx
kindly
now
so
then
and
sir
madam
mam
maam
bro
bhai
bhaiya
yaar
hmm
hm
umm
um
book
confirm
sab
sabhi
ab
toh
to
hai
h
ekdum
accha
achha
acha
achcha
chalo
chal
karo
kar
kijiye
dijiye
shukriya
dhanyavaad
dhanyawad
no worries
no problem
no issue
no issues
not a problem
dont worry
koi problem nahi
koi dikkat nahi
koi issue nahi
है
सब
सभी
अब
तो
एकदम
अच्छा
चलो
करो
कर
कीजिए
दीजिए
भाई
भैया
यार
सर
प्लीज
धन्यवाद
शुक्रिया
थैंक्यू
थैंक यू
थैंक्स
बुक
कन्फर्म
🙏
😊
🙂
😀
😄
""")
_NO = _phrases("""
no
nope
nah
n
nahi
nahin
nai
nahee
nhi
not
never
dont
doesnt
didnt
wont
cant
cannot
stop
mat
wrong
incorrect
galat
not ok
not okay
not correct
not right
not fine
not good
no way
of course not
not at all
not really
bilkul nahi
bilkul nahin
bilkul mat
ji nahi
ji nahin
theek nahi
thik nahi
sahi nahi
sahi nahin
theek nahin
thik nahin
rehne do
rahne do
rehne dijiye
rahne dijiye
rehne den
rahne den
rehne de
rahne de
chhodo
chodo
chhod do
chod do
chhodiye
chhod dijiye
jaane do
jane do
नहीं
नही
नहिं
मत
नो
नॉट
गलत
बिल्कुल नहीं
बिलकुल नहीं
बिल्कुल नही
बिलकुल नही
जी नहीं
जी नही
ठीक नहीं
ठीक नही
सही नहीं
सही नही
रहने दो
रहने दीजिए
रहने दीजिये
रहने दें
रहने दे
छोड़ो
छोड़ दो
छोड़िए
छोड़ दीजिए
जाने दो
कैंसल
कैंसिल
कैन्सल
कैन्सिल
केंसल
रद्द
रद
निरस्त
👎
❌
🚫
⛔
✖
""")
# words and phrases that make a reply "not a plain yes or no": a question, a condition, a change, doubt
_BLOCK = _phrases("""
but
par
lekin
magar
however
though
change
changes
changed
badal
badlo
badalna
badalni
badle
instead
wait
minute
minutes
moment
hold
actually
rukiye
ruko
rukna
pehle
first
different
another
else
also
if
agar
unless
only
maybe
perhaps
probably
shayad
why
what
whats
how
when
where
who
which
can
could
should
shall
kya
kyu
kyun
kyon
kaise
kab
kahan
kaun
kon
kaunsa
kitna
kitne
kitni
not sure
pata nahi
koi baat nahi
yeah right
ha ha
hold on
one second
one moment
ek minute
ek second
थोड़ा
लेकिन
पर
मगर
बदल
बदलो
बदलना
बदलनी
रुको
रुकिए
रुकना
पहले
अगर
शायद
क्या
क्यों
क्यूं
कैसे
कब
कहाँ
कहां
कौन
कौनसा
कितना
कितने
कितनी
पता नहीं
पता नही
कोई बात नहीं
कोई बात नही
""")
_NA = {"na", "naa", "ना", "न"}  # "no" only when it starts the reply; later on it is a tag question ("hai na?")
_CANCEL = {"cancel", "cancle", "cancl", "cansel", "kancel", "radd", "raddh", "कैंसल", "कैंसिल", "कैन्सल", "कैन्सिल",
           "केंसल", "रद्द", "रद", "निरस्त"}
_CANCEL_STATE = {"cancelled", "canceled", "cancelling", "cancellation", "cancelation"}  # a report, not a request
_CANCEL_LIKE = _CANCEL | _CANCEL_STATE
# "theek karo" / "correct kar do" / "sahi kardijiye" say "fix it", not "yes". A yes word followed by a do-verb is a yes
# only for the words that mean "do it": ok, haan, ji, confirm, pakka, ... Every adjective (theek, sahi, correct, fine,
# perfect, ...) followed by a do-verb is "fix it", whatever the spelling.
_DO_VERBS = {_norm(w) for w in "kar karo kardo kr krdo kardijiye kijiye kijiyega dijiye karna karein kare karen kardena karde se "
             "कर करो कीजिए कीजिये करना करें करे दीजिए दीजिये दे से".split()}
_DO_OK = {_norm(w) for w in "yes yeah yea yep yup yupp yess ya yah y ok okay okk oki okie k kk sure confirm confirmed proceed "
          "haan han haa ha hn hnn haanji hanji hnji haji haanjee ji jee jii pakka zaroor zarur jaroor jarur jroor bilkul bilkull "
          "done हाँ हां हा हांजी हाँजी जी ओके ऑके ओकै येस यस यैस पक्का जरूर कन्फर्म कंफर्म कनफर्म बिल्कुल बिलकुल".split()}
_DO_IT = {_norm(w) for w in "kar kardo kr krdo kardijiye कर".split()}  # "kar do", "kar dijiye": do it
_NEGATABLE = {_norm(w) for w in "ji jee jii bilkul bilkull theek thik sahi pakka zaroor जी बिल्कुल बिलकुल ठीक सही पक्का".split()}
_NEG_WORDS = {_norm(w) for w in "nahi nahin nai nhi nahee नहीं नही नहिं".split()}


# one meaning per spelling: when a list repeats a phrase, the later list wins (filler, no, yes, then block)
_LEX = {}
for _entries, _kind in ((_FILLER, "F"), (_NO, "N"), ([(w,) for w in _CANCEL], "N"), (_YES, "Y"), (_BLOCK, "B")):  # later lists override earlier
    for _p in _entries:
        _LEX[_p] = _kind
_MAXLEN = max(len(p) for p in _LEX)
del _p, _entries, _kind


def _scan(tokens):
    """Turn words into kinds: Y yes, N no, F filler, B blocks a yes or no, U unknown. Longest phrase first."""
    kinds, i, n = [], 0, len(tokens)
    while i < n:
        t = tokens[i]
        if t in _NA:
            kinds.append("N" if i == 0 or kinds[-1] == "N" else "B")
            i += 1
            continue
        for ln in range(min(_MAXLEN, n - i), 0, -1):
            kind = _LEX.get(tuple(tokens[i:i + ln]))
            if kind:
                break
        else:
            kinds.append("U")
            i += 1
            continue
        if kind == "Y" and i + ln < n and tokens[i + ln] in _DO_VERBS:
            phrase = tokens[i:i + ln]
            if phrase[-1] not in _DO_OK and not any(w in _DO_VERBS for w in phrase):  # "theek karo" = fix it
                kinds.append("B")
                i += ln
                continue
        if kind == "Y" and ln == 1 and i + 1 < n:
            nxt = tokens[i + 1]
            if t in _NEGATABLE and nxt in _NEG_WORDS:  # "ji nahi", "bilkul nahi"
                kinds.append("N")
                i += 2
                continue
        if kind == "Y" and tokens[i] in _DO_IT and kinds and kinds[-1] == "N":
            kind = "F"  # "cancel kar do" asks to cancel, it is not a yes
        kinds.append(kind)
        i += ln
    return kinds


def classify(text: str) -> str:
    """"yes", "no" or "unclear". Only a plain, complete yes is "yes"."""
    if len(text or "") > 20 * MAX_WORDS:
        return "unclear"
    tokens = _prep(text)
    question = "?" in tokens
    tokens = [t for t in tokens if t not in ("?", ",")]
    if not tokens or len(tokens) > MAX_WORDS:
        return "unclear"
    kinds = _scan(tokens)
    if question or "B" in kinds:
        return "unclear"
    if any(t in _CANCEL_LIKE for t in tokens) and cancel_intent(text) != "cancel":
        return "unclear"  # "can I cancel later?", "cancel mat karo": not a clear no either
    no = "N" in kinds or leave_intent(text)
    if "Y" in kinds:
        return "unclear" if no or "U" in kinds else "yes"
    return "no" if no else "unclear"


# ---------------------------------------------------------------- cancel and leave
_SOFT = {"hatao", "hataiye", "hatana", "hatado", "हटाओ", "हटाइए", "हटाना", "हटाएं", "हटादो", "हटा", "hata", "delete",
         "remove", "खारिज", "kharij"}  # these mean cancel only next to a booking word
_BOOKING_NOUN = {_norm(w) for w in "booking bookings reservation reservations table bukking buking bookng बुकिंग "
                 "रिजर्वेशन टेबल".split()}
_WANT_NOT = {_norm(w) for w in "chahiye chahie चाहिए".split()}
_PAST_AFTER = {_norm(w) for w in "gaya gayi gaye chuka chuki chuke hua hui diya dia kiya liya diye किया हो गया गई गयी "
               "गए चुका चुकी हुआ हुई दिया di दी".split()}
_EN_NEG = {"dont", "doesnt", "didnt", "wont", "wouldnt", "cant", "cannot", "not", "never", "without"}
_EN_GAP = {_norm(w) for w in "want wanna wish like need to really actually ever going gonna plan planning intend mean "
           "meant you i we please just wanted supposed do the my this that it booking".split()}
_HI_NEG = {"nahi", "nahin", "nai", "nhi", "नहीं", "नही", "मत", "mat"}
_HI_GAP = {_norm(w) for w in "karna karni karne karo kar kijiye karein kare karwana karwani karwane krna kr hona hoga "
           "chahta chahti chahte ki ka zaroorat jarurat jaroorat zarurat कर करना करनी करने करो कीजिए करें करे की का "
           "ज़रूरत जरूरत".split()}
_KEEP_WORDS = {_norm(w) for w in "rehne rahne rakho rakhna rakhe रहने रखो रखना".split()}
_QUESTION_WORDS = {_norm(w) for w in "what whats why how when whether should shall which kab kyun kyu kyon kaise kitna "
                   "kitne kitni कब क्यों क्यूं कैसे कितना कितने कितनी".split()}
_CAN_DO = {_norm(w) for w in "sakta sakti sakte sakta sakti सकता सकती सकते सकूं सकूँ".split()}
_HYPOTHETICAL = {_norm(w) for w in "if agar later baad suppose supposing hypothetically incase policy refund fee fees "
                 "charge charges penalty free maybe might perhaps shayad thinking soch sochna अगर बाद शायद सोच".split()}
_REPLACE = {_norm(w) for w in "instead badle bajaye बदले बजाय".split()}
_CLAUSE_BREAK = {",", "?", "but", "lekin", "par", "magar", "phir", "then", "and", "aur", "लेकिन", "पर", "मगर", "फिर", "और"}


def _clause(tokens, i):
    lo = i
    while lo > 0 and tokens[lo - 1] not in _CLAUSE_BREAK:
        lo -= 1
    hi = i + 1
    while hi < len(tokens) and tokens[hi] not in _CLAUSE_BREAK:
        hi += 1
    return lo, hi


def _negated(tokens, i, lo, hi) -> bool:
    """Is the cancel word at i negated: "don't want to cancel", "no need to cancel", "cancel mat karo"?"""
    j = i - 1
    while j >= lo and tokens[j] in _EN_GAP:  # "want to", "really want to", "need to"
        j -= 1
    if j >= lo and tokens[j] in _EN_NEG:
        return True
    if any(tokens[k] == "no" and tokens[k + 1] == "need" for k in range(lo, i - 1)):
        return True
    k, gap = i + 1, 0
    while k < hi and tokens[k] in _HI_GAP and gap < 3:  # "karna nahi", "karne ki zaroorat nahi"
        k, gap = k + 1, gap + 1
    return k < hi and tokens[k] in _HI_NEG


def cancel_intent(text: str) -> Optional[str]:
    """"cancel": the user asks to cancel a booking. "keep": they say not to ("cancel mat karo", "don't cancel").
    None: no cancel here, or it is a question, a hypothetical, a past event or a correction."""
    tokens = _prep(_ID_OR_EMAIL.sub(" ", (text or "")[:_MAX_CHARS]))
    has_noun = any(t in _BOOKING_NOUN for t in tokens)
    marks = []
    for i, t in enumerate(tokens):
        if t in _CANCEL_LIKE or (t in _SOFT and has_noun):
            marks.append(i)
    if not marks and has_noun:  # "booking nahi chahiye" is a cancel when nothing else says so
        marks = [i for i, t in enumerate(tokens) if t in _NEG_WORDS and i + 1 < len(tokens) and tokens[i + 1] in _WANT_NOT]
    if not marks:
        if has_noun and any(t in _KEEP_WORDS for t in tokens) and not any(t in _REPLACE for t in tokens):
            return "keep"  # "meri booking rakho"
        return None
    i = marks[-1]  # the last thing said counts: "cancel it, no wait, don't cancel"
    lo, hi = _clause(tokens, i)
    clause = tokens[lo:hi]
    if tokens[i] in _NEG_WORDS:  # "booking nahi chahiye" is itself the cancel
        negated = False
    else:
        negated = _negated(tokens, i, lo, hi) or any(t in _KEEP_WORDS for t in tokens[i + 1:hi])
    if negated:
        return "keep"
    if tokens[i] in _CANCEL_STATE:
        return None
    after = tokens[i + 1:i + 4]
    if any(t in _PAST_AFTER for t in after) and tokens[i] not in _NEG_WORDS:
        return None  # "cancel ho gaya", "cancel kar diya"
    if any(t in _REPLACE for t in tokens):
        return None  # "cancel that, Mumbai instead"
    if any(t in _QUESTION_WORDS or t in _HYPOTHETICAL for t in clause):
        return None
    if "kya" in clause or "क्या" in clause:
        return "cancel" if any(t in _CAN_DO for t in clause) else None
    return "cancel"


_LEAVE = _phrases("""
never mind
nevermind
forget it
forget that
forget this
forget about it
leave it
drop it
skip it
start over
start again
begin again
start from scratch
from scratch
from the start
from the beginning
go back
changed my mind
change of mind
i changed my mind
rehne do
rahne do
rehne dijiye
rahne dijiye
rehne den
rehne de
chhodo
chodo
chhod do
chod do
chhodiye
chhod dijiye
jaane do
jane do
koi baat nahi
mann badal gaya
man badal gaya
shuru se
shuru se karte hain
dobara shuru
phir se shuru
naye sire se
रहने दो
रहने दीजिए
रहने दीजिये
रहने दें
रहने दे
छोड़ो
छोड़ दो
छोड़िए
छोड़ दीजिए
जाने दो
कोई बात नहीं
कोई बात नही
मन बदल गया
फिर से शुरू
दोबारा शुरू
शुरू से
नए सिरे से
""")
_LEAVE_ALONE = {_norm(w) for w in "stop quit exit abort back restart reset".split()}  # only when it is the whole reply
_LEAVE_FILL = {_norm(w) for w in "please ok okay yaar bhai it now plz pls".split()}
_NOT_LEAVE = {"dont", "never", "not", "mat", "मत", "cant", "wont", "doesnt"}


def leave_intent(text: str) -> bool:
    """Does the user want to drop what they are doing: "never mind", "start over", "rehne do", "छोड़ो"?"""
    tokens = [t for t in _prep((text or "")[:_MAX_CHARS]) if t not in ("?", ",")]
    if not tokens:
        return False
    if all(t in _LEAVE_ALONE or t in _LEAVE_FILL for t in tokens) and any(t in _LEAVE_ALONE for t in tokens):
        return True
    n = len(tokens)
    for i in range(n):
        for ln in range(min(4, n - i), 0, -1):
            if tuple(tokens[i:i + ln]) in _LEAVE_SET:
                around = tokens[max(0, i - 2):i] + tokens[i + ln:i + ln + 2]
                if "never" in tokens[i:i + ln]:
                    around = tokens[max(0, i - 2):i]  # the "never" of "never mind" does not negate it
                if not any(t in _NOT_LEAVE for t in around):
                    return True
                break
    return False


_LEAVE_SET = set(_LEAVE)


class ConfirmationGate:
    def __init__(self):
        self._lock = threading.Lock()
        self._proposed: set[str] = set()
        self._confirmations: dict[str, str] = {}  # confirmation_id -> proposal_hash

    def register(self, proposal_hash: str) -> None:
        """Called when the agent shows a proposal to the user."""
        with self._lock:
            self._proposed.add(proposal_hash)

    def confirm(self, proposal_hash: str) -> str:
        """Called only after the user said yes to this proposal. Returns a confirmation id."""
        with self._lock:
            if proposal_hash not in self._proposed:
                raise ValueError("proposal was never shown to the user")
            for cid, h in self._confirmations.items():
                if h == proposal_hash:
                    return cid
            cid = "conf_" + secrets.token_hex(8)
            self._confirmations[cid] = proposal_hash
            return cid

    def verify(self, confirmation_id: str, proposal_hash: str) -> bool:
        with self._lock:
            return self._confirmations.get(confirmation_id) == proposal_hash
