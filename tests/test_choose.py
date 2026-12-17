"""Choosing the restaurant: by name, by number, by tapping. The agent never picks one itself."""
import pytest

from backend.agent.choose import match_restaurant, pick_index
from backend.booking.seed import RESTAURANTS
from tests.conftest import TOMORROW

ALL = [{"id": r[0], "name": r[1], "city": r[2], "cuisine": r[3]} for r in RESTAURANTS]
INDORE = ALL[:3]  # Saffron Courtyard, Sarafa Nights, Bamboo Garden


def ids(rows):
    return [r["id"] for r in rows]


# ---- numbers and ordinals ----
@pytest.mark.parametrize("text,index", [
    ("the second one", 1), ("second", 1), ("2", 1), ("number 2", 1), ("no. 3", 2), ("the first one please", 0), ("1st", 0),
    ("last one", -1), ("the last", -1), ("option three", 2), ("yes the third", 2),
    ("doosra wala", 1), ("pehla wala", 0), ("teesra", 2), ("dusri", 1), ("दूसरा", 1), ("दूसरा वाला", 1), ("पहला", 0),
    ("तीसरा वाला चाहिए", 2), ("number do", 1),
])
def test_pick_index_reads_a_plain_pick(text, index):
    assert pick_index(text, 3) == index


@pytest.mark.parametrize("text", [
    "yes", "ok", "okay", "haan", "sure", "", "table for 2", "2 people", "the second one is too far", "not the first",
    "book it", "7", "20", "0", "tomorrow", "first floor please", "nahi", "no",
])
def test_pick_index_ignores_everything_else(text):
    assert pick_index(text, 3) is None


def test_a_bare_number_is_not_a_pick_in_a_list_of_times():
    assert pick_index("8", 3, digits=False) is None and pick_index("the first one", 3, digits=False) == 0


# ---- names ----
@pytest.mark.parametrize("text,expected", [
    ("Saffron Courtyard", "r001"), ("saffron courtyard please", "r001"), ("SARAFA NIGHTS", "r002"),
    ("book at bamboo garden tomorrow", "r003"), ("सैफरन कोर्टयार्ड", "r001"),
])
def test_a_full_name_counts_anywhere_in_the_message(text, expected):
    assert match_restaurant(text, ALL)["id"] == expected


@pytest.mark.parametrize("text,expected", [
    ("saffron", "r001"), ("Sarafa", "r002"), ("the bamboo one", "r003"), ("safron", "r001"), ("courtyard", "r001"), ("सराफा", "r002"),
])
def test_a_first_word_counts_when_answering_a_list(text, expected):
    assert match_restaurant(text, INDORE, partial=True)["id"] == expected


@pytest.mark.parametrize("text", [
    "a table for 2", "book a table", "biryani in Hyderabad", "i want dosa", "south indian coffee", "a house with a garden",
    "kitchen", "grill", "table", "Marina Beach", "yes", "indore",
])
def test_everyday_words_never_choose_a_restaurant(text):
    assert match_restaurant(text, ALL) is None
    assert match_restaurant(text, ALL, partial=True) is None


def test_a_partial_name_is_not_enough_outside_a_list():
    assert match_restaurant("saffron", ALL) is None  # only a full name counts when nothing was offered


def test_a_word_that_fits_two_restaurants_chooses_neither():
    twins = [{"id": "x1", "name": "Saffron Garden"}, {"id": "x2", "name": "Saffron Table"}]
    assert match_restaurant("saffron", twins, partial=True) is None
    assert match_restaurant("saffron table", twins)["id"] == "x2"


# ---- in the chat ----
def say(client, text, sid="ch", **kw):
    return client.post("/api/agent/chat", json={"session_id": sid, "text": text, **kw}).json()


def test_the_city_is_listed_and_nothing_is_picked(client):
    j = say(client, "table for 2 in Indore tomorrow at 8 pm")
    assert j["asking"] == "restaurant" and ids(j["restaurants"]) == ["r001", "r002", "r003"] and j["slots"]["restaurant_id"] is None
    assert "1. Saffron Courtyard" in j["reply"] and "3. Bamboo Garden" in j["reply"]
    assert all(r["available"] and r["next_times"] for r in j["restaurants"])


@pytest.mark.parametrize("answer,rid", [
    ("the second one", "r002"), ("2", "r002"), ("Sarafa", "r002"), ("sarafa nights", "r002"), ("doosra wala", "r002"),
    ("दूसरा", "r002"), ("the last one", "r003"), ("saffron courtyard please", "r001"), ("number 3", "r003"),
])
def test_the_user_can_choose_by_name_or_number(client, answer, rid):
    say(client, "table for 2 in Indore tomorrow at 8 pm")
    j = say(client, answer)
    assert j["slots"]["restaurant_id"] == rid and j["restaurant"]["id"] == rid and j["asking"] == "customer_name"


@pytest.mark.parametrize("answer", ["yes", "ok", "haan", "sure", "the one you like", "8", "book it", "whichever"])
def test_yes_or_ok_to_a_list_of_restaurants_does_not_pick(client, answer):
    say(client, "table for 2 in Indore tomorrow at 8 pm")
    j = say(client, answer)
    assert j["slots"]["restaurant_id"] is None and j["asking"] == "restaurant" and ids(j["restaurants"]) == ["r001", "r002", "r003"]


def test_a_city_with_one_restaurant_is_still_not_picked_for_the_user(client):
    say(client, "table for 2 in Pune tomorrow at 8 pm")
    j = say(client, "yes")
    assert j["asking"] == "restaurant" and j["slots"]["restaurant_id"] is None and client.app.state.store.count_confirmed() == 0


def test_a_restaurant_named_in_the_first_message_sets_its_city(client):
    j = say(client, "book Lutyens Table tomorrow 8pm for 2")
    assert j["slots"]["restaurant_id"] == "r007" and j["slots"]["city"] == "delhi" and j["asking"] == "customer_name"


def test_a_restaurant_named_with_the_wrong_city_is_not_guessed(client):
    j = say(client, "bamboo garden in Mumbai tomorrow 8pm for 2")
    assert j["slots"]["restaurant_id"] is None and j["slots"]["city"] == "mumbai" and j["asking"] == "restaurant"


def test_a_table_for_two_does_not_choose_lutyens_table(client):
    j = say(client, "a table for 2 in Delhi tomorrow at 8 pm")
    assert j["slots"]["restaurant_id"] is None and ids(j["restaurants"]) == ["r006", "r007"]


def test_biryani_in_hyderabad_is_a_cuisine_not_a_restaurant(client):
    j = say(client, "biryani in Hyderabad tomorrow 8 pm for 2")
    assert j["slots"]["restaurant_id"] is None and j["asking"] == "restaurant"


def test_a_customer_named_chandni_is_not_chandni_tandoor(client):
    say(client, "table for 2 in Delhi tomorrow at 8 pm")
    say(client, "Lutyens Table")
    j = say(client, "Chandni Rao")
    assert j["slots"]["restaurant_id"] == "r007" and j["slots"]["customer_name"] == "Chandni Rao"


def test_cuisine_is_respected_and_missing_cuisine_lists_everything(client):
    j = say(client, "italian in Mumbai tomorrow at 8 pm for 2")
    assert ids(j["restaurants"]) == ["r005"]
    j = say(client, "sushi in Delhi tomorrow at 8 pm for 2", sid="other")
    assert ids(j["restaurants"]) == ["r006", "r007"] and "couldn't find Sushi" in j["reply"] and j["slots"]["cuisine"] is None


def test_free_restaurants_are_listed_first(client):
    store = client.app.state.store
    for i in range(5):
        store.book(idempotency_key=f"full-r001-{i}-xx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="20:00")
    j = say(client, "table for 2 in Indore tomorrow at 8 pm")
    assert ids(j["restaurants"]) == ["r002", "r003", "r001"] and j["restaurants"][2]["available"] is False
    assert "3. Saffron Courtyard (Vijay Nagar, North Indian, full at 8:00 pm)" in j["reply"]
    assert say(client, "the first one")["slots"]["restaurant_id"] == "r002"  # numbered as shown


def test_changing_the_restaurant_keeps_the_other_details_and_needs_a_new_yes(client):
    say(client, "table for 2 in Indore tomorrow at 8 pm")
    say(client, "Saffron Courtyard")
    say(client, "Rahul Sharma")
    j = say(client, "rahul@example.com")
    assert j["stage"] == "awaiting_confirm" and j["proposal"]["restaurant_id"] == "r001"
    j = say(client, "yes", set={"restaurant_id": "r003"})
    assert j["booking"] is None and j["stage"] == "awaiting_confirm" and j["proposal"]["restaurant_id"] == "r003"
    assert (j["proposal"]["time"], j["proposal"]["party_size"], j["proposal"]["customer_name"]) == ("20:00", 2, "Rahul Sharma")
    j = say(client, "Sarafa Nights instead")
    assert j["booking"] is None and j["proposal"]["restaurant_id"] == "r002" and client.app.state.store.count_confirmed() == 0
    assert say(client, "yes")["booking"]["booking_id"].startswith("bk_")


def test_a_full_restaurant_offers_times_and_the_others_free_then(client):
    store = client.app.state.store
    for i in range(5):
        store.book(idempotency_key=f"full-r001-{i}-xx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="20:00")
    say(client, "table for 2 in Indore tomorrow at 8 pm")
    say(client, "Saffron Courtyard")
    say(client, "Rahul Sharma")
    j = say(client, "rahul@example.com")
    assert j["booking"] is None and j["asking"] == "time" and j["alternatives"] == ["19:00", "19:30", "20:30"]
    assert ids(j["restaurants"]) == ["r002", "r003"] and j["restaurant"]["id"] == "r001"
    assert "full at Saffron Courtyard" in j["reply"] and "Sarafa Nights" in j["reply"]
    j2 = say(client, "the first one")  # times were asked for: the first time, not the first restaurant
    assert j2["proposal"]["restaurant_id"] == "r001" and j2["proposal"]["time"] == "19:00"


def test_taking_another_restaurant_for_the_full_time_keeps_that_time(client):
    store = client.app.state.store
    for i in range(5):
        store.book(idempotency_key=f"full-r001-{i}-xx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="20:00")
    say(client, "table for 2 in Indore tomorrow at 8 pm")
    say(client, "Saffron Courtyard")
    say(client, "Rahul Sharma")
    say(client, "rahul@example.com")
    j = say(client, "Bamboo Garden")
    assert j["stage"] == "awaiting_confirm" and j["proposal"]["restaurant_id"] == "r003" and j["proposal"]["time"] == "20:00"


def test_the_first_one_picks_an_offered_time_and_yes_does_not(client):
    store = client.app.state.store
    for i in range(5):
        store.book(idempotency_key=f"full-r009-{i}-xx", restaurant_id="r009", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="20:00")
    say(client, "table for 2 in Pune tomorrow at 8 pm")
    say(client, "Koregaon Kitchen")
    say(client, "Sam Roy")
    j = say(client, "sam@example.com")
    assert j["alternatives"] == ["19:00", "19:30", "20:30"]
    for answer in ("yes", "ok", "yes please"):
        j = say(client, answer)
        assert j["asking"] == "time" and j["slots"]["time"] is None and j["alternatives"] == ["19:00", "19:30", "20:30"]
        assert "7:00 pm, 7:30 pm, 8:30 pm" in j["reply"]  # the options are shown again
    j = say(client, "the second one")
    assert j["stage"] == "awaiting_confirm" and j["proposal"]["time"] == "19:30"
    assert client.app.state.store.count_confirmed() == 5


@pytest.mark.parametrize("answer,time", [("first", "19:00"), ("the last one", "20:30"), ("8:30", "20:30"), ("पहला", "19:00"), ("teesra wala", "20:30")])
def test_times_can_be_picked_by_position_or_by_saying_them(client, answer, time):
    store = client.app.state.store
    for i in range(5):
        store.book(idempotency_key=f"full-r009-{i}-xx", restaurant_id="r009", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="20:00")
    say(client, "table for 2 in Pune tomorrow at 8 pm")
    say(client, "Koregaon Kitchen")
    say(client, "Sam Roy")
    say(client, "sam@example.com")
    assert say(client, answer)["proposal"]["time"] == time


def test_a_city_without_restaurants_is_refused_before_anything_else_is_asked(client):
    j = say(client, "table for 2 in Kolkata tomorrow at 8 pm")
    assert j["asking"] == "city" and j["slots"]["city"] is None and "Kolkata" in j["reply"] and "Indore" in j["reply"]
    assert "Kolkata" not in j["reply"].split("I can book in")[1]  # the list holds only cities with restaurants
    assert say(client, "Ahmedabad")["asking"] == "city"
    assert say(client, "Pune")["asking"] == "restaurant"


def test_which_city_lists_only_cities_with_restaurants(client):
    j = say(client, "I want a table")
    assert j["asking"] == "city" and "Indore" in j["reply"] and "Kolkata" not in j["reply"] and "Ahmedabad" not in j["reply"]


def test_old_agent_without_choosing_still_picks_the_first_free_restaurant(agent):
    agent.chat("o1", "book a table for 2 tomorrow at 7 pm in Indore")
    agent.chat("o1", "Rahul")
    out = agent.chat("o1", "rahul@example.com")
    assert out["proposal"]["restaurant_id"] == "r001" and out["restaurants"] == [] and out["slots"]["restaurant_id"] is None
