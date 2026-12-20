# VastuNetra v2 – plan (draft for approval)

Suggestions from the senior review (19 Dec 2026), turned into four features. **Nothing is built until each
feature's plan is approved.** Every feature keeps the project rules in `CLAUDE.md`: same API style, same
permissions, tests for everything, `docs/API.md` updated, no fabricated AI results.

| # | Feature | Size | Risk | Needs a decision? |
|---|---|---|---|---|
| A | Dark / light mode (website + app) | small | low | no |
| B | Vendor types: plumber, electrician, carpenter/furniture, architect … | small | low | yes – D2 |
| C | Indian languages, one choice for website + app | large | medium | yes – D1 |
| D | AI assistant: text and voice chat | large | high | yes – D3 (project rule) |

Order: **A → B → C → D**. Each one ends with all tests passing and a commit, so the project always works.

---

## Decisions needed first

| | Question | Options | My suggestion |
|---|---|---|---|
| D1 | Which languages? | 12 now (list below) · all 22 scheduled languages · your own list | 12 now; the design allows adding the rest later without code changes |
| D2 | Architect = vendor only, or also a login role? | vendor type only · new "Architect" role (sees drawings/progress, no finance) | vendor type now; a role is a separate, larger module |
| D3 | AI assistant engine | **Sarvam API** (online, paid after free credits) · **local open models** (free, offline) | see section D – Sarvam breaks the rule "No paid AI APIs", so it needs your explicit change of that rule |
| D4 | Who checks translations? | native speakers in your team/college · leave marked "machine-translated" | at least Hindi + Marathi checked by a person before the demo |

---

## A. Dark / light mode – ✅ built (19 Dec 2026)

**What the user sees**
- A switch in the user menu (website) and on the home screen header (app): Light · Dark · Same as phone/computer.
- The choice is saved on the user's account, so the website and the app match.

**Changes**
- Backend: `users.theme` (`light` | `dark` | `system`, default `system`); returned by `GET /api/auth/me`; changed by
  the new `PATCH /api/auth/me/preferences` (also used for language in C). Migration + tests.
- Website: a dark set of the Strata colour tokens in `styles.css` (`[data-theme="dark"]`): dark concrete ground,
  light ink, stage colours re-checked for contrast (WCAG AA, 4.5:1 for text). Charts read colours from the tokens.
- App: `VN.darkTheme()` next to `VN.theme()`; `MaterialApp(themeMode: …)`.
- Login/register pages follow the computer/phone setting (no account yet).

**Tests:** preference endpoint (valid/invalid values, own account only); website renders both themes; app switches theme.
**Effort:** about half a day.

---

## B. Vendor types (trades)

**What the user sees**
- Each vendor gets a **type**: Material supplier · Contractor · Plumber · Electrician · Carpenter / Furniture ·
  Architect · Labour contractor · Other.
- Filter vendors by type; the type shows in the vendor list, expense form, finance report and Excel export.
- Spending by vendor type on the Finance summary (e.g. "Electrician ₹1.2 L").

**Changes**
- Backend: `vendors.vendor_type` (CHECK list, default `other`, existing vendors → `other`); schema validation; filter
  `GET /api/finance/vendors?type=electrician`; report + export columns. Migration (CHECK constraint by hand),
  `docs/API.md`, `docs/FINANCE.md`.
- Demo seed: the 4 demo vendors get real types.
- Website + app: type picker and filter.

**Not included:** an Architect **login role** (decision D2). If wanted, it gets its own plan: what an architect may see
and do, project role rules, tests for every permission.

**Tests:** create/edit/filter by type, invalid type → 422, reports include the type, permissions unchanged.
**Effort:** about half a day.

---

## C. Indian languages (website + app + reports)

**Proposed 12 languages (D1):** English, हिन्दी Hindi, मराठी Marathi, বাংলা Bengali, தமிழ் Tamil,
తెలుగు Telugu, ಕನ್ನಡ Kannada, മലയാളം Malayalam, ગુજરાતી Gujarati, ਪੰਜਾਬੀ Punjabi, ଓଡ଼ିଆ Odia, অসমীয়া Assamese.
Urdu (right-to-left layout) and the other scheduled languages can follow later.

**What the user sees**
- A language menu showing each language in its own script, on the login page, in the user menu and in the app.
- Choosing a language changes the website **and** the app (saved on the account, `users.language`).
- Numbers, dates and ₹ amounts in Indian format (lakh/crore) in every language.
- PDF reports in the chosen language.

**What gets translated** (about 1,300 pieces of text in total)
| Part | Approx. pieces | How |
|---|---|---|
| Website labels, buttons, messages | ~750 | `react-i18next`, one JSON file per language in `frontend/src/locales/` |
| App screens | ~200 | Flutter `gen_l10n` ARB files in `mobile/lib/l10n/` |
| Server error messages | ~100 | error **codes** stay; the website/app show the translated text for each code |
| PDF / Excel reports | ~150 | report labels per language; Noto fonts (OFL) for each script, which also fixes "Rs" → ₹ |

**Not translated:** data people type (project names, notes), audit log details, code, docs.
AI results keep their numbers; their labels ("Requires manual verification", stage names) are translated.

**How the translations are made**
1. All English text moved into the language files (no visible change; tests prove it).
2. First drafts made with **IndicTrans2** (AI4Bharat, MIT licence, runs locally – fits the project rules), plus a
   fixed glossary for construction terms (RCC, plastering, bill, GST …) so they are translated the same way everywhere.
3. Each language marked "machine-translated" until a person checks it (D4). A checklist file lists what is checked.

**Changes**
- Backend: `users.language` (default `en`), same preferences endpoint as A; report service takes the language;
  fonts in `backend/app/fonts/`. Error replies keep `code`; no change to the error format.
- Website: i18n setup, language menu, every page switched to translation keys, `Intl` number/date formats.
- App: Flutter localisation, language menu, Noto fonts for the scripts.
- A test fails if any language file is missing a key, so no screen shows half English by accident.

**Effort:** about 3–4 days (most of it moving every text into keys and checking each screen in a few scripts).
**Risk:** longer words in some languages can break layouts → screenshots of key screens in Hindi, Tamil and Malayalam.

---

## D. AI assistant (text and voice)

> **Superseded by the detailed plan in [`docs/PLAN_ASSISTANT.md`](PLAN_ASSISTANT.md)** (adds call mode; local engine
> without a chat LLM because of the laptop's 7.8 GB RAM). The section below is the first outline.

**What the user sees**
- A "Ask VastuNetra" button (website) and a chat tab (app).
- Type or **speak** a question in their language; get a written answer and, if wanted, a **spoken** answer.
- Examples: "How much has been spent on RCC?" · "Which photos are waiting for me?" ·
  "What stage is the kitchen at?" · "Explain why this photo was marked suspicious."
- Workers get the simple version: their photos and payments only, big microphone button.

**How it stays honest (project rule 1 and 2)**
- The assistant does **not** invent facts. It answers by calling the **same services and permission checks** the
  website uses (e.g. progress, finance summary, review inbox) for the logged-in user. A Worker cannot get finance data.
- Every answer shows **where the numbers came from** (e.g. "Finance summary, Sai Residency, today").
- If the data does not answer the question, it says so. It never creates AI stage/progress results; it only reads
  the stored ones, with their confidence and "Requires manual verification".
- It **cannot change anything** (no approving, paying or editing) in this version – read-only.
- Conversations are logged in the audit log (question type, not the full text) and can be switched off by the Admin.

**Engine – decision D3**

| | Option 1: Sarvam API (online) | Option 2: local open models (offline) |
|---|---|---|
| Chat | Sarvam chat model | a small open chat model on the laptop |
| Speech → text | Sarvam speech-to-text (Indian languages) | AI4Bharat IndicConformer (open) |
| Text → speech | Sarvam text-to-speech | AI4Bharat Indic Parler-TTS (Apache 2.0) |
| Quality in Indian languages | very good | fair; weaker answers |
| Speed | fast | slow on a laptop CPU (seconds to tens of seconds) |
| Cost | free credits, then **paid** per use | free |
| Privacy | questions + the data in answers are **sent to Sarvam's servers** | nothing leaves the laptop |
| Fits `CLAUDE.md` rules? | **No** – "No paid AI APIs" must be changed by you | yes |
| Needs | API key in `.env` only, internet | ~5–8 GB more downloads, more RAM |

Whichever is chosen sits behind one `AssistantEngine` interface, so it can be swapped later, and tests use a
stand-in engine (like `AI_PIPELINE_FACTORY` today).

**Changes**
- `ai/vastunetra_ai/assistant/` (engine interface, Sarvam or local engine, speech in/out).
- Backend: `POST /api/assistant/ask` (text), `POST /api/assistant/voice` (audio in → text + optional audio out),
  a fixed list of read-only "tools" mapped to existing services, rate limit per user, size limit for audio.
  `docs/API.md`, `docs/AI_PIPELINE.md` (assistant section with limitations).
- Website: chat panel, microphone (browser recording), play answer.
- App: chat tab, hold-to-talk button (needs microphone permission).

**Tests:** permission tests for every tool (Worker/Engineer/PM/Admin, non-members), "no data → says so",
no write actions possible, engine errors shown clearly, stand-in engine in all tests.
**Effort:** about 4–6 days. **Risk:** high – answer quality, speed (local) or cost/privacy (Sarvam).

---

## Summary

| Feature | New tables/columns | New endpoints | Website | App | Effort |
|---|---|---|---|---|---|
| A Dark mode | `users.theme` | `PATCH /auth/me/preferences` | yes | yes | ½ day |
| B Vendor types | `vendors.vendor_type` | filter on vendors list | yes | yes | ½ day |
| C Languages | `users.language` | (same preferences endpoint) | yes | yes | 3–4 days |
| D Assistant | assistant settings + audit | `/assistant/ask`, `/assistant/voice` | yes | yes | 4–6 days |

After each feature: all backend, website, AI and app tests pass; `CLAUDE.md`, `docs/API.md` and the README are
updated; a new APK is built.
