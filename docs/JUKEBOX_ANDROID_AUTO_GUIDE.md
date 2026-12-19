# Album Jukebox: Android Auto Guide

Spin the Album Jukebox from your phone or car using the **Scrobbler Jukebox** Android Auto app, and start playback straight away on **Spotify Connect**.

> **Before you start:**
> 1. You need an active **Spotify Premium** account connected to the app.
> 2. Open **Settings → Scrobble** and tap **Reconnect Spotify** once so Spotify grants playback control permissions.
> 3. Keep Spotify installed and signed in on your phone (if Spotify was force-closed, opening it once lets Spotify Connect find your phone).

---

## Step 1: Generate your personal token

1. Open the app and go to **Settings → General → Album Jukebox**.
2. Under **Android Auto & Driving (Scrobbler Jukebox)**, tap **Generate shortcut token**.
3. Copy the token right away—it is only shown once.
4. Tap **Copy Server URL** underneath so you do not have to type it on your phone.

> **Keep your token private:** Anyone with your token can roll your Jukebox and start playback on your Spotify account. If you ever lose a phone or want to reset access, tap **Rotate shortcut token** or **Revoke token** in the same Settings section.

---

## Step 2: Set up Scrobbler Jukebox on Android Auto

Install the **Scrobbler Jukebox** companion APK (built from `android/` in this repository) for dedicated car-screen menus in Android Auto (**My Jukeboxes**, **Spin**, **Decades**, and **Forgotten**) plus a tap-to-build **Jukebox Customiser** on your phone:

1. Download **ScrobblerJukebox.apk** directly from this repository's **Releases** page (`android-latest`) on GitHub, or build it yourself (`cd android && ANDROID_HOME=/opt/android-sdk gradle assembleDebug`) and install it on your phone.
2. Enable Android Auto's **Unknown sources** setting on your phone (required for **Scrobbler Jukebox** to appear in Android Auto's **Customise launcher**):
   - Open phone **Settings → Android Auto** → scroll to the bottom and tap **Version** 10 times to unlock Developer settings.
   - Tap **⋮** (top-right) → **Developer settings** → tick **Unknown sources**.
   - Force-stop **Android Auto** in your phone's app settings (or restart your phone) if **Scrobbler Jukebox** does not show in **Customise launcher** straight away.
3. Open **Scrobbler Jukebox** on your phone (if you already saved settings previously, tap **Setup** in the top-right to open them) and enter:
   - **Server URL:** your root site address only, e.g. `https://<your-app-url>` *(from v0.65.1 onwards the app strips any extra path automatically if pasted)*
   - **Jukebox Shortcut Token:** your `jbx_…` token from Step 1
   - **Cloudflare Access (optional):** `CF-Access-Client-Id` and `CF-Access-Client-Secret` if your site sits behind Cloudflare Access
4. Tap **Save Settings** (which tucks the Setup panel back away) and **Test Connection** (confirms Today's Daily Pick and your Forgotten Favourites list load).
5. Tap **+ New** under **My Custom Jukeboxes** to build custom one-tap presets without typing JSON—pick an optional title, **Albums** or **Singles**, a collection or smart source (`Listening History`, `Time Capsule`, `Gig Prep All`, `Gig Prep Next`, `BBC 6 Music Finds`, `Friends' Recommendations`), optional **Play Count Mode** (`Heavy Rotation`, `Hidden Gems`, `Recent Obsessions`, `Unplayed`, etc.), **Queue Order** (`Random`, `Most Played First`, `Least Played First`, `Newest First`), optional **Decades** (e.g. `80s` + `90s`), and optional **Genres** (e.g. `Pop`).
6. Use **Hide** / **Unhide** on any custom or standard profile (all clearly labelled `- (Album)` or `- (Singles)`) to keep your main list and Android Auto tabs tidy, or tap **Help** in the top bar for a full setup and profile guide.
7. In your car, open **Scrobbler Jukebox** in Android Auto to browse **Jukeboxes**, **Spin**, **Decades** (displayed as multi-column grid tiles to reduce scrolling), and **Forgotten** (displayed as a list of tracks; hidden profiles are omitted automatically). **Gig Prep Next** shows your next upcoming Going headliner gig artist & date and queues songs solely from that artist, while **Gig Prep All** covers all upcoming Going gigs.
8. **Updates without losing settings:** When a new APK build is published to `android-latest`, the phone app shows an **Update available** banner with **Install Update** (downloads the APK inside the app with live progress and opens Android's installer directly) and **GitHub Release** buttons (or tap **Check for updates** in the version footer). As long as CI signs releases with your persistent keystore (`ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, and `ANDROID_KEY_PASSWORD` in GitHub Repository Secrets), installing the new APK overwrites the existing app in place and preserves your Server URL, `jbx_` token, Cloudflare Access credentials, and custom presets. *(If your phone currently has an earlier debug-signed build installed, uninstall it once before installing the first release-signed APK.)*

---

## Troubleshooting

- **Cloudflare Access login screen / connection error:** External apps do not share your browser's Cloudflare session cookie. Enter `CF-Access-Client-Id` and `CF-Access-Client-Secret` from a Cloudflare Access Service Token in **Setup**, and verify your Cloudflare Access policy permits Service Auth.
- **Scrobbler Jukebox does not appear in Android Auto:** Make sure **Unknown sources** is ticked in Android Auto **Developer settings**, then force-stop Android Auto (or restart your phone) and check **Customise launcher**.
- **"No active Spotify device" / nothing plays:** Open Spotify on your phone or in Android Auto and play/pause a track briefly so Spotify Connect registers your phone, then spin again.
- **`403` / playback permissions error:** Go to **Settings → Scrobble** and tap **Reconnect Spotify** so your account has the playback control scopes.
- **`401 Unauthorized`:** Check that your `jbx_` token in **Setup** matches the full token (starting with `jbx_`) and hasn't been rotated or revoked in Settings.
- **"No albums found for the selected decade(s)":** Your selected source has no albums with release years in that decade (for Library, check that your Jukebox uses synced Spotify saved albums rather than Library Archive).
