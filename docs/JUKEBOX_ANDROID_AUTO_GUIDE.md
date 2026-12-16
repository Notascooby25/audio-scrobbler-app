# Album Jukebox: Hands-Free Driving & Android Auto Guide

Spin the Album Jukebox from your phone or car—using voice commands, a home-screen button, or automatic Bluetooth triggers—and start playback straight away on **Spotify Connect**.

> **Before you start:** You need an active Spotify Premium account connected to the app, and Spotify needs to be open or recently active on your phone (for example, via Android Auto) so Spotify Connect has an active playback device.

---

## Step 1: Generate your personal shortcut token

1. Open the app and go to **Settings → General → Album Jukebox**.
2. Under **Voice & Phone Shortcut (Android Auto / Driving)**, tap **Generate shortcut token**.
3. Copy the token right away—it is only shown once.
4. Note the **POST URL**, **Header**, and **JSON Body** shown underneath the token.

> **Keep your token private:** Anyone with your token can roll your Jukebox and start playback on your Spotify account. If you ever lose a phone or want to reset access, tap **Rotate shortcut token** or **Revoke token** in the same Settings section.

---

## Step 2: Set up on Android (for Android Auto & Google Assistant)

Android Auto does not allow third-party web apps to add custom buttons directly to the car screen, so the easiest way to trigger the Jukebox hands-free is with the free **HTTP Shortcuts** app on Android.

1. Install **HTTP Shortcuts** from Google Play or F-Droid.
2. Tap **+** to create a new **Regular Shortcut**.
3. Give it a clear name, such as `Spin Jukebox`.
4. Under **Basic Request Settings**:
   - **Method:** `POST`
   - **URL:** `https://<your-app-url>/api/jukebox/roll-and-play` *(use the exact POST URL shown in Settings)*
5. Under **Headers**, add two headers:
   - `X-Jukebox-Token`: `<your-token>`
   - `Content-Type`: `application/json`
6. Under **Request Body**:
   - **Request Body Type:** `Custom Text`
   - **Content:**
     ```json
     {"source": "library"}
     ```
7. Save the shortcut and tap it once while Spotify is open on your phone to test that an album starts playing.

### Ways to trigger it while driving

- **Voice (Google Assistant / Gemini):**
  Say *"Hey Google, run Spin Jukebox in HTTP Shortcuts"*, or create a Google Assistant Routine with a shorter phrase such as *"Spin the jukebox"* that runs the shortcut.
- **Automatic when connecting to your car:**
  Use **Samsung Modes & Routines**, **MacroDroid**, or **Tasker** to run your HTTP Shortcut automatically whenever your phone connects to your car's Bluetooth or Android Auto.

---

## Step 3: Set up on iPhone (Apple Shortcuts & CarPlay / Siri)

1. Open the **Shortcuts** app on your iPhone and tap **+** to create a new shortcut (for example, `Spin Jukebox`).
2. Add the **Get Contents of URL** action.
3. Set the URL to `https://<your-app-url>/api/jukebox/roll-and-play` *(the exact POST URL from Settings)*.
4. Tap **Show More** and set:
   - **Method:** `POST`
   - **Headers:**
     - `X-Jukebox-Token`: `<your-token>`
     - `Content-Type`: `application/json`
   - **Request Body:** `JSON` (or `File` / text), with `source` set to `library`.
5. Say *"Hey Siri, Spin Jukebox"* while driving (or add a **CarPlay** Automation in the Shortcuts app to run it automatically when CarPlay connects).

---

## Customising what the Jukebox picks

You can create separate shortcuts (e.g. `Spin 1001 Albums`, `Spin Rough Trade`, `Spin a Song`) by changing the JSON body:

| Option | Values | Default | What it does |
| --- | --- | --- | --- |
| `source` | `"library"`, `"1001"`, `"rough_trade"`, `"song"` | `"library"` | Picks from your Library, 1001 Albums, Rough Trade Top 100, or a single random song. |
| `mode` | `"any"`, `"unplayed"`, `"least"`, `"most"` | `"any"` | Filters album picks by play history (e.g. `"unplayed"` for records you haven't heard yet). |

Example — pick an unplayed album from **1001 Albums**:

```json
{"source": "1001", "mode": "unplayed"}
```

---

## Troubleshooting

- **"No active Spotify device" / nothing plays:** Open Spotify on your phone or in Android Auto/CarPlay and play/pause a track briefly so Spotify Connect registers your phone as the active device, then run the shortcut again.
- **`401 Unauthorized`:** Check that your `X-Jukebox-Token` header matches the full token (starting with `jbx_`) and hasn't been rotated or revoked in Settings.
- **Car voice assistant doesn't recognise the shortcut:** Keep the shortcut name short and easy to pronounce (for example, `Spin Jukebox` or `Lucky Dip`).
