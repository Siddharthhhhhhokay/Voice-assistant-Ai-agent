"""The confirm gate.

Two parts:
  * classify(): reads a user turn as yes / no / unclear. A yes needs a clear
    affirmative and nothing else. Anything with a change word, a negation or
    unknown words is "unclear" and the agent asks again. It never guesses a yes.
  * ConfirmationGate: remembers which proposals were shown and which were
    confirmed. The book tool refuses unless a confirmation exists for exactly
    that proposal, so a mistake in the graph or the LLM cannot book.
"""
import re
import secrets
import threading

_WORD = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)

STRONG_YES = {
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "correct",
    "haan", "han", "haa", "ji", "jee", "theek", "thik", "bilkul", "sahi",
    "हाँ", "हां", "जी", "ठीक", "बिल्कुल", "कन्फर्म", "सही",
}
FILLER_YES = {
    "please", "plz", "go", "ahead", "book", "it", "that", "is", "sounds", "good", "perfect", "great",
    "kar", "karo", "do", "dijiye", "kijiye", "hai", "he", "the", "its", "all", "right", "and", "now", "s", "ab", "bas", "works", "work", "fine", "thanks", "thank", "you",
    "कर", "करो", "दो", "दीजिए", "कीजिए", "है", "बुक",
}
NO_WORDS = {
    "no", "nope", "nah", "nahi", "nahin", "na", "not", "cancel", "stop", "mat", "dont", "don't",
    "नहीं", "नही", "मत", "रद्द",
}
CHANGE_WORDS = {
    "but", "par", "lekin", "magar", "change", "badal", "badlo", "badalna", "instead", "wait", "minute",
    "hold", "actually", "rukiye", "ruko", "pehle", "first", "different", "another", "else",
    "लेकिन", "पर", "मगर", "बदल", "बदलो", "रुको", "रुकिए",
}


def classify(text: str) -> str:
    tokens = [t.lower() for t in _WORD.findall(text or "")]
    if not tokens:
        return "unclear"
    has_no = any(t in NO_WORDS for t in tokens)
    has_change = any(t in CHANGE_WORDS for t in tokens)
    has_yes = any(t in STRONG_YES for t in tokens)
    if has_yes and (has_no or has_change):
        return "unclear"
    if has_change:
        return "unclear"
    if has_no:
        return "no"
    if has_yes and all(t in STRONG_YES or t in FILLER_YES for t in tokens):
        return "yes"
    return "unclear"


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
