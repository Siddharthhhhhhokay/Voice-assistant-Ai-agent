from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.agent.confirm import ConfirmationGate
from backend.agent.graph import BookingAgent
from backend.agent.nlu import RuleExtractor
from backend.agent.tools import BookingTools
from backend.api.app import create_app
from backend.booking.idempotency import idempotency_key, proposal_hash
from backend.booking.store import BookingStore

TODAY = date(2026, 12, 14)  # a Monday
TOMORROW = "2026-12-15"


def today():
    return TODAY


class NoWeather:
    def forecast(self, *a, **k):
        return None


@pytest.fixture
def store():
    s = BookingStore(":memory:")  # never the production database
    yield s
    s.close()


@pytest.fixture
def gate():
    return ConfirmationGate()


@pytest.fixture
def tools(store, gate):
    return BookingTools(store, gate, today)


@pytest.fixture
def agent(tools, gate):
    return BookingAgent(tools, RuleExtractor(today), gate, today)


@pytest.fixture
def client(store):
    return TestClient(create_app(store=store, extractor=RuleExtractor(today), weather=NoWeather(), today=today))


@pytest.fixture
def confirmed_args(tools, gate):
    """Arguments for a book call that the user has confirmed."""

    def make(restaurant_id="r001", date_s=TOMORROW, time_s="19:00", party=2, name="Rahul", email="rahul@example.com",
             key=None, register=True):
        h = proposal_hash(restaurant_id, date_s, time_s, party, name, email)
        cid = "conf_unregistered"
        if register:
            gate.register(h)
            cid = gate.confirm(h)
        return {"restaurant_id": restaurant_id, "date": date_s, "time": time_s, "party_size": party,
                "customer_name": name, "email": email,
                "idempotency_key": key or idempotency_key("test", h), "confirmation_id": cid}

    return make


def run_to_proposal(agent, sid="s1", text="book a table for 2 tomorrow at 7 pm in Indore"):
    agent.chat(sid, text)
    agent.chat(sid, "Rahul")
    return agent.chat(sid, "rahul@example.com")
