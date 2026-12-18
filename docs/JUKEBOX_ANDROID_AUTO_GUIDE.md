# Album Jukebox: Hands-Free Driving & Android Auto Guide

Spin the Album Jukebox from your phone or car—using voice commands, a home-screen button, or automatic Bluetooth triggers—and start playback straight away on **Spotify Connect**.

> **Before you start:**
> 1. You need an active **Spotify Premium** account connected to the app.
> 2. Open **Settings → Scrobble** and tap **Reconnect Spotify** once so Spotify grants playback control permissions.
> 3. Keep Spotify installed and signed in on your phone (if Spotify was force-closed, opening it once lets Spotify Connect find your phone).

---

## Step 1: Generate your personal shortcut token

1. Open the app and go to **Settings → General → Album Jukebox**.
2. Under **Voice & Phone Shortcut (Android Auto / Driving)**, tap **Generate shortcut token**.
3. Copy the token right away—it is only shown once.
4. Use the **Copy URL** and **Copy JSON** buttons underneath so you do not have to type them on your phone.

> **Keep your token private:** Anyone with your token can roll your Jukebox and start playback on your Spotify account. If you ever lose a phone or want to reset access, tap **Rotate shortcut token** or **Revoke token** in the same Settings section.

---

## Step 2: Set up on Android (Android Auto App or HTTP Shortcuts)

### Option A: Native Android Auto App (`Scrobbler Jukebox` APK)

If you want dedicated car-screen menus in Android Auto (**My Jukeboxes**, **Spin**, **Decades**, and **Forgotten**) plus a tap-to-build **Jukebox Customiser** on your phone, you can install the companion APK built from `android/` in this repository:

1. Download **ScrobblerJukebox.apk** directly from this repository's **Releases** page (`android-latest`) on GitHub, or build it yourself (`cd android && ANDROID_HOME=/opt/android-sdk gradle assembleDebug`) and install it on your phone.
2. Enable Android Auto's **Unknown sources** setting on your phone (required for **Scrobbler Jukebox** to appear in Android Auto's **Customise launcher**):
   - Open phone **Settings → Android Auto** → scroll to the bottom and tap **Version** 10 times to unlock Developer settings.
   - Tap **⋮** (top-right) → **Developer settings** → tick **Unknown sources**.
   - Force-stop **Android Auto** in your phone's app settings (or restart your phone) if **Scrobbler Jukebox** does not show in **Customise launcher** straight away.
3. Open **Scrobbler Jukebox** on your phone (if you already saved settings previously, tap **Setup** in the top-right to open them) and enter:
   - **Server URL:** your root site address only, e.g. `https://<your-app-url>` *(do **not** paste the `/jukebox/roll-and-play` URL used for HTTP Shortcuts; from v0.65.1 onwards the app will also strip `/jukebox/...` automatically if pasted)*
   - **Jukebox Shortcut Token:** your `jbx_…` token from Step 1
   - **Cloudflare Access (optional):** `CF-Access-Client-Id` and `CF-Access-Client-Secret` if your site sits behind Cloudflare Access
4. Tap **Save Settings** (which tucks the Setup panel back away) and **Test Connection** (confirms Today's Daily Pick and your Forgotten Favourites list load).
5. Tap **+ New** under **My Custom Jukeboxes** to build custom one-tap presets without typing JSON—pick an optional title, **Albums** or **Singles**, a collection or smart source (`Listening History`, `Time Capsule`, `Gig Prep`, `BBC 6 Music Finds`, `Friends' Recommendations`), optional **Play Count Mode** (`Heavy Rotation`, `Hidden Gems`, `Recent Obsessions`, `Unplayed`, etc.), **Queue Order** (`Random`, `Most Played First`, `Least Played First`, `Newest First`), optional **Decades** (e.g. `80s` + `90s`), and optional **Genres** (e.g. `Pop`).
6. Use **Hide** / **Unhide** on any custom or standard profile (all clearly labelled `- (Album)` or `- (Singles)`) to keep your main list and Android Auto tabs tidy, or tap **Help** in the top bar for a full setup and profile guide.
7. In your car, open **Scrobbler Jukebox** in Android Auto to browse **My Jukeboxes**, **Spin**, **Decades**, and **Forgotten** (hidden profiles are omitted automatically).
8. **Updates without losing settings:** When a new APK build is published to `android-latest`, the phone app shows an **Update available** banner with **Install Update** (downloads the APK inside the app with live progress and opens Android's installer directly) and **GitHub Release** buttons (or tap **Check for updates** in the version footer). As long as CI signs releases with your persistent keystore (`ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, and `ANDROID_KEY_PASSWORD` in GitHub Repository Secrets), installing the new APK overwrites the existing app in place and preserves your Server URL, `jbx_` token, Cloudflare Access credentials, and custom presets. *(If your phone currently has an earlier debug-signed build installed, uninstall it once before installing the first release-signed APK.)*

### Option B: HTTP Shortcuts (Voice / Automation)

If you prefer not to sideload an APK, you can trigger the Jukebox with the free **HTTP Shortcuts** app on Android:

1. Install **HTTP Shortcuts** from Google Play or F-Droid.
2. Tap **+** and choose **Regular Shortcut** *(do not choose Browser Shortcut)*.
3. Give it a clear name, such as `Spin Jukebox`.
4. Under **Basic Request Settings**:
   - **Method:** `POST`
   - **URL:** `https://<your-app-url>/jukebox/roll-and-play` *(use the exact POST URL shown in Settings—note there is no `/api` prefix)*
5. Under **Request Headers**, add:
   - `X-Jukebox-Token`: `<your-token>`
   - `Content-Type`: `application/json`
   - **If your site uses Cloudflare Access**, also add your Cloudflare Service Token headers:
     - `CF-Access-Client-Id`: `<your-service-token-client-id>`
     - `CF-Access-Client-Secret`: `<your-service-token-client-secret>`
6. Under **Request Body**:
   - **Request Body Type:** `Custom Text`
   - **Content:**
     ```json
     {"source": "library"}
     ```
7. Under **Response Handling**:
   - **Display Type:** `Toast` (or `Quiet / Show nothing`) — **do not** leave it on Browser/WebView.
8. Save the shortcut and tap it once while Spotify is open on your phone to test that an album starts playing.

### Ways to trigger it while driving

- **Automatic when connecting to your car (most reliable):**
  Use **Samsung Modes & Routines**, **MacroDroid**, or **Tasker** to wake Spotify and run your HTTP Shortcut automatically whenever your phone connects to your car's Bluetooth or Android Auto.
- **Voice (Google Assistant / Gemini):**
  Say *"Hey Google, run Spin Jukebox in HTTP Shortcuts"*, or create a Google Assistant Routine with a shorter phrase such as *"Spin the jukebox"* that runs the shortcut. *(Note: some Android/Gemini versions restrict third-party HTTP Shortcuts by voice, in which case Bluetooth/MacroDroid automation is much more reliable.)*

---

## Step 3: Set up on iPhone (Apple Shortcuts & CarPlay / Siri)

1. Open the **Shortcuts** app on your iPhone and tap **+** to create a new shortcut (for example, `Spin Jukebox`).
2. Add the **Get Contents of URL** action.
3. Set the URL to `https://<your-app-url>/jukebox/roll-and-play` *(the exact POST URL from Settings)*.
4. Tap **Show More** and set:
   - **Method:** `POST`
   - **Headers:**
     - `X-Jukebox-Token`: `<your-token>`
     - `Content-Type`: `application/json`
     - *(If behind Cloudflare Access)* `CF-Access-Client-Id` and `CF-Access-Client-Secret`
   - **Request Body:** `JSON` (or `File` / text), with `source` set to `library`.
5. Say *"Hey Siri, Spin Jukebox"* while driving (or add a **CarPlay** Automation in the Shortcuts app to run it automatically when CarPlay connects).

---

## Customising what the Jukebox picks

You can create separate shortcuts (e.g. `Spin 1001 Albums`, `Spin Rough Trade`, `Spin a Song`, `Daily Pick`, `Forgotten Favourites`) by changing the JSON body:

| Option | Values | Default | What it does |
| --- | --- | --- | --- |
| `source` | `"library"`, `"1001"`, `"rough_trade"`, `"song"`, `"history"`, `"on_this_day"`, `"gig_prep"`, `"bbc_6music"`, `"friends_recs"`, `"daily"`, `"forgotten"` | `"library"` | Picks an album (`library`, `1001`, `rough_trade`, `daily`), a single-track queue up to 75 songs (`song`, `history` Listening History, `on_this_day` Time Capsule, `gig_prep` Gig Prep, `bbc_6music` BBC 6 Music Finds, `friends_recs` Friends' Recommendations padded with matching artists/genres), or a Forgotten Favourite (`forgotten`). |
| `mode` | `"any"`, `"unplayed"`, `"least"`, `"most"`, `"heavy"`, `"hidden_gems"`, `"recent"` | `"any"` | Filters picks by play history. Albums use `any`, `unplayed`, `least`, `most`; singles also support `heavy` (Heavy Rotation), `hidden_gems` (1–2 plays ever), and `recent` (Recent Obsessions, last 90 days). |
| `queue_order` | `"random"`, `"most_played"`, `"least_played"`, `"newest"` | `"random"` | Orders multi-track Singles queues (`random` shuffle, `most_played` first, `least_played` first, or `newest` first by recent play/release). |
| `decades` *(or `decade`)* | `[1970, 1980]`, `["90s"]`, `[2000]`, `"2000s"` | All decades | Optional release-decade filter for `"1001"`, `"library"`, `"rough_trade"`, `"song"`, `"history"`, `"on_this_day"`, `"gig_prep"`, `"bbc_6music"`, `"friends_recs"`, and `"forgotten"`. Omit it to spin from any era. |
| `genres` *(or `genre`)* | `["Pop"]`, `["Rock", "Electronic"]` | All genres | Optional genre filter (`Rock`, `Pop`, `Electronic`, `Soul`, `Jazz`, `Punk`, `Hip Hop`, `Folk`, `Metal`, `Funk`) for albums and singles. |

Example — pick an unplayed album from **1001 Albums**:

```json
{"source": "1001", "mode": "unplayed"}
```

Example — create decade and genre voice shortcuts (e.g. *"Spin 80s & 90s Pop"* or *"Spin 2000s 1001"*):

```json
{"source": "library", "decades": ["80s", "90s"], "genres": ["Pop"]}
```

```json
{"source": "1001", "mode": "unplayed", "decades": [2000]}
```

```json
{"source": "song", "decades": [1990], "genres": ["Rock"]}
```

---

## Troubleshooting

- **Cloudflare Access login screen appears:** External shortcut apps do not share your browser's Cloudflare session cookie. Add `CF-Access-Client-Id` and `CF-Access-Client-Secret` headers from a Cloudflare Access Service Token, and verify your Cloudflare Access policy permits Service Auth.
- **`405 Not Allowed` or HTML app page returned:** Check the URL ends in `/jukebox/roll-and-play` (without `/api`) and the Method is set to `POST`.
- **"No active Spotify device" / nothing plays:** Open Spotify on your phone or in Android Auto/CarPlay and play/pause a track briefly so Spotify Connect registers your phone, then run the shortcut again.
- **`403` / playback permissions error:** Go to **Settings → Scrobble** and tap **Reconnect Spotify** so your account has the playback control scopes.
- **`401 Unauthorized`:** Check that your `X-Jukebox-Token` header matches the full token (starting with `jbx_`) and hasn't been rotated or revoked in Settings.
- **"No albums found for the selected decade(s)":** Your selected source has no albums with release years in that decade (for `"library"`, check that your Jukebox uses synced Spotify saved albums rather than Library Archive).
- **Car voice assistant doesn't recognise the shortcut:** Keep the shortcut name short and easy to pronounce (for example, `Spin Jukebox`, `Spin 90s 1001`, or `Spin 2000s 1001`).
