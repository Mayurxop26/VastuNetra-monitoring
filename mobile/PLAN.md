# VastuNetra mobile app – original plan

> **Status (18 Dec 2026):** built in **Flutter** instead of Expo – see [README.md](README.md) for what exists and how to
> run it. The scope below (Worker upload, Engineer review) was kept and an AI verification screen was added.
> Not built yet from this plan: the offline upload queue and push notifications.

A small **React Native (Expo)** app for the two people who are on site all day: the **Worker** (take and upload
photos, see their payments) and the **Site Engineer** (review photos, update stages). It reuses the existing Flask
API unchanged; the web app stays the place for PMs, finance and reports.

## 1. Scope
| Role | Screens | API used |
|---|---|---|
| Worker | Login · Home (3 big buttons) · Take/upload photo · My photos · My payments | `POST /auth/login`, `GET /projects`, `GET /projects/<id>` (areas), `GET /images/rules`, `POST /areas/<id>/images`, `GET /me/submissions`, `GET /finance/my-payments` |
| Site Engineer | Login · Review inbox · Photo review (before/after, AI suggestion with confidence, authenticity verdict) · Approve / reject with note · Optional stage update · My areas | `GET /reviews/inbox`, `GET /images/<id>/workflow`, `GET /images/<id>/file`, `GET /analysis/results/<id>/heatmap`, `POST /images/<id>/review`, `GET /dashboard` (my_areas) |

Out of scope for the first version: finance entry, budgets, reports, admin, authenticity review queue (PM/Admin
work stays on the web).

## 2. Technical choices
- **Expo (managed)**, TypeScript, React Navigation (stack + bottom tabs), `expo-camera` / `expo-image-picker`,
  `expo-secure-store` for tokens, `expo-file-system` for the offline queue, `@tanstack/react-query` for caching.
- **Auth**: the same JWT pair. Access token in memory, refresh token in SecureStore (never AsyncStorage). An axios
  interceptor refreshes on `TOKEN_EXPIRED`, exactly like `frontend/src/api/client.js`; logout calls `/auth/logout`.
- **Protected images**: fetched with the `Authorization` header (`Image` with `source={{ uri, headers }}`), as the
  web app's `AuthImage` does.
- **Errors**: the API's single format `{"error": {"code", "message", "details"}}` is shown as-is; field details go
  next to the field.
- **Config**: API base URL from `app.config.ts` (`EXPO_PUBLIC_API_URL`), no secrets in the app.

## 3. Photo upload (Worker)
1. Choose project → area → stage (big list items; the last choice is remembered).
2. Take a photo with the camera (preferred) or pick one; show it full screen with "Use photo" / "Retake".
3. **Keep the original bytes and EXIF**: upload the file as taken (no resizing or re-encoding), because the
   authenticity checks (Module 5) need the camera's metadata and untouched pixels.
4. Pre-check on the phone with the same rules the server sends (`GET /images/rules`: types, max size, min
   resolution) so the worker gets an instant message; the server still validates everything.
5. **Offline queue**: when there is no network the upload is stored in the app's files with its form fields and
   retried automatically (exponential back-off) when the phone is back online. The queue is visible ("2 photos
   waiting to upload"). Duplicate uploads are safe: the server rejects a second copy by SHA-256 (`409`).
6. After upload, show the server's warnings (e.g. capture-time order) in plain words.

## 4. Photo review (Site Engineer)
- Inbox grouped by workflow step, oldest first (same as the web "To Review").
- Review screen: before/after with a swipe slider, heatmap toggle, the AI-suggested stage **with its confidence**
  and "Requires manual verification" when it is low, the authenticity verdict. The AI never changes a stage: the
  engineer confirms the optional stage update (pre-filled from the suggestion), exactly as on the web.
- Reject needs a note (the server enforces it). Blocked while an authenticity review is pending (server returns
  `409`, the app explains it).

## 5. Worker UI rules
Very simple, as on the web: three big buttons, large text, one choice per screen, no menus. Works with gloves
(touch targets ≥ 56 px) and in bright sunlight (high contrast). Marathi/Hindi labels can be added later with
`i18next` (the API texts are English today).

## 6. Backend changes needed
None for the first version. Nice to have later:
- Push notifications (Expo push tokens table + sending from `notification_service`).
- A smaller thumbnail size for slow networks.

## 7. Testing and delivery
- Jest + React Native Testing Library for screens; MSW to mock the API.
- Manual test on a low-end Android phone with mobile data turned off/on (offline queue).
- Internal distribution with Expo EAS (APK) for the site team; no store release needed for the project.

## 8. Effort estimate
About 3–4 weeks for one developer: auth + navigation (3 days), Worker upload with camera and offline queue
(1 week), Engineer review (1 week), polish and testing (4–5 days).
