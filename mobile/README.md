# VastuNetra mobile app (Flutter)

Android app for the faculty demo. It talks to the **same Flask backend** as the website: same login,
same data, same AI results. There are no mobile-only endpoints and nothing is simulated.

| Role | What the app shows |
|---|---|
| Worker | Very simple home: **Take photo**, **My photos**, **My payments** (big buttons, three counts) |
| Site Engineer / PM / Admin | **Projects** (verified + reported progress, overdue stages), **To review** (approve / reject photos, optional stage update pre-filled from the AI), **AI verification** (previous + current photo → stage, confidence, progress, before/after slider, change heatmap, authenticity of both photos) |

Rules kept from the website:
- Low-confidence AI results show **"Requires manual verification"**; the AI never changes a stage by itself.
- Photos are uploaded **byte-for-byte as taken** (no resizing), so EXIF reaches the authenticity checks.
- Reject needs a note; "Verified" is offered only to PM/Admin; Workers see only their own photos.
- Tokens are kept in the phone's secure storage (Android Keystore); the web version uses browser storage, like the website.

## Quickest: open it on the phone's home screen (no Android Studio)
1. Build the web version once (after code changes, build again):
   ```powershell
   cd "D:\Vastunetra project\mobile"; D:\flutter\bin\flutter.bat build web --no-web-resources-cdn
   ```
2. With the backend running (`flask run`, no `--host` needed), start the Wi-Fi server from the project root:
   ```powershell
   cd "D:\Vastunetra project"; .\.venv\Scripts\python.exe mobile\tool\serve_web.py
   ```
   It prints the phone address, e.g. `http://192.168.1.5:5181`. It serves the app and forwards `/api` to the
   backend, so no CORS change is needed.
3. Windows Firewall must let the phone in. If the Wi-Fi is set to **Public**, switch it to **Private**
   (Settings → Network & internet → Wi-Fi → your network → Private network) and allow port 5181 once in an
   **administrator** PowerShell:
   ```powershell
   New-NetFirewallRule -DisplayName "VastuNetra mobile app (5181)" -Direction Inbound -Protocol TCP -LocalPort 5181 -Action Allow -Profile Private
   ```
4. On the phone (same Wi-Fi) open that address in **Chrome** → ⋮ menu → **Add to Home screen**. The server
   address is filled in; log in as usual. In this version "Take photo" opens the phone's picker (choose Camera).

## Run it on your Android phone (installed app)

You need: Flutter (installed at `D:\flutter`), **Android Studio** (for the Android SDK), a USB cable, and the
phone and laptop on the **same Wi-Fi** (a mobile hotspot works).

1. **Start the backend so the phone can reach it** (not only 127.0.0.1):
   ```powershell
   cd "D:\Vastunetra project\backend"; ..\.venv\Scripts\Activate.ps1; flask run --host 0.0.0.0
   ```
   If Windows asks, allow Python on **private networks**. Also start `flask ai-worker` as usual.
2. **Find the laptop's Wi-Fi address**:
   ```powershell
   (Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias Wi-Fi*).IPAddress
   ```
3. **Phone:** Settings → About phone → tap *Build number* 7 times → Developer options → turn on **USB debugging**.
   Connect the cable and accept the prompt on the phone.
4. **Run the app**:
   ```powershell
   cd "D:\Vastunetra project\mobile"; D:\flutter\bin\flutter.bat pub get; D:\flutter\bin\flutter.bat run
   ```
5. In the app, **Server address** = the address from step 2 plus `:5000`, e.g. `192.168.1.5:5000`.
   Log in with any website account (e.g. the demo accounts from `flask seed-demo`).

### Install file (APK) without a cable
```powershell
cd "D:\Vastunetra project\mobile"; D:\flutter\bin\flutter.bat build apk --release
```
The file is `mobile\build\app\outputs\flutter-apk\app-release.apk`. Copy it to the phone and open it
(allow "install unknown apps" once). It still needs the backend running on the same Wi-Fi.

### Without a phone
`flutter run -d chrome` shows the screens in Chrome (the camera button opens a file picker there).
The backend must allow the browser origin, so the phone is the intended way to demo.

## Tests
```powershell
cd "D:\Vastunetra project\mobile"; D:\flutter\bin\flutter.bat test
```
Tests use a fake backend that replays the real API reply shapes; they never call the real server.

## Layout
```
lib/api/        api_client.dart (JWT, refresh, errors, multipart), vastu_api.dart (endpoints)
lib/session.dart   who is logged in; roles
lib/ui/         theme (slate + amber), shared widgets, AI result widgets, formatting (₹, %)
lib/screens/    login, worker home, take photo, my photos, my payments,
                staff home, review inbox, photo review, AI verification
test/           api_client_test.dart, screens_test.dart, fake_backend.dart
```

## Known limits
- No offline upload queue yet: without network the upload fails with a clear message (retry later).
- No push notifications; pull down to refresh lists.
- Cleartext HTTP is allowed because the demo backend runs on the laptop without HTTPS. Use HTTPS for a real deployment.
