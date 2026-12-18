# Stage 1 contract: choose, then book

The app works completely by tapping. Voice and typing are an extra on top and change the same booking. Read `context/flow.md` for the rules.

## Screens (web/)
| Path | Screen | Main action |
|---|---|---|
| `/` | Choose a city: list with a search box, last city first | open the city |
| `/:city?date&time&guests&cuisine` | Restaurants: filters on top, one row each (name, area, cuisine, price, next free times). Full ones last, marked as full | open a restaurant, or tap a free time |
| `/:city/:slug?date&time&guests` | Restaurant: description, hours, facts; guests, a 14-day date strip, time chips (taken ones disabled) | Continue |
| `/:city/:slug/book` | Your details: name and email, the choice shown on top with Change | Review booking |
| `/:city/:slug/confirm` | Every detail in one summary | Confirm booking |
| `/booking/:id` | Ticket: details, copy ID, add to calendar (.ics file), cancel, book another | |
| `/booking` | My booking: booking ID + email | find |

Back, refresh and shared links work; nothing typed is lost (URL for choices, sessionStorage for name, email and session id).
Opening book or confirm without a restaurant, date, time or guests goes back to the restaurant page.
An assistant button on every screen opens the existing chat (voice + typing) as a side panel, or a full-height sheet on phones.

## API
Dates `YYYY-MM-DD`, times `HH:MM`, city ids lowercase. Errors: `{"error": text}` with 400 or 404.

`GET /api/cities` -> `[{"id":"pune","name":"Pune","restaurants":1}]`, only cities with restaurants, by name.

`GET /api/restaurants?city=&cuisine=&date=&time=&guests=` -> `[Restaurant]`. Keeps `id,name,city,cuisine`, adds
`slug, area, price (1-3), hours {"open":"12:00","close":"23:00"}, description`. With `date`: `next_times` (up to 3 free, nearest to `time` if given).
With `date` and `time`: `available` (bool); available ones first, then seed order.

`GET /api/restaurants/{slug}?date=&guests=` -> Restaurant + `facts: [text]` + `slots: [{"time":"19:30","available":true}]` (slots only with `date`; times already past today are unavailable).

`POST /api/agent/chat` as today, plus:
- `set` also accepts `restaurant_id`. Setting it sets the city too; a different city clears it. Unknown id: 400.
- `slots` and `proposal` include `restaurant_id`; `restaurant` (the chosen Restaurant, or null) is returned next to `slots`.
- When the city is known and no restaurant is chosen: `asking: "restaurant"` and `restaurants: [Restaurant]` (cuisine respected; free ones first when date and time are known). The agent never picks one, even if there is only one. Answers by name (also partial or lowercase), number ("the second one", "doosra wala", "दूसरा") or `set`.
- A chosen restaurant that is full: `alternatives` as today, plus `restaurants` = others in the city free at that time.
- Nothing is booked without "yes" to the shown proposal. Any change needs a new yes. The tap flow uses this same path: `set` the details, show `proposal`, send "yes" with a `request_id`.

`POST /api/bookings/lookup` `{"booking_id","email"}` -> `{"booking_id","status","restaurant": Restaurant,"date","time","party_size","customer_name"}`; 404 with the same text for a wrong ID and a wrong email.
`PATCH /api/bookings/{id}/cancel` as today. `GET /api/bookings` answers 403 unless `VAIU_STAFF_TOKEN` is set and sent as `X-Staff-Token`.

## Keep the evals comparable
- **Only the 12 existing restaurants (`r001`-`r012`). Add no others** (user decision 2026-12-18, overrides any earlier instruction to add about 28). They only get area, price, hours, description and facts.
- The eval runner and old tests use the old behaviour (agent takes the first free restaurant): `BookingAgent(..., choose_restaurant=False)` is the default, `create_app` turns it on.
- `evals/conversations_fresh` is a blind test. Nobody opens, lists, searches or runs it.

## Look
The style already in `web/`: warm off-white, near-black text, one deep green accent, hairline borders, one font, light and dark, no emojis, gradients or stock images.
Minimal and professional. Phone first. All text in English, Hindi and Hinglish.
