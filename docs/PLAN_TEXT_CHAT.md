# Plan – "Ask VastuNetra": text-to-text AI chat assistant

Status: **English part built (20 Dec 2026)** – local TF-IDF matcher instead of MiniLM (no download), website panel + app Ask tab; Hindi/Marathi still waiting for approval.
Original status: plan only. This is the typed-chat part of
[`PLAN_ASSISTANT.md`](PLAN_ASSISTANT.md) on its own: no microphone, no speech, no call mode. It is built so voice
and call mode can be added on top later without redoing it.

## 1. What the user gets

- An **"Ask VastuNetra"** chat on the **website** (side panel, opened from the sidebar / Worker bar) and in the
  **mobile app** ("Ask" tab for staff, a big "Ask a question" button on the Worker home).
- Type a question in **English, Hindi or Marathi** – in Devanagari or in Latin letters ("RCC var kharch kiti?",
  "kitchen ka stage kya hai") – and get the answer in the chosen language (EN / हिं / मरा switch in the chat).
- **Suggestion chips** under the box for the role ("Photos waiting for me", "Delayed stages", "My payments" …), so
  a user who does not know what to ask can just tap.
- Each answer shows: the answer, **"I understood: …"**, the **source** ("Progress · Sai Residency · today") and a
  **link** to the page with the details.

Example:

> **You:** RCC par kitna kharcha hua?
> **VastuNetra:** RCC/Structure: ₹3,05,000 kharch hua, budget ₹2,90,000 hai – 105 %, budget se zyada.
> *I understood: spend on a stage · Source: Finance budget vs actual, Sai Residency · Open Finance →*

## 2. The honesty rule (CLAUDE.md rules 1 and 2)

1. The question is matched to one of a **fixed list of question types** (§4).
2. The data comes from the **same services and permission checks** as the website, run as the logged-in user –
   a Worker cannot get finance data, non-members never see another project's name.
3. The answer is a **written template filled with the real numbers** – no AI writes numbers or facts.
4. If the match is weak: "Sorry, I didn't understand. You can ask about: …". If it is close: "Did you mean the
   budget of RCC?" with **Yes / No** buttons.
5. AI results it reads (stage, AI progress) keep their **confidence**, and low ones say
   **"Requires manual verification"**.
6. **Read-only:** it never approves, pays, uploads or edits anything.

## 3. Engine – local and free

Only **one small model** is needed for typed chat: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
(Apache-2.0, ~470 MB download, ~0.5 GB RAM, < 0.2 s per question on the laptop CPU). It finds which known question
the text is closest to, using example phrasings in English, Hindi, Marathi and Latin-letter Hindi/Marathi.
A keyword list backs it up for short or misspelt questions ("kharch", "खर्च", "budget", "pending").

Why not a chat AI (LLM) that writes free answers:
- the laptop has **7.8 GB RAM** and the AI worker already uses ~2 GB; a local LLM needs 3–6 GB and 10–30 s per answer;
- it can **invent numbers**, which breaks rule 1;
- an online one (Sarvam, OpenAI…) is **paid** and sends project data outside – against "No paid AI APIs".

The engine sits behind an `AssistantEngine` interface, so Sarvam or a later model can be swapped in if you decide
to change the rule. If `sentence-transformers` is not installed, the keyword matcher alone still works (lower
accuracy, clearly labelled in `/status`).

## 4. Questions it understands

✔ = role can ask; others get a polite "You don't have access to this" answer.

| # | Question type | Data from (existing code) | Worker | Engineer | PM / Admin |
|---|---|---|---|---|---|
| 1 | Project progress (verified / reported / AI %) | `progress_service.project_rollup` | – | ✔ | ✔ |
| 2 | Stage of an area | `progress_service.area_rollup` | – | ✔ | ✔ |
| 3 | AI estimate of an area, with confidence | `progress_service.area_ai_estimate` | – | ✔ | ✔ |
| 4 | Delayed / overdue stages | `project_service.stage_delay` | – | ✔ | ✔ |
| 5 | Photos waiting for my review | `workflow_service.inbox` | – | ✔ | ✔ |
| 6 | Why a photo was marked suspicious | authenticity report reasons | own photos | ✔ | ✔ |
| 7 | My photos: approved / waiting / retake | dashboard worker counts | ✔ | ✔ | ✔ |
| 8 | My payments | `finance_service` my payments | ✔ | – | – |
| 9 | Budget summary | `finance_service` summary | – | own entries | ✔ |
| 10 | Spend on a stage or category | `finance_service` budget vs actual | – | – | ✔ |
| 11 | Expenses waiting for my approval | `finance_service.approval_queue_query` | – | – | ✔ |
| 12 | "Open finance / upload photos" | returns a link only | ✔ | ✔ | ✔ |
| 13 | Help: "what can I ask?" | fixed list for the role | ✔ | ✔ | ✔ |

- **Names** (project, area, stage) are matched against the user's **own** projects and areas plus a stage word list
  in en/hi/mr ("slab" → RCC/Structure, "plaster / प्लास्टर" → Plastering). One project → assumed; several and none
  named → "Which project?" with buttons.
- **Follow-ups:** after "Kitchen walls stage?", typing "and staircase?" reuses the question type. The small context
  (project, area, last question type) is sent back by the app with each message; the server keeps no chat history.

## 5. Changes

**AI package** – `ai/vastunetra_ai/assistant/`
- `engine.py` – `AssistantEngine` interface, `LocalTextEngine` (MiniLM + keywords), loaded once per process.
- `intents.py` – question types with example phrasings (en, hi, mr, Latin-letter hi/mr).
- `entities.py` – project / area / stage name finding (Devanagari and Latin spellings, small typos).
- `templates/` – answer texts per question type in en / hi / mr.

**Backend**
- `services/assistant_service.py` – match → permission-checked lookup → template answer.
- `blueprints/assistant.py`:
  - `GET /api/assistant/status` → enabled, engine, ready / warming up, languages, suggestions for the role.
  - `POST /api/assistant/ask` → body `{text (≤ 300 chars), language, context?}` →
    `{answer, understood, intent, score, confirm?, sources[], link?, suggestions[], context}`.
- `.env.example`: `ASSISTANT_ENABLED`, `ASSISTANT_MATCH_THRESHOLD`, `ASSISTANT_CONFIRM_BAND`,
  `ASSISTANT_RATE_PER_MINUTE=30`.
- Errors in the usual format: `422` empty/too long text, `429 RATE_LIMITED`, `503 ASSISTANT_WARMING_UP`,
  `503 ASSISTANT_DISABLED`.
- **Privacy:** question text is **not stored**. The audit log gets `assistant.asked` with question type + language
  only. Admin can turn the assistant off.
- `flask assistant-warmup` loads the model before a demo. Tests inject a stand-in engine via
  `app.config["AI_ASSISTANT_FACTORY"]`.

**Website** – `components/AssistantPanel.jsx`
- Side panel (full screen on phones): message list, typing box, language switch, suggestion chips, Yes/No
  confirm buttons, source + link under each answer, "Thinking…" state, clear errors ("Assistant is starting, try
  again in a few seconds"). Strata style, light and dark mode, keyboard accessible (Enter sends, Esc closes).
- Conversation kept only in the open tab (cleared on logout).

**App** – `screens/assistant_screen.dart`
- Same chat for staff (new "Ask" tab) and Workers (big button on home → simple chat with large suggestion buttons).
- No new Flutter packages needed.

**Docs** – `docs/API.md` (2 endpoints), `docs/AI_PIPELINE.md` (assistant section: model, licence, limits,
measured accuracy), `CLAUDE.md`, README (install + warm-up), `docs/DEMO.md` (a 1-minute chat demo).

## 6. Tests

- **Backend:** each question type × each role (Worker / Engineer / PM / Admin / non-member) – no data leaks and
  no other project names; numbers in answers equal the service values; "no data" answers; low-confidence AI answers
  say "Requires manual verification"; confirm band; text limits; rate limit; disabled / warming up; database row
  counts unchanged after any question (read-only proof).
- **AI package:** matching accuracy on a labelled question list in each language; name finding; template filling.
- **Website:** send / receive, suggestions, confirm Yes/No, link opens the page, errors, Worker view.
- **App:** same with the fake backend; `flutter analyze` clean.

## 7. Measuring it honestly

`ai/scripts/assistant_eval.py questions.csv` → share of questions understood correctly, per language and per
question type, plus time per question. I write ~40 questions per language; **a native speaker checks the Hindi and
Marathi wording and adds their own ways of asking.** The measured number goes into `docs/AI_PIPELINE.md` and the
report – not a guess.

## 8. Steps and effort

| Step | What | Effort |
|---|---|---|
| 1 | Engine, question types, names, templates (en/hi/mr), `/status` + `/ask`, backend + AI tests | 1.5 days |
| 2 | Website chat panel + tests | 0.5 day |
| 3 | App chat (staff tab + Worker button) + tests, new APK | 0.5 day |
| 4 | Evaluation script, accuracy run, docs, demo script | 0.5 day |
| | **Total** | **about 3 days** |

Downloads (asked before each): `sentence-transformers` (pip, Apache-2.0) and the MiniLM model (~470 MB).
Each step ends with all backend, website, AI and app tests passing.

## 9. Later (not in this plan)

Voice (tap to talk) and call mode – see `PLAN_ASSISTANT.md` steps 2–4; they reuse this engine and `/ask`.
Doing actions by chat, more languages (feature C), and a free-form chat AI remain future scope.

## 10. Decisions needed from you

1. **Languages first:** English, Hindi, Marathi (recommended)?
2. **Who can use it:** all roles, Worker limited to own photos/payments (recommended)?
3. **Translations:** who checks the Hindi and Marathi answers and example questions?
4. **Engine:** local MiniLM (recommended, keeps the rules) – or Sarvam (paid/online, changes the rule)?
