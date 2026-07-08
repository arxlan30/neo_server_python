# Neo One Server (real backend)

This is the **production HTTP server** for the Neo messaging app. It talks to your **Firebase** project (`neoone-d3486`) and implements the same routes the Flutter app always used:

| Route | What it does |
|-------|----------------|
| `POST /send` | Login with `neo_id` + `pin` |
| `POST /chat` | Conversations, contacts, messages |
| `POST /uploadChat` | Upload chat media (multipart) |
| `GET /media?url=...` | Download media for the app |
| `GET /receive` | Health check (modem uses this) |

**This is separate from** `docs/tools/tcp_gateway_server.py` — that POC script is only for dev/testing dummy data.

---

## Architecture

```
NEO phone (Flutter app)
    ↓ USB / AOA
Modem phone (dumb relay — no login logic)
    ↓ Wi‑Fi / mobile data
This server on your laptop (port 8080)
    ↓
Firebase Firestore + Storage
```

The modem app only forwards bytes. All business logic lives here on the server.

---

## One-time setup (about 10 minutes)

### Step 1 — Install Python

1. Download Python 3.10+ from https://www.python.org/downloads/
2. Run the installer
3. **Check the box** “Add python.exe to PATH”
4. Finish install

### Step 2 — Get your Firebase key file

1. Open https://console.firebase.google.com/
2. Select project **neoone-d3486**
3. Click the **gear icon** → **Project settings**
4. Open the **Service accounts** tab
5. Click **Generate new private key** → confirm
6. Save the downloaded JSON file as:

   ```
   server_modem/firebase-service-account.json
   ```

   (Same folder as this README.)

### Step 3 — Check Firestore has user data

The server looks up users in Firestore collection **`user`** with fields:

- `neo_id` — login username
- `pin` — login password
- `name`, `image`, `role`, `about`, `network_name`, `registered_by`, `docId`

Chat data is stored in:

- Collection **`chat`** — conversation list (`chatId`, `participants`, `participantIds`, …)
- Subcollection **`messages`** under each chat document — individual messages

Collection **`NCD`** is not used by this server (network metadata only).

---

## Supabase Storage (chat images / files)

Chat media uploads go to **Supabase Storage** when configured in `server_modem/.env`.

### What you need from Supabase (one time)

1. Open https://supabase.com/dashboard → your project  
2. **Project Settings → API**  
   - Copy **Project URL** → `SUPABASE_URL`  
   - Copy **service_role** key (secret) → `SUPABASE_SERVICE_KEY`  
3. **Storage** → create a bucket (e.g. `neo-media`)  
   - For simplest setup: make the bucket **public**  
   - Copy bucket name → `SUPABASE_BUCKET`  
4. Add to `server_modem/.env`:

```env
SUPABASE_URL=https://xxxxx.supabase.co
SUPABASE_SERVICE_KEY=eyJhbGciOi...
SUPABASE_BUCKET=neo-media
```

5. Restart the server (`run.bat`)

On startup you should see: `storage=supabase`

**Important:** Use the **Secret** key (`sb_secret_...`) on the server — **not** the Publishable key (`sb_publishable_...`).

If you see `Invalid API key`, run `pip install -r requirements.txt` again (needs `supabase>=2.16.0` for the new key format).

---

## Every time you test (laptop)

### Step A — Start the server

**Option 1 — Windows (double-click):**

```
server_modem/run.bat
```

**Option 2 — Windows (PowerShell):**

```powershell
cd server_modem
.\run.ps1
```

**Option 3 — macOS / Linux:**

```bash
cd server_modem
./run.sh
```

You should see:

```
Neo server listening on http://0.0.0.0:8080
Your laptop IP addresses:
  http://192.168.x.x:8080
```

**Leave this window open.**

### Step B — Allow through Windows Firewall (first time only)

If the modem phone cannot reach the server, allow Python through the firewall when Windows asks, or run:

```powershell
New-NetFirewallRule -DisplayName "Neo Server 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow
```

---

## Every time you test (modem phone)

1. Install/run the **Neo Android Modem** app (`other_os_modem_apps/android_modem`)
2. Connect the **NEO phone** to the modem phone with a **USB OTG** cable
3. Grant USB permission when prompted
4. In the modem app:
   - **Server URL:** `http://YOUR_LAPTOP_IP:8080` (from Step A above)
   - **Use TCP dev POC server:** **OFF**
   - **Neo frame protocol:** **ON**
5. Wait until **AOA** shows `connected`
6. Tap **Start bridge**

The modem log should show lines like `NEO → server` and `Server → NEO`.

---

## Every time you test (NEO phone)

1. Run the Neo messaging app
2. Connect screen → **Connect via AOA**
3. Login with your real `neo_id` and `pin` from Firebase

---

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Server won't start — missing key file | Complete Step 2 above |
| Login returns “Invalid email or password” | Check `neo_id`/`pin` exist in Firestore `users` collection |
| Connect screen says server path failed | Modem: Start bridge ON, correct laptop IP, server window open |
| Firewall blocks phone | Allow port 8080 (see Step B) |
| Wrong collection names | Edit `server_modem/.env` and restart server |
| Image upload 422 / fails | Fix applied — restart server; set Supabase env vars |
| Image upload Supabase error | Bucket exists and is public; service_role key in `.env` |

### Test server from the laptop browser

Open: `http://127.0.0.1:8080/receive` — should show `ok`.

### Test login from PowerShell

```powershell
Invoke-RestMethod -Method POST -Uri "http://127.0.0.1:8080/send" `
  -ContentType "application/json" `
  -Body '{"neo_id":"YOUR_NEO_ID","pin":"YOUR_PIN"}'
```

Should return a user map string (not `false`).

---

## Files

```
server_modem/
  run.sh                  ← start here (macOS / Linux)
  run.ps1 / run.bat       ← start here (Windows)
  requirements.txt
  .env.example            ← copy to .env if needed
  firebase-service-account.json   ← you add this (never commit)
  neo_server/
    __main__.py           ← entry point (python -m neo_server)
    app.py                ← FastAPI app + HTTP routes
    login.py              ← /send
    chat.py               ← /chat
    media.py              ← /uploadChat, /media
    firebase_client.py    ← Firestore
    supabase_storage.py   ← Supabase file uploads
    config.py             ← settings from .env
```

---

## Dev-only POC (do not use for real login)

For testing the USB pipe without Firebase:

```powershell
py -3 docs/tools/tcp_gateway_server.py --host 0.0.0.0 --port 8008
```

On the modem app, turn **Use TCP dev POC server** **ON** and set port **8008**.

That returns dummy users — not your real Firebase data.
