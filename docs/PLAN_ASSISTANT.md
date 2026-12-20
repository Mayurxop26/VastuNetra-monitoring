# Plan – "Ask VastuNetra": in-app voice assistant with call mode

Status: **plan only – waiting for approval** (PLAN_V2 feature D, expanded). Nothing below is built yet.

## 1. What the user gets

Three ways to ask the same assistant, on the **website and the mobile app**:

| Mode | How it works |
|---|---|
| **Type** | Type a question, read the answer (text to text). |
| **Tap to talk** | Tap the mic, speak one question, hear and read the answer (voice to voice). |
| **Call mode** | Tap "Start call": a call-style screen that listens, answers aloud, then listens again by itself – hands-free, like talking on the phone, until you press **End** or say "stop" / "bas" / "band kara". |

Languages in the first version: **English, Hindi, Marathi** (the user picks one; the answer comes back in it).

Example questions:
- "Kitchen walls kuthlya stage la aahe?" → "Kitchen walls: Brickwork, in progress. AI estimate 42.5 % (confidence 55 %, requires manual verification)."
- "RCC par kitna kharcha hua?" → "RCC/Structure: ₹3,05,000 spent of ₹2,90,000 budget – 105 %, over budget."
- "Which photos are waiting for me?" → "4 photos are waiting for your review. The oldest is Ground floor slab, uploaded yesterday."
- Worker: "Maza paisa kiti aala?" → "This month: ₹6,000 approved, ₹1,500 waiting."

**Not** in this version: changing anything (approving, paying, editing stages), a real phone number / telephone
call (see §9), languages other than these three.

## 2. The honesty rule (CLAUDE.md rules 1 and 2)

The assistant **never makes up an answer**. It is built so that it *cannot*:

1. **Understand** – the question is matched to one of a **fixed list of questions it knows** (§4).
2. **Look up** – it calls the **same services and permission checks** the website already uses, as the logged-in user.
   A Worker asking about the budget gets "You don't have access to finance", exactly like the website.
3. **Answer** – the reply is built from a **written template** filled with the real numbers. No AI writes the numbers.
4. **Say where it came from** – every answer shows its source ("Finance summary · Sai Residency · today") and a link
   to that page.
5. **When unsure, say so** – if the question does not match well enough: "Sorry, I didn't understand. You can ask
   about: progress, delays, photos waiting, budget…". In the middle band it asks back: "Did you mean the budget of
   RCC? Say yes or no."
6. AI results it reads (stage, AI progress) always come with their **confidence**, and low-confidence ones say
   **"Requires manual verification"**.

So the only AI parts are **speech → text** and **"which known question is this?"** – both are measured (§8) and both
show their result on screen (the transcript and "I understood: Budget of RCC") so the person can see a mistake.

## 3. Engine – recommended: local and free (decision 1)

Your laptop: Intel i5-11320H, **7.8 GB RAM**, no GPU. The AI worker already uses ~2 GB. So the engine must be small.
A local chat model (LLM) is **not** planned: even a small one needs 3–6 GB of RAM and 10–30 s per answer here, and it
could invent numbers. The fixed-question design above is faster, honest and fits in ~1 GB.

| Part | Local engine (recommended) | Sarvam engine (alternative) |
|---|---|---|
| Speech → text | **faster-whisper "small"**, int8 on CPU (MIT) – ~0.5 GB RAM, ~1–3 s for a 5 s question | Sarvam speech-to-text |
| "Which question is this?" | **multilingual MiniLM** sentence model (`paraphrase-multilingual-MiniLM-L12-v2`, Apache-2.0) matched against example phrasings in en/hi/mr – ~0.5 GB, <0.2 s | same (kept local) |
| Answer text | templates in en/hi/mr | same (kept local) |
| Text → speech | **the device's own voice** (browser `speechSynthesis`, Android text-to-speech) – free, no server RAM | Sarvam text-to-speech |
| Cost / internet | free, works offline | paid after free credits, needs internet |
| Fits CLAUDE.md "No paid AI APIs, local only" | **yes** | **no** – you would change the rule |
| Expected wait per question | ~2–5 s | ~1–2 s |

Both sit behind one `AssistantEngine` interface, so Sarvam can be added later without changing the screens.
Licences are re-checked before downloading.

Known limits of the local engine (will go in `docs/AI_PIPELINE.md`):
- Whisper's Marathi is weaker than its Hindi/English; noisy sites make it worse. Measured in §8, not guessed.
- Device voices: Android has offline Hindi and Marathi voices (may need a one-time voice download in phone
  settings). On Windows, Chrome's Hindi voice may be an online Google voice and Marathi may be missing – then the
  answer is shown as text only, with a note.

## 4. Questions it understands (read-only "tools")

Each maps to an existing service. ✔ = role can ask it; others get a polite "no access" answer.

| # | Question type | Source (existing code) | Worker | Engineer | PM / Admin |
|---|---|---|---|---|---|
| 1 | Project progress (verified / reported / AI %) | `progress_service.project_rollup` | – | ✔ | ✔ |
| 2 | Stage of an area ("kitchen kuthe aahe?") | `progress_service.area_rollup` | – | ✔ | ✔ |
| 3 | AI estimate of an area, with confidence | `progress_service.area_ai_estimate` | – | ✔ | ✔ |
| 4 | Delayed / overdue stages | `project_service.stage_delay` | – | ✔ | ✔ |
| 5 | Photos waiting for me | `workflow_service.inbox` | – | ✔ | ✔ |
| 6 | Why was this photo marked suspicious? (latest) | `authenticity_service` report reasons | own photos | ✔ | ✔ |
| 7 | My photos: approved / waiting / retake | dashboard worker counts | ✔ | ✔ | ✔ |
| 8 | My payments | `finance_service` my-payments | ✔ | – | – |
| 9 | Budget summary of the project | `finance_service` summary | – | own entries only | ✔ |
| 10 | Spend on a stage or category ("RCC var kharch") | `finance_service` budget vs actual | – | – | ✔ |
| 11 | Expenses waiting for my approval | `finance_service.approval_queue_query` | – | – | ✔ |
| 12 | "Open finance / upload a photo" | returns a link the app opens (no action taken) | ✔ | ✔ | ✔ |
| 13 | Help: "what can I ask?" | fixed list for the role | ✔ | ✔ | ✔ |

Names in the question (project, area, stage) are matched against **the user's own projects and areas** and a stage
word list in en/hi/mr (e.g. "slab" → RCC/Structure, "plaster/plastar/प्लास्टर" → Plastering). With one project the
project is assumed; with several and none named it asks "Which project?".

Short follow-ups work: after "Kitchen walls stage?", "and the staircase?" reuses the question type. The context
(project, area, last question type) travels with each request from the app; the server keeps no chat history.

## 5. Call mode – how it works

```
 [Start call] → LISTENING ──(you stop talking ~0.9 s)──▶ THINKING ──▶ SPEAKING ──▶ back to LISTENING
                    ▲  no speech for 20 s → "Are you still there?" → 10 s more → call ends
                    └─ End button · "stop / bas / band kara / thank you" · 10-minute limit
```

- **Turn-taking, one side at a time** (half-duplex). The mic is paused while the answer is spoken, so the assistant
  does not hear itself. Tapping the screen while it speaks stops the answer and starts listening (interrupt).
- **End of speech** is detected on the device by loudness: it measures room noise for the first half second, then a
  question ends after ~0.9 s of quiet, or at 15 s.
- **Call screen:** large state ring (Listening / Thinking / Speaking) that moves with your voice level, live
  captions of both sides, the "I understood: …" line, big red **End** button, Mute. Workers get the same screen –
  it is already one big button.
- The phone screen stays on during a call. Each turn is one normal HTTPS request, so it works over the same Wi-Fi
  setup as the rest of the app (no new ports).

## 6. Changes

**AI package** – `ai/vastunetra_ai/assistant/`
- `engine.py` – `AssistantEngine` interface; `LocalEngine` (faster-whisper + MiniLM); loaded once per process.
- `intents.py` – the question types with example phrasings in en/hi/mr; `match(text, lang)` → type + score.
- `entities.py` – find project / area / stage names (fuzzy, Devanagari and Latin spellings).
- `audio.py` – checks the WAV (16 kHz mono, ≤ 15 s); no ffmpeg needed because the apps send WAV.

**Backend**
- `services/assistant_service.py` – runs a question: match → permission-checked lookup → template answer.
- `blueprints/assistant.py`:
  - `GET /api/assistant/status` – enabled, engine, models ready / warming up, languages.
  - `POST /api/assistant/ask` – `{text, language, context?}` → `{answer, understood, intent, score, sources[], link?, suggestions[], context}`.
  - `POST /api/assistant/voice` – WAV + language + context → the same reply plus `transcript` (one round trip per call turn).
- Settings in `.env.example`: `ASSISTANT_ENABLED`, `ASSISTANT_ENGINE=local`, `ASSISTANT_MATCH_THRESHOLD`,
  `ASSISTANT_CONFIRM_BAND`, `ASSISTANT_MAX_AUDIO_SECONDS=15`, `ASSISTANT_RATE_PER_MINUTE=20`.
- Limits: audio ≤ 15 s / ≤ 1 MB, 20 questions per minute per user (`429 RATE_LIMITED`), engine not ready →
  `503 ASSISTANT_WARMING_UP` with a clear message. All errors in the normal `{"error": …}` format.
- Privacy: **audio and question text are not stored.** The audit log records `assistant.asked` with the question
  *type* and language only. Admin can switch the assistant off (`ASSISTANT_ENABLED=false`).
- `flask assistant-warmup` loads the models before a demo (first load ~20–40 s).
- Tests inject a stand-in engine through `app.config["AI_ASSISTANT_FACTORY"]` (like `AI_PIPELINE_FACTORY`).

**Website**
- "Ask VastuNetra" button in the top of the sidebar (and in the Worker bar) → side panel with chat, language
  choice (EN / हिं / मरा), mic button, "Start call".
- `utils/voice.js` – mic capture (Web Audio, echo cancellation on), loudness end-of-speech, WAV encoding, speaking
  answers with the matching device voice.
- Call screen as in §5, Strata style, works in light and dark mode.

**App (Flutter)**
- "Ask" tab for staff; big "Ask by voice" button on the Worker home.
- New packages (licences checked before adding): `record` (mic, WAV/PCM), `flutter_tts` (device voice),
  `wakelock_plus` (screen on during call). Android `RECORD_AUDIO` permission, asked the first time with an
  explanation.

**Docs** – `docs/API.md` (3 endpoints), `docs/AI_PIPELINE.md` (assistant section: models, licences, limits,
measured accuracy), `CLAUDE.md`, README (setup + warm-up), `docs/DEMO.md` (a 2-minute call-mode demo).

## 7. Tests

- **Backend:** every question type × every role (Worker / Engineer / PM / Admin / non-member → no data leaks;
  non-member projects are never named); "no data" answers; numbers in answers equal the service values;
  low-confidence AI estimates always say "Requires manual verification"; audio size/length/format limits;
  rate limit; warming-up; assistant switched off; nothing is ever changed in the database (row counts before/after).
- **AI package:** intent matching on a labelled question list in en/hi/mr; entity matching; WAV checks
  (real-model tests skip if models are not downloaded, like today).
- **Website:** chat flow, mic permission denied message, call-mode state machine (listening → thinking → speaking →
  listening, end on "stop", idle timeout) with a fake mic and fake speech.
- **App:** same as the website with fakes for mic and voice; `flutter analyze` clean.

## 8. Measuring it honestly

- `ai/scripts/assistant_eval.py questions.csv` → how often the question type is understood correctly, per language.
  I write ~40 questions per language; **you or a native speaker check the Hindi and Marathi wording.**
- `ai/scripts/assistant_eval.py --audio my_questions/` → the same from **your own recordings** (record ~20
  questions each in English, Hindi and Marathi on the phone, some on site with noise). This is the number to quote
  in the report – not a guess.
- Results and the time per question go into `docs/AI_PIPELINE.md`.

## 9. Not included (future scope for the report)

- A real phone line (dial a number): needs a telephony provider (Exotel / Twilio), per-minute charges, company KYC,
  an online backend and a fast online AI.
- Doing things by voice ("approve this expense"): needs confirmation steps and more permission tests.
- More languages: follows feature C (languages); the intent list and templates are built to take more.
- A chat AI that writes free-form answers: only if a model can run here without inventing numbers.

## 10. Steps and effort

| Step | What | Effort |
|---|---|---|
| 1 | Engine interface, question types, templates (en/hi/mr), `/ask`, backend tests | 1.5 days |
| 2 | Speech → text (faster-whisper), `/voice`, warm-up command, eval script | 1 day |
| 3 | Website: chat panel, tap to talk, call mode, tests | 1.5 days |
| 4 | App: Ask tab, Worker voice button, call mode, tests, new APK | 1.5 days |
| 5 | Measure with your recordings, docs, demo script | 0.5 day |
| | **Total** | **about 6 days** |

Each step ends with all backend, website, AI and app tests passing. Downloads (≈ 1 GB of models and the pip /
Flutter packages above) happen at steps 2 and 4.

## 11. Decisions needed from you

1. **Engine:** local and free (recommended, keeps the project rules) or Sarvam (paid/online, changes the rule)?
2. **Languages first:** English, Hindi, Marathi (recommended) – or others?
3. **Who can use it:** all roles, Worker limited to own photos/payments (recommended)?
4. **Translations:** who checks the Hindi and Marathi answer templates?
5. **Recordings:** can you record ~20 test questions per language for §8?
