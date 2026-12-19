# VAIU product
Voice restaurant-booking assistant. Users speak or type in English or Hindi to search restaurants,
check slots, book and cancel.

## What exists today (audit, 2026-12-14)
- One implicit restaurant (no restaurant data). The user gives a city, which is used only for weather and the booking location.
- Users: a single demo user at a time in a browser. There are no accounts, no real users, and no usage data.
- Features: voice or typed slot filling in English or Hindi (toggle, no Hinglish mode), visual calendar showing full dates, weather-based indoor/outdoor suggestion, customer and owner emails after booking, cancel via API only.
- Limits: 5 bookings per date+time slot (enforced), 10 per day (calendar display only).

## Gaps against the product goal
- Hinglish (Roman-script Hindi) is not supported: it is treated as English.
- No restaurant search, no cancel in the UI, no alternative-slot suggestion in the voice flow.
- The confirm step is spoken but not wired to the booking call (see `architecture.md`).
