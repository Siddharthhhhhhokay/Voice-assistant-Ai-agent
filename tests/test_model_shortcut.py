"""The hybrid skips the model only where the merge could not use its answer (backend/llm/lora_extractor.model_cannot_add)."""
from datetime import date

import pytest

from backend.agent.nlu import RuleExtractor
from backend.llm.lora_extractor import HybridExtractor, model_cannot_add

today = lambda: date(2026, 12, 14)  # noqa: E731
R = RuleExtractor(today)


def skip(text, asking=None):
    return model_cannot_add(text, asking, R.extract(text, asking))


@pytest.mark.parametrize("text", ["yes", "Yes, that's perfect", "haan", "haan kar do", "हाँ", "जी हाँ", "no", "no thanks", "nahi", ""])
def test_plain_yes_or_no_skips_the_model(text):
    assert skip(text)


@pytest.mark.parametrize("text", ["asha@example.com", "my email is asha@example.com", "asha at the rate example dot com",
                                  "mera email asha@example.com hai"])
def test_an_email_alone_skips_the_model(text):
    assert skip(text, "email")


@pytest.mark.parametrize("text,asking", [("6", "party_size"), ("6 log", "party_size"), ("8 pm", "time"), ("7:30", "time")])
def test_a_bare_answer_the_rules_read_skips_the_model(text, asking):
    assert skip(text, asking)


@pytest.mark.parametrize("text,asking", [
    ("Asha Rao", "customer_name"),                  # a name: the model may read it
    ("Asha Rao, asha@example.com", "email"),          # a name beside the email
    ("no, make it 5 people", None),                 # a change, not a plain no
    ("table for 4 in Pune tomorrow", None),         # an opening sentence
    ("8 pm", "party_size"),                         # an answer to a different question
    ("yes but 5", None),                            # a yes with a condition
    ("cancel bk_0123456789ab", None),               # a booking id
])
def test_anything_else_still_asks_the_model(text, asking):
    assert not skip(text, asking)


class CountingHybrid(HybridExtractor):
    def __init__(self):
        super().__init__(today, fill_date=False)
        self.calls = 0

    def _complete(self, system, user):
        self.calls += 1
        return '{"customer_name": "Asha Rao", "cancel": false}'


def test_a_skipped_turn_makes_no_model_call_and_gives_the_rules_answer():
    ex = CountingHybrid()
    assert ex.extract("6 log", "party_size") == R.extract("6 log", "party_size")
    assert ex.calls == 0 and ex.stats["skipped"] == 1
    ex.extract("Asha Rao", "customer_name")
    assert ex.calls == 1
