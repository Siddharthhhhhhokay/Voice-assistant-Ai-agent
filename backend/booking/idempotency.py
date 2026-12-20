"""Hashes used for idempotency and for binding a confirmation to a proposal."""
import hashlib
import json


def _digest(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def proposal_hash(restaurant_id, date, time, party_size, customer_name, email, phone=None) -> str:
    """Identifies exactly what the user was shown and agreed to. A phone booking (made by call) adds the caller's number;
    without one the digest is the same as before the phone feature, so web hashes did not change."""
    payload = {
        "r": restaurant_id,
        "d": date,
        "t": time,
        "p": int(party_size),
        "n": str(customer_name).strip().lower(),
        "e": str(email).strip().lower(),
    }
    if phone:
        payload["ph"] = str(phone).strip()
    return _digest(payload)[:32]


def idempotency_key(scope: str, proposal: str) -> str:
    """Same scope (session) and same proposal always give the same key."""
    return "idem_" + _digest({"s": scope, "p": proposal})[:32]
