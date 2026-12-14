"""One group of tests per tool: valid input, invalid input, expected output."""
import pytest

from tests.conftest import TOMORROW


# ---- search_restaurants ----
def test_search_by_city(tools):
    res = tools.call("search_restaurants", {"city": "Indore"})
    assert res.ok
    names = [r["name"] for r in res.data["restaurants"]]
    assert len(names) == 3 and all(r["city"] == "indore" for r in res.data["restaurants"])


def test_search_by_cuisine_and_limit(tools):
    res = tools.call("search_restaurants", {"cuisine": "south indian", "limit": 1})
    assert res.ok and len(res.data["restaurants"]) == 1


def test_search_no_match_is_empty_not_error(tools):
    res = tools.call("search_restaurants", {"city": "atlantis"})
    assert res.ok and res.data["restaurants"] == []


@pytest.mark.parametrize("args", [{"party_size": 0}, {"party_size": 99}, {"limit": 0}, {"colour": "red"}, {"city": 5}])
def test_search_rejects_bad_args(tools, args):
    res = tools.call("search_restaurants", args)
    assert not res.ok and res.error.code == "invalid_arguments"


# ---- check_availability ----
def test_check_availability_open(tools):
    res = tools.call("check_availability", {"restaurant_id": "r001", "date": TOMORROW, "time": "19:00", "party_size": 2})
    assert res.ok and res.data["available"] and res.data["reason"] == "ok" and res.data["slot_capacity"] == 5


def test_check_availability_slot_full_offers_alternatives(tools, store):
    for i in range(5):
        store.book(idempotency_key=f"k{i}xxxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
    res = tools.call("check_availability", {"restaurant_id": "r001", "date": TOMORROW, "time": "19:00", "party_size": 2})
    assert res.ok and not res.data["available"] and res.data["reason"] == "slot_full"
    assert res.data["alternative_times"] and "19:00" not in res.data["alternative_times"]


def test_check_availability_day_full(tools, store):
    for i, t in enumerate(["12:00", "12:30", "13:00", "13:30", "14:00", "14:30", "15:00", "15:30", "16:00", "16:30"]):
        store.book(idempotency_key=f"day{i}xxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time=t)
    res = tools.call("check_availability", {"restaurant_id": "r001", "date": TOMORROW, "time": "20:00", "party_size": 2})
    assert res.ok and res.data["reason"] == "day_full"  # the 10-per-day limit is now enforced


@pytest.mark.parametrize("patch,code", [
    ({"date": "2026-12-01"}, "date_in_past"),
    ({"time": "03:00"}, "outside_hours"),
    ({"restaurant_id": "r999"}, "unknown_restaurant"),
    ({"date": "tomorrow"}, "invalid_arguments"),
    ({"time": "7pm"}, "invalid_arguments"),
    ({"party_size": 0}, "invalid_arguments"),
])
def test_check_availability_errors(tools, patch, code):
    args = {"restaurant_id": "r001", "date": TOMORROW, "time": "19:00", "party_size": 2, **patch}
    res = tools.call("check_availability", args)
    assert not res.ok and res.error.code == code


def test_invalid_args_error_never_echoes_values(tools):
    res = tools.call("book", {"restaurant_id": "r001", "date": TOMORROW, "time": "19:00", "party_size": 2,
                              "customer_name": "Rahul", "email": "secret-not-an-email", "idempotency_key": "12345678",
                              "confirmation_id": "12345678"})
    assert not res.ok and res.error.code == "invalid_arguments"
    assert "secret-not-an-email" not in res.model_dump_json()


# ---- book ----
def test_book_happy_path(tools, store, confirmed_args):
    res = tools.call("book", confirmed_args())
    assert res.ok and res.data["status"] == "confirmed" and res.data["replayed"] is False
    assert res.data["booking_id"].startswith("bk_") and store.count_confirmed() == 1


def test_book_refuses_without_confirmation(tools, store, confirmed_args):
    res = tools.call("book", confirmed_args(register=False))
    assert not res.ok and res.error.code == "not_confirmed" and store.count_confirmed() == 0


def test_book_refuses_confirmation_for_a_different_proposal(tools, store, confirmed_args):
    args = confirmed_args()
    args["time"] = "20:00"  # user confirmed 19:00, the call asks for 20:00
    res = tools.call("book", args)
    assert not res.ok and res.error.code == "not_confirmed" and store.count_confirmed() == 0


@pytest.mark.parametrize("patch", [{"party_size": 0}, {"email": "nope"}, {"customer_name": ""}, {"idempotency_key": "x"},
                                   {"extra": 1}, {"date": "13-12-2026"}])
def test_book_rejects_invalid_args(tools, store, confirmed_args, patch):
    res = tools.call("book", {**confirmed_args(), **patch})
    assert not res.ok and res.error.code == "invalid_arguments" and store.count_confirmed() == 0


def test_book_rejects_missing_fields(tools):
    res = tools.call("book", {"restaurant_id": "r001"})
    assert not res.ok and res.error.code == "invalid_arguments"


def test_book_past_date_and_closed_hours(tools, confirmed_args):
    assert tools.call("book", confirmed_args(date_s="2026-12-01")).error.code == "date_in_past"
    assert tools.call("book", confirmed_args(time_s="02:00")).error.code == "outside_hours"


def test_book_slot_full(tools, store, confirmed_args):
    for i in range(5):
        store.book(idempotency_key=f"fill{i}xxxxxx", restaurant_id="r001", customer_name="A", email="a@b.co",
                   party_size=2, date=TOMORROW, time="19:00")
    res = tools.call("book", confirmed_args(key="brand_new_key_1"))
    assert not res.ok and res.error.code == "slot_full" and store.count_confirmed() == 5


def test_unknown_tool(tools):
    assert tools.call("delete_everything", {}).error.code == "unknown_tool"


# ---- cancel ----
def test_cancel_happy_path(tools, store, confirmed_args):
    b = tools.call("book", confirmed_args()).data
    res = tools.call("cancel", {"booking_id": b["booking_id"], "email": "RAHUL@example.com"})
    assert res.ok and res.data["status"] == "cancelled" and store.count_confirmed() == 0


def test_cancel_is_idempotent(tools, confirmed_args):
    b = tools.call("book", confirmed_args()).data
    args = {"booking_id": b["booking_id"], "email": "rahul@example.com"}
    assert tools.call("cancel", args).data["status"] == "cancelled"
    assert tools.call("cancel", args).data["status"] == "already_cancelled"


def test_cancel_needs_matching_email(tools, store, confirmed_args):
    b = tools.call("book", confirmed_args()).data
    wrong = tools.call("cancel", {"booking_id": b["booking_id"], "email": "stranger@example.com"})
    unknown = tools.call("cancel", {"booking_id": "bk_000000000000", "email": "rahul@example.com"})
    assert wrong.error.code == unknown.error.code == "booking_not_found"  # does not reveal which part was wrong
    assert store.count_confirmed() == 1


@pytest.mark.parametrize("args", [{"booking_id": "123", "email": "a@b.co"}, {"booking_id": "bk_000000000000", "email": "x"},
                                  {"email": "a@b.co"}])
def test_cancel_rejects_invalid_args(tools, args):
    assert tools.call("cancel", args).error.code == "invalid_arguments"


def test_rebook_after_cancel_with_same_details(tools, store, confirmed_args):
    first = tools.call("book", confirmed_args()).data
    tools.call("cancel", {"booking_id": first["booking_id"], "email": "rahul@example.com"})
    again = tools.call("book", confirmed_args())
    assert again.ok and again.data["booking_id"] != first["booking_id"] and store.count_confirmed() == 1
