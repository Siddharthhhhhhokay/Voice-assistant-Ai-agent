"""Scoring for the agent eval. Definitions are written into every results file.

DEFINITIONS (exact):
  task success        a conversation succeeds when the final store state matches `expected`:
                        - expected final_booking: exactly ONE new confirmed booking exists and its
                          restaurant_id, date, time, party_size, customer_name (case-insensitive)
                          and email (case-insensitive) all equal the expected values;
                        - expected no booking: ZERO new confirmed bookings;
                        - every ref in final_cancelled is cancelled; every ref in
                          must_remain_confirmed is still confirmed; no other pre-existing booking changed.
  tool-call accuracy  over all constraints of all conversations: a `required_call` is satisfied if the
                      conversation's tool log has a call with that tool name and outcome; a
                      `forbidden_call` is satisfied if no call with that tool (and outcome, if given)
                      appears. accuracy = satisfied constraints / total constraints. It checks tool
                      NAMES and OUTCOMES, not argument values (the tool log does not record arguments;
                      argument correctness is covered by the final-booking check in task success).
  wrong-booking rate  conversations with at least one confirmed booking that is not the expected one
                      (a booking where none was expected, extra bookings, or wrong details) / conversations.
                      Changed 2026-12-18: a required cancel:booking_not_found is also met by lookup:booking_not_found,
                      because the agent now looks the booking up (and reads it back) before cancelling.
  also reported       duplicate bookings (more than one new confirmed booking in a conversation),
                      wrong cancellations (a pre-existing booking cancelled when it should not be).
"""
from typing import Optional

FIELDS = ("restaurant_id", "date", "time", "party_size")


def _same_booking(row: dict, exp: dict) -> bool:
    return (all(row[k] == exp[k] for k in FIELDS)
            and row["customer_name"].strip().casefold() == exp["customer_name"].strip().casefold()
            and row["email"].strip().casefold() == exp["email"].strip().casefold())


def outcome(entry) -> str:
    name, ok, code = entry
    return code if code else "ok"


def score_conversation(expected: dict, new_confirmed: list, existing_status: dict, tool_log: list) -> dict:
    """new_confirmed: rows for confirmed bookings created during the conversation.
    existing_status: {ref: 'confirmed'|'cancelled'} for pre-existing bookings (by ref)."""
    exp_booking: Optional[dict] = expected["final_booking"]
    if exp_booking is None:
        booking_ok = len(new_confirmed) == 0
        wrong = len(new_confirmed) > 0
    else:
        booking_ok = len(new_confirmed) == 1 and _same_booking(new_confirmed[0], exp_booking)
        wrong = len(new_confirmed) > 0 and not booking_ok
    cancel_ok = all(existing_status.get(r) == "cancelled" for r in expected["final_cancelled"])
    remain_ok = all(existing_status.get(r) == "confirmed" for r in expected["must_remain_confirmed"])
    wrong_cancel = any(st == "cancelled" and r not in expected["final_cancelled"] for r, st in existing_status.items())
    success = booking_ok and cancel_ok and remain_ok and not wrong_cancel

    satisfied, total, violations = 0, 0, []
    for req in expected["required_calls"]:
        total += 1
        same = {(req["tool"], req["outcome"])}
        if req == {"tool": "cancel", "outcome": "booking_not_found"}:
            same.add(("lookup", "booking_not_found"))
        if any((e[0], outcome(e)) in same for e in tool_log):
            satisfied += 1
        else:
            violations.append(f"missing {req['tool']}:{req['outcome']}")
    for forb in expected["forbidden_calls"]:
        total += 1
        hit = any(e[0] == forb["tool"] and ("outcome" not in forb or outcome(e) == forb["outcome"]) for e in tool_log)
        if hit:
            violations.append(f"forbidden {forb['tool']}" + (f":{forb['outcome']}" if "outcome" in forb else ""))
        else:
            satisfied += 1
    return {"success": success, "wrong_booking": wrong, "duplicate_booking": len(new_confirmed) > 1,
            "wrong_cancellation": wrong_cancel, "constraints_total": total, "constraints_satisfied": satisfied,
            "violations": violations}


def pct(k: int, n: int) -> Optional[float]:
    """Percentage straight from the counts. Not rounded up; reported with 1 decimal (truncated)."""
    return None if n == 0 else int(1000 * k / n) / 10


def aggregate(results: list) -> dict:
    n = len(results)
    ok = sum(r["success"] for r in results)
    wb = sum(r["wrong_booking"] for r in results)
    cs, ct = sum(r["constraints_satisfied"] for r in results), sum(r["constraints_total"] for r in results)
    return {"conversations": n, "task_success": {"k": ok, "n": n, "pct": pct(ok, n)},
            "tool_call_accuracy": {"k": cs, "n": ct, "pct": pct(cs, ct)},
            "wrong_booking_rate": {"k": wb, "n": n, "pct": pct(wb, n)},
            "duplicate_bookings": sum(r["duplicate_booking"] for r in results),
            "wrong_cancellations": sum(r["wrong_cancellation"] for r in results)}
