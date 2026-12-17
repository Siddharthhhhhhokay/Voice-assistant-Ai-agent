# VAIU app flow

Status: proposed 2026-12-18, not built. The user chooses a restaurant first, then books a table there.
Restaurants stay made up, and the app says so.

## The main path

```
1 City  ->  2 Restaurants  ->  3 Restaurant  ->  4 Book  ->  5 Confirm  ->  6 Ticket
                                                                              |
                                   7 My booking (change or cancel)  <---------+
```

Voice and typing work on every screen. Tapping and talking change the same booking, so a user can switch at any point.

### 1. City (`/`)
- Asks "Where are you eating?" and lists the cities, with a search box and the mic.
- Remembers the last city. "Use my location" only suggests a city, and only after a tap.
- A city with no restaurants is never offered. If the user says one, the app says so and lists the cities it has.
- A full request still works: "table for 4 in Pune tomorrow at 8" skips to step 2 with those details kept.

### 2. Restaurants in the city (`/pune`)
- One row per restaurant: name, area, cuisine, price level, and the next free times.
- Filters: cuisine, date, time, guests. With a date and time set, full restaurants move to the bottom, marked "Full at 8:00 pm".
- By voice: "show Italian places", "which ones are free at 8?", "the second one", or the restaurant's name.
- Nothing matches: says which filter to relax, with one tap to do it.
- The app never picks a restaurant for the user. This applies even when the city has only one: it is shown and the user selects it.

### 3. Restaurant (`/pune/koregaon-kitchen`)
- Name, area, cuisine, price, opening hours, short description, and free times for the chosen day.
- One main button: "Book a table". Tapping a free time also starts the booking with that time filled in.

### 4. Book (`/pune/koregaon-kitchen/book`)
- The current conversation and booking card, with the restaurant fixed at the top and a "Change" link.
- Asks only for what is missing, in this order: guests, date, time, name, email.
- Only open times can be chosen. If a time fills up, the nearest free times are offered.
- Changing restaurant keeps every other detail and checks availability again.

### 5. Confirm
- Shows every detail in one summary. Nothing is booked before a clear yes or a tap on Confirm.
- Any change after the summary needs a new confirmation. A retry never books twice.
- If the table went to someone else meanwhile: says so, keeps the details, offers the nearest times.

### 6. Ticket (`/booking/bk_...`)
- Booking ID, restaurant, date, time, guests, name. Actions: add to calendar, copy ID, change, cancel, book another.
- A confirmation email with a link to this page.

### 7. My booking (`/booking`)
- Found by booking ID and email, or through the email link. No account needed.
- Change date, time or guests, with a new confirmation. Cancel asks "are you sure" and sends an email.

## The restaurant's side (`/manage`, staff sign-in)
- Today's bookings by time, with guests and name. Mark arrived, no-show or cancelled.
- Set opening hours, tables per slot, and closed days. Changes show to customers immediately.

## Rules on every screen
- Back never loses details, and a refresh keeps the booking in progress.
- Every screen has loading, empty, error and offline states.
- Hindi, English and Hinglish everywhere, including emails.
- Works at phone size first, by keyboard, and with a screen reader.

## What has to change

| Area | Today | Needed |
|---|---|---|
| Restaurants | 12, with only name, city and cuisine | The same 12 (no new ones), with area, price, hours and description |
| Choosing | The agent silently takes the first free restaurant in the city | The user chooses; the agent understands names and "the second one" |
| Screens | One chat screen | Steps 1 to 7, each with its own link |
| Availability | One restaurant at a time | Free times for every restaurant in a city in one request |
| Changing a booking | Cancel and book again | Change in place, without losing the old table if the new time is full |
| Storage | In memory unless `VAIU_DB` is set | A database file that survives restarts, with backups |
| Conversations | In memory, lost on restart | Saved, and deleted after a set time |
| Email | Not in the new backend | Confirmation, change and cancellation; a test inbox until launch |
| Privacy | `GET /api/bookings` lists everyone's bookings to anyone (emails masked) | Staff only |
| Abuse | No limits | Rate limits per visitor and a cap on bookings per email |
| Operations | None | Health check, error tracking without personal details, automatic tests on every push |

## Build order
Each stage ends with something that works.

1. **Choose, then book:** restaurant data, steps 1 to 5 by tap and by voice, and the ticket.
2. **Keep it:** saved bookings and conversations, My booking, change and cancel, the privacy fix.
3. **Emails and the restaurant's side.**
4. **Go live:** limits, monitoring, automatic tests, hosting, a full check on real phones.

The blind test set expects the agent to pick the first restaurant itself. That old behaviour is kept as a setting for the evals only, so the set is still fair after this change.

## Not included
Payments or deposits, customer accounts, reviews, photos, and real restaurants.
