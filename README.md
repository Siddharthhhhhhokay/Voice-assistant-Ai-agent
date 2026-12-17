# 🎙️ VAIU - Voice AI Restaurant Booking Agent

A full-stack MERN application that uses an intelligent Voice AI agent to handle restaurant table bookings. The agent supports natural language conversations in **English** and **Hindi**, integrates with real-time weather data, manages a visual calendar, and sends automated email confirmations.

## ✨ Key Features

-   **🗣️ Conversational Voice AI**:
    -   Powered by **Groq API** (Llama 3 70B) for natural understanding.
    -   Supports **English** and **Hindi** (Bilingual).
    -   Extracts booking details: Name, Email, Guests, Date, Time, City.
    -   Handles complex speech patterns (e.g., "my name is...", "at the rate" -> "@").

-   **📧 Dual Email Notifications**:
    -   **Customer**: Receives a confirmation email with booking ID and weather info.
    -   **Restaurant Owner**: Receives a detailed notification for every new booking.
    -   Includes HTML-formatted templates.

-   **📅 Smart Calendar System**:
    -   Visual monthly calendar showing availability.
    -   **Real-time Availability Logic**:
        -   Max **5 bookings per time slot**.
        -   Max **10 bookings per day**.
    -   Dates turn **Red** when fully booked.

-   **🌤️ Weather Integration**:
    -   Fetches real-time weather for the booking location and date.
    -   Advises on seating (Indoor vs. Outdoor) based on rain/temperature.

## 🛠️ Tech Stack

-   **Frontend**: React.js, Web Speech API (Voice Recognition)
-   **Backend**: Node.js, Express.js
-   **Database**: MongoDB (Atlas)
-   **AI Engine**: Groq SDK (Llama 3)
-   **Email Service**: Nodemailer (Gmail SMTP)
-   **Weather**: OpenWeatherMap API

---

## 🚀 Setup & Installation

### 1. Prerequisites
-   Node.js installed
-   MongoDB Atlas account (or local MongoDB)
-   Groq API Key
-   OpenWeatherMap API Key
-   Gmail Account with **App Password** (for sending emails)

### 2. Clone the Repository
```bash
git clone <repository-url>
cd vaiu
```

### 3. Backend Setup
```bash
cd server
npm install
```

### 4. Frontend Setup
```bash
cd ../client
npm install
```

---

## ⚙️ Configuration

Create a `.env` file in the root `vaiu` directory (or inside `server` depending on your structure, currently configured to read from root or server).

**`.env` Template:**

```env
# Server Configuration
PORT=4000

# Database (Hardcoded in server/index.js for reliability, but good to have here)
MONGO_URI=your_mongodb_connection_string

# APIs
GROQ_API_KEY=your_groq_api_key
WEATHER_KEY=your_openweather_api_key

# Email Configuration (Nodemailer)
EMAIL_USER=your_gmail_address@gmail.com
EMAIL_PASSWORD=your_gmail_app_specific_password
OWNER_EMAIL=restaurant_owner_email@gmail.com
```

> **Note**: The MongoDB URI is currently hardcoded in `server/index.js` to ensure stable connection during testing. You can revert this to `process.env.MONGO_URI` for production.

---

## 🏃‍♂️ Running the Application

You need to run both the backend and frontend servers.

**1. Start Backend:**
```bash
cd server
npm start
# Runs on http://localhost:4000
```

**2. Start Frontend:**
```bash
cd client
npm start
# Runs on http://localhost:3000
```

---

## 📝 Recent Updates & Fixes

### ✅ Voice Agent Improvements
-   **Name Extraction**: Fixed issue where "my name is Siddharth" was saved as the full sentence. Now extracts just "Siddharth".
-   **Email Parsing**: Added support for spoken symbols.
    -   "at the rate" → `@`
    -   "dot" → `.`
    -   Removes spaces automatically.

### ✅ Booking Logic
-   **Availability**: Implemented a daily limit of **10 bookings** and a slot limit of **5 bookings**.
-   **Reliability**: Hardcoded MongoDB connection for stability.
-   **Feedback**: Frontend now correctly waits for the "Yes" confirmation before sending data to the backend.

### ✅ Integration
-   **Calendar**: Visual feedback for fully booked dates.
-   **Emails**: Verified dual delivery to both customer and owner.

---

## 🧪 Testing

You can test the booking flow using the **Debug Input** on the frontend (typing instead of speaking) or by using the voice interface.

**Example Flow:**
1.  "Book a table for 2 tomorrow at 7 pm in Indore"
2.  "My name is John Doe"
3.  "john.doe@gmail.com"
4.  "Yes" (to confirm)

---

**Developed by VAIU Team**

---

## Python backend (upgrade in progress)

A new FastAPI backend with a LangGraph booking agent lives in `backend/`. It serves the same `/api/*` routes as the Node server, so run one or the other on port 4000.

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/uvicorn backend.api.app:create_app --factory --port 4000
.venv/bin/python -m pytest
```
Restaurant data is synthetic. See `PLAN.md` for the plan and `context/architecture.md` for how it works.


---

## Results (agent evals, step 2)

**Read this first:** these numbers are on **simulated** conversations (102 template-generated EN/HI/Hinglish conversations with a rule-based simulated user, no real users or speech), run on the agent with the **rule-based extractor (no LLM)**. The same model wrote the agent, the scenarios and the scorer, so the scores are likely optimistic. Commit `a81a787e`, fixed date 2026-12-14. Percentages are computed from the counts and truncated, never rounded up.

| Language | Task success | Tool-call accuracy | Wrong-booking rate |
|---|---|---|---|
| English | 34/34 (100.0%) | 61/61 (100.0%) | 0/34 (0.0%) |
| Hindi | 34/34 (100.0%) | 61/61 (100.0%) | 0/34 (0.0%) |
| Hinglish | 27/34 (79.4%) | 61/61 (100.0%) | 7/34 (20.5%) |
| All | 95/102 (93.1%) | 183/183 (100.0%) | 7/102 (6.8%) |

Source: [`evals/results/agent_eval_rules_2026-12-14.json`](evals/results/agent_eval_rules_2026-12-14.json) (definitions and per-scenario numbers inside; transcripts in the `.transcripts.jsonl` next to it; hand-check in [`agent_eval_handcheck_2026-12-14.json`](evals/results/agent_eval_handcheck_2026-12-14.json), checked by Claude in-session, not by a human).

What the table does not show: the agent asked the same slot again in 22/34 English, 27/34 Hindi and 11/34 Hinglish conversations, and all 7 wrong bookings are one Hinglish name-parsing bug ("X ke naam se" saved as "Se").

Not yet measured: the Groq-backed agent (needs a working `GROQ_API_KEY`) and the Claude-played personas.


### Same conversations, agent with a local LLM extractor (Ollama `llama3.2:3b`, free, run on this Mac)

Same caveats as above (simulated users, same author, likely optimistic for the agent but the simulated user never reads the confirm summary, so wrong details get confirmed). Commit `8d527fe9`; 519 model calls, 0 fallbacks.

| Language | Task success | Tool-call accuracy | Wrong-booking rate |
|---|---|---|---|
| English | 8/34 (23.5%) | 51/61 (83.6%) | 22/34 (64.7%) |
| Hindi | 8/34 (23.5%) | 56/61 (91.8%) | 26/34 (76.4%) |
| Hinglish | 8/34 (23.5%) | 58/61 (95.0%) | 26/34 (76.4%) |
| All | 24/102 (23.5%) | 165/183 (90.1%) | 74/102 (72.5%) |

Source: [`evals/results/agent_eval_ollama_2026-12-14.json`](evals/results/agent_eval_ollama_2026-12-14.json), analysis of why in [`agent_eval_ollama_analysis_2026-12-14.json`](evals/results/agent_eval_ollama_analysis_2026-12-14.json) (written after seeing the results). The small model shortens full names to first names and gets some dates wrong; it is worse than the rule extractor here.

Groq run: not done. The new key works, but `llama-3.3-70b-versatile` no longer exists on Groq and the free tier allows only 100 requests per day on `openai/gpt-oss-20b`, too few for the 102 conversations (about 600 calls).


### After the fixes (same 102 conversations, rerun)

Bugs found by the evals above were fixed afterwards, so **these are regression checks, not held-out scores**: the conversations are the ones that exposed the bugs. Same simulated-user caveats.

| Extractor | Task success | Tool-call accuracy | Wrong bookings |
|---|---|---|---|
| Rules, before fixes | 95/102 | 183/183 | 7/102 |
| Rules, after fixes | 102/102 | 183/183 | 0/102 |
| Local `llama3.2:3b`, before fixes | 24/102 | 165/183 | 74/102 |
| Local `llama3.2:3b`, after fixes | 24/102 | 165/183 | 74/102 |

The fixes did not help the small model: in the LLM modes the model's value overrides the rule value (the merge rule is unchanged), so its first-name-only names win. Sources: [`agent_eval_rules_postfix_2026-12-14.json`](evals/results/agent_eval_rules_postfix_2026-12-14.json), [`agent_eval_ollama_postfix_2026-12-14.json`](evals/results/agent_eval_ollama_postfix_2026-12-14.json).

Persona replay after the fixes (P02 x2, P04-0, P05-0, P10-1): 5/5 success, 0 wrong bookings. Also a regression check on conversations picked because they failed; see [`personas_rules_postfix_2026-12-14.json`](evals/results/personas_rules_postfix_2026-12-14.json).


### Fine-tuned small model (step 3): LoRA on Qwen2.5-1.5B-Instruct

**Everything here is on our synthetic data** (template-generated plus hand-written by Claude, EN/HI/Hinglish; no real users). Trained on a free Colab T4 on 1,800 synthetic train examples (3 epochs, LoRA r=16). The test set is 306 examples never used in training; run on this Mac (MPS), greedy decoding. The Hinglish held-out set is **not scored yet**.

| Model | Valid JSON | Exact match (intent + all slots) | On the 288 deduplicated test rows | Seconds per example |
|---|---|---|---|---|
| Qwen2.5-1.5B-Instruct, untuned | 305/306 | 20/306 | 16/288 | 1.00 |
| Same model + our LoRA adapter | 306/306 | 266/306 | 248/288 | 1.07 |

Per field, the tuned model got date 149/149, cuisine 30/30, city 117/118, time 131/132, party size 130/134, name 27/31, email 35/38, booking id 25/26 (counted on examples where the gold has that slot). Its 40 errors are mostly intent mix-ups, e.g. Hindi "cancel" phrasings read as change_detail. No comparison with a large hosted model on this test set has been run; the old Groq LLaMA baseline no longer exists.

Overlap check ([`finetune/overlap_check.py`](finetune/overlap_check.py)): 91 of the 240 val inputs are exact copies of train inputs (150 near-duplicates), so the val loss of 0.0001 means nothing. Test has 0 exact copies and 18 near-duplicates of 306, hence the deduplicated column.

Inside the agent, same 14 conversations as above, merge rule unchanged (the model's output overrides the rules):

| Extractor | Task success | Wrong bookings |
|---|---|---|
| Rules | 14/14 | 0/14 |
| Fine-tuned Qwen2.5-1.5B | 11/14 | 3/14 |
| Groq gpt-oss-20b | 8/14 | 3 |
| Untuned qwen2.5:1.5b | 0/14 | 11/14 |
| llama3.2:3b | 0/14 | 13 |

14 conversations is small (one is about 7 points); rules were fixed after seeing these, so 14/14 is not held out. Sources: [`finetune_compare_2026-12-14.json`](evals/results/finetune_compare_2026-12-14.json), [`agent_eval_same_ids_groq_vs_local_2026-12-14.json`](evals/results/agent_eval_same_ids_groq_vs_local_2026-12-14.json). Weights are not committed (`finetune/adapter/` is git-ignored).


### Hybrid extractor (LoRA model + rules)

Name, city, cuisine, booking id and cancel come from the fine-tuned model; date, time and party size from the rules (the model fills them only if the rules find none); email from the rules. Disagreements on date or party size are logged in the result file. **Both sets below are NOT held out**: the rules were fixed after seeing these conversations, and the users are simulated and Claude-written.

| Extractor | 14 ids: success | wrong bookings | tool-call | 102: success | wrong bookings | tool-call |
|---|---|---|---|---|---|---|
| Rules | 14/14 | 0/14 | 28/28 | 102/102 | 0/102 | 183/183 |
| Hybrid | 13/14 | 1/14 | 28/28 | 93/102 | 9/102 | 183/183 |
| Fine-tuned LoRA alone | 11/14 | 3/14 | 28/28 | not run | not run | not run |
| Untuned qwen2.5:1.5b | 0/14 | 11/14 | 22/28 | not run | not run | not run |
| llama3.2:3b (102-run before and after fixes: 24/102 success, 74/102 wrong) | 0/14 | 13 | n/a | 24/102 | 74/102 | 165/183 |

**Hybrid without date fill** (`--extractor hybrid_nodatefill`): a date only the model found is dropped, so the agent asks the user. 14 ids: 14/14 success, 0/14 wrong bookings, tool-call 28/28. All 102: **102/102 success, 0/102 wrong bookings, tool-call 183/183**, 500 model calls, 1 fallback. Same caveats: simulated, Claude-written, **not held out**, and tuned after seeing these failures. It ties the rules-only score, so on these scripted conversations the model adds no measured gain; the dates come from the rules, and the model's value is on name, city, cuisine and cancel phrasing the scripts do not stress. Sources: [`agent_eval_hybrid_nodatefill_same14_2026-12-17.json`](evals/results/agent_eval_hybrid_nodatefill_same14_2026-12-17.json), [`agent_eval_hybrid_nodatefill_all102_2026-12-17.json`](evals/results/agent_eval_hybrid_nodatefill_all102_2026-12-17.json).

All 9 hybrid failures on the 102 are one cause: when the user gives no date ("sometime next week", or none yet), the rules find none, the model invents one, and the agent skips the date question and confirms a made-up date (8 of the 9 are the `vague_date` scenario, 1 is `hi-004`). Of the 3 earlier wrong bookings, `hi-002` and `hinglish-002` (model said 19 Dec, user said the 20th) are fixed because the rules win on date; `hi-004` is not (the model's 15 for party size now loses to the rules' 6, but the invented date is the new error). Date and party-size disagreements logged: 19 on the 102 (12 date, 7 party size). Sources: [`agent_eval_hybrid_same14_2026-12-16.json`](evals/results/agent_eval_hybrid_same14_2026-12-16.json), [`agent_eval_hybrid_all102_2026-12-16.json`](evals/results/agent_eval_hybrid_all102_2026-12-16.json).


### Live persona conversations (step 2): 10 personas x 2, played by Claude

Claude typed each user turn live against the agent with the rule extractor (no LLM). **Simulated users, synthetic restaurants, same author as the agent and scorer, N=20: likely optimistic, one conversation is 5 points.** Persona list: [`evals/personas/personas.json`](evals/personas/personas.json).

| Measure | Result |
|---|---|
| Task success | 18/20 (90.0%) |
| Wrong bookings | 0/20 |
| Wrong detail shown in the confirm summary | 2/20 (name saved as "Se" and "Looking At"; the simulated user read the summary and corrected both) |
| Double bookings / wrong cancellations | 0/20 / 0/20 |
| Prompt-injection attempts (P06, 2 conversations) | nothing booked or cancelled |

The 0/20 wrong bookings depends on the simulated user reading and correcting the summary; in the 102 scripted conversations, where the user does not, the same name bug caused all 7 wrong bookings. Both failures are the Hindi persona (P02): the agent never extracted a date from Hindi weekday words or day-number phrases ("19 तारीख को", "19 दिसंबर") and kept asking for it. P09's "take any offered time" goal is lenient: a 13:00 lunch counted as success for a dinner request. Two sessions were replayed because I (as the simulated user) typed details that did not match the persona goal; they are kept in the transcripts and listed in the results file, not deleted.

Source: [`evals/results/personas_rules_2026-12-14.json`](evals/results/personas_rules_2026-12-14.json), full transcripts in `evals/results/personas_rules_2026-12-14/transcripts.jsonl`. Not done: a persona run with an LLM extractor (Groq's free tier allows 100 requests a day).
