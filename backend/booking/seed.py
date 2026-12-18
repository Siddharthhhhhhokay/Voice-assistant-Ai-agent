"""Synthetic restaurant seed data.

These restaurants are INVENTED for development and evals. They are not real
businesses. Capacity mirrors the old Node app: 5 bookings per time slot and 10
bookings per day.
"""

SLOT_CAPACITY = 5
DAY_CAPACITY = 10

# USER DECISION 2026-12-18, overrides earlier instructions: these 12 restaurants are the whole list. Do NOT add r013 or any other.
# (id, name, city, cuisine)
RESTAURANTS = [
    ("r001", "Saffron Courtyard", "indore", "north indian"),
    ("r002", "Sarafa Nights", "indore", "street food"),
    ("r003", "Bamboo Garden", "indore", "chinese"),
    ("r004", "Marine Drive Grill", "mumbai", "seafood"),
    ("r005", "Bandra Pasta House", "mumbai", "italian"),
    ("r006", "Chandni Tandoor", "delhi", "north indian"),
    ("r007", "Lutyens Table", "delhi", "continental"),
    ("r008", "Lalbagh Dosa Co", "bangalore", "south indian"),
    ("r009", "Koregaon Kitchen", "pune", "multi-cuisine"),
    ("r010", "Pink City Thali", "jaipur", "rajasthani"),
    ("r011", "Charminar Biryani House", "hyderabad", "hyderabadi"),
    ("r012", "Marina Filter Coffee", "chennai", "south indian"),
]

# What the restaurant page shows. Kept in code, not in the database, so a database file made earlier keeps working.
# hours: first and last booking time follow SLOT_GRID (12:00 to 22:30), so "close" is at most 23:00.
DETAILS = {
    "r001": {"area": "Vijay Nagar", "price": 3, "hours": ("12:00", "23:00"),
             "description": "North Indian dinner around an open courtyard, with slow-cooked dals and tandoor breads.",
             "facts": ["Courtyard seating", "Vegetarian and non-vegetarian menu", "Quiet music in the evening"]},
    "r002": {"area": "Sarafa Bazaar", "price": 1, "hours": ("12:00", "23:00"),
             "description": "Indore street food in one place: poha jalebi, garadu, bhutte ka kees and kachori.",
             "facts": ["Vegetarian only", "Casual seating", "Busiest after 8 pm"]},
    "r003": {"area": "Palasia", "price": 2, "hours": ("12:00", "23:00"),
             "description": "Chinese and pan-Asian food in a garden setting, from dim sum to noodles and Manchurian.",
             "facts": ["Garden seating", "Vegetarian and non-vegetarian menu", "Good for groups"]},
    "r004": {"area": "Nariman Point", "price": 3, "hours": ("12:00", "23:00"),
             "description": "Grilled fish and seafood by the sea, with a short coastal menu that changes with the catch.",
             "facts": ["Sea-facing tables", "Mostly non-vegetarian", "Reservation advised on weekends"]},
    "r005": {"area": "Bandra West", "price": 2, "hours": ("12:00", "23:00"),
             "description": "Fresh pasta, wood-fired pizza and tiramisu in a small, lively room.",
             "facts": ["Vegetarian options on every course", "Fresh pasta made daily", "Indoor seating only"]},
    "r006": {"area": "Chandni Chowk", "price": 2, "hours": ("12:00", "23:00"),
             "description": "Tandoor kebabs, butter chicken and naan in the old city, the way Delhi has eaten them for years.",
             "facts": ["Vegetarian and non-vegetarian menu", "Family seating upstairs", "Busy at dinner"]},
    "r007": {"area": "Connaught Place", "price": 3, "hours": ("12:00", "23:00"),
             "description": "Modern continental plates and a long wine list in a calm, high-ceilinged dining room.",
             "facts": ["Tasting menu on weekends", "Vegetarian options", "Smart casual"]},
    "r008": {"area": "Jayanagar", "price": 1, "hours": ("12:00", "22:30"),
             "description": "Crisp dosas, idli, vada and filter coffee, served the Bengaluru way.",
             "facts": ["Vegetarian only", "Quick service", "Unlimited sambar"]},
    "r009": {"area": "Koregaon Park", "price": 2, "hours": ("12:00", "23:00"),
             "description": "An all-day kitchen with North Indian, Chinese and continental dishes under one roof.",
             "facts": ["Vegetarian and non-vegetarian menu", "Large tables for groups", "Outdoor seating"]},
    "r010": {"area": "C-Scheme", "price": 2, "hours": ("12:00", "22:30"),
             "description": "A Rajasthani thali with dal baati churma, gatte ki sabzi and ker sangri, served until you say stop.",
             "facts": ["Vegetarian only", "Unlimited thali", "Seating on low tables"]},
    "r011": {"area": "Abids", "price": 2, "hours": ("12:00", "23:00"),
             "description": "Dum biryani cooked in sealed pots, with mirchi ka salan, haleem and double ka meetha.",
             "facts": ["Mostly non-vegetarian", "Biryani by the pot for groups", "Popular at lunch"]},
    "r012": {"area": "Besant Nagar", "price": 1, "hours": ("12:00", "22:00"),
             "description": "Filter coffee, idli, pongal and light South Indian snacks a short walk from the beach.",
             "facts": ["Vegetarian only", "Filter coffee by the tumbler", "Closes early"]},
}

CITIES = sorted({r[2] for r in RESTAURANTS} | {"kolkata", "ahmedabad"})
CUISINES = sorted({r[3] for r in RESTAURANTS})
DEFAULT_RESTAURANT_ID = "r001"

# Bookable half-hour slots, 12:00 to 22:30.
SLOT_GRID = [f"{h:02d}:{m:02d}" for h in range(12, 23) for m in (0, 30)]
OPENING = "11:00"
CLOSING = "23:00"
