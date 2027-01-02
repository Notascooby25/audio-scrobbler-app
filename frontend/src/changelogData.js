export const CHANGELOG = [
  {
    version: "0.70.1",
    date: "2027-01-02",
    changes: [
      "Security Audit & Build Tooling: completed a full-system security audit across backend, worker, proxy, and frontend (no production vulnerabilities found) and upgraded frontend build and test tooling (Vite, Vitest, and jsdom) to clear all npm audit advisories.",
    ],
  },
  {
    version: "0.70.0",
    date: "2027-01-01",
    changes: [
      "Shareable Year Wrapped Links: added Share link and Stop sharing controls on Wrapped cards and inside the story so you can share a private link to your full interactive Wrapped (with your display name) that anyone can tap through without signing in, and revoke it anytime.",
    ],
  },
  {
    version: "0.69.9",
    date: "2026-12-30",
    changes: [
      "Live Radio & BBC Sounds: added a fallback to BBC programme version tracklists when a show is still live on air or its catch-up player page returns 404, and stopped caching in-progress live windows or partial episode errors.",
    ],
  },
  {
    version: "0.69.8",
    date: "2026-12-30",
    changes: [
      "Live Radio: added BBC Radio 6 Music Indie Forever (home of Indie Cloudbusters) to the Live Radio station list.",
    ],
  },
  {
    version: "0.69.7",
    date: "2026-12-30",
    changes: [
      "Wrapped Artwork & Section Cards: filled missing song, album, and artist artwork from later plays, ArtworkCache, and matching scrobbles (automatically refreshing existing 2026 preview snapshots), reset image error state when covers change, and removed the large section numbers from the Your music and Your gigs title cards.",
    ],
  },
  {
    version: "0.69.6",
    date: "2026-12-26",
    changes: [
      "Security & Privacy Hardening: locked down live Now Playing to followers only, required mutual following before sharing scrobbles into a friend's history, added server-side sign-out token revocation and OAuth state cookie binding, blocked SSRF and oversized reads in artwork colour extraction, tightened proxy upload limits and internal health endpoints, and upgraded core web dependencies.",
    ],
  },
  {
    version: "0.69.5",
    date: "2026-12-26",
    changes: [
      "Spotify Rate-Limit Protection: coordinated outbound Spotify calls across both the app and background worker behind a shared Postgres pacing gate and cooldown, added request/retry/429 metrics and Prometheus alerts, and bounded Followed Artists sync to 2 resumable pages per run so refreshes cannot burst through dozens of requests at once.",
    ],
  },
  {
    version: "0.69.4",
    date: "2026-12-25",
    changes: [
      "Spotify Quota Protection: switched background artist genre resolution to MusicBrainz only so genre backfill never uses Spotify quota, saved genuine empty genre results so unknown artists no longer jam the backfill queue, and enforced safe minimum worker polling floors.",
      "Background Sync Efficiency & Replays: stopped walking already-synced Saved Albums pages on daily checks, removed deprecated batch artist lookups, shared cached Spotify access tokens across all sync jobs, wired Followed Artists sync into the app-wide rate-limit guard, fixed Real-time Scrobbling when replaying the same song, and updated Settings copy to reflect the 5-minute check interval.",
    ],
  },
  {
    version: "0.69.3",
    date: "2026-12-22",
    changes: [
      "Spotify Reliability: cut background Spotify API traffic by polling currently-playing every 30 seconds instead of every 10 seconds, slowing genre cache backfill (5 artists every 30 minutes), reusing cached access tokens, and failing fast on long Spotify rate-limit windows so scrobbling stays protected.",
    ],
  },
  {
    version: "0.69.2",
    date: "2026-12-22",
    changes: [
      "Wrapped Preview: everyone now gets a notification and can open a preview of their Year Wrapped on 30 December. It is marked as a preview, and the final version with accurate data for the whole year arrives on 1 January.",
    ],
  },
  {
    version: "0.69.1",
    date: "2026-12-19",
    changes: [
      "Recommendations Links: added a permanent compact Recommendations strip on Play (even when you have 0 new picks) and a Recommendations link on the Friends page, plus a Back to Play header link in Sleeve and Timeline skins.",
    ],
  },
  {
    version: "0.69.0",
    date: "2026-12-19",
    changes: [
      "Friend Recommendations: receivers can now rate recommendations with Thumbs up or Thumbs down and leave a reply note (from the Recommendations card on Play or anytime later), sending an alert back to the friend who shared it.",
      "Recommendations History (/friend-recommendations): added a dedicated Received & Sent history page (via View all on the Recommendations card or Account menu → Recommendations) with summary counts for total picks, thumbs up, thumbs down, and hit rate.",
    ],
  },
  {
    version: "0.68.7",
    date: "2026-12-19",
    changes: [
      "Album Jukebox API & Android Auto: renamed Gig Prep to Gig Prep All and added Gig Prep Next to show your next upcoming Going headliner gig and queue songs solely from that artist; switched Android Auto browse tabs (Jukeboxes, Spin, Decades) to grid tiles with concise titles and a distinct Gig Prep Next badge icon while keeping Forgotten as a list.",
      "Scrobbler Jukebox Android app: polished accessibility and layout (48dp touch targets, WCAG AA danger text contrast, wrapping card action buttons, virtualised RecyclerView preset lists, and wide-screen padding).",
    ],
  },
  {
    version: "0.68.6",
    date: "2026-12-18",
    changes: [
      "Album Jukebox API: fixed Time Capsule (and Forgotten Favourites) Singles queueing only one track when older scrobbles came from file imports or unlinked tracks—now resolves Spotify URIs from imported metadata, local library/history matches, and capped Spotify track search while rejecting unplayable local-only placeholders, and widens sparse weeks (±7 days) with nearby month-in-history tracks (±30 days) while keeping exact-week tracks first.",
    ],
  },
  {
    version: "0.68.5",
    date: "2026-12-18",
    changes: [
      "Scrobbler Jukebox Android app: stopped app updates from re-adding older or previously deleted standard profiles into Standard Jukeboxes alongside matching custom mixes, and deduplicated stored profile IDs.",
    ],
  },
  {
    version: "0.68.4",
    date: "2026-12-18",
    changes: [
      "Album Jukebox API: wired real scrobble play counts into 1001 Albums and Rough Trade rankings, added Rough Trade release-year filtering and a dry-run match preview endpoint, enforced blocked-item exclusions across Library and Daily Picks, raised History/Time Capsule scan caps so deep-cut gems are included, added spin cooldowns with weighted variety, interleaved single queues by artist while deduplicating remasters, and expanded Gig Prep artist rotation plus Friends' Recs queue generation.",
      "Scrobbler Jukebox Android app & Auto: added Rough Trade by Year, History Singles by Decade, and Liked Songs by Decade browse folders, added Check matches previewing, source-aware mode filtering, Rough Trade year chips, and preset reorder/duplicate buttons in the Customiser, preserved custom edits when new standard presets arrive, and improved Android Auto voice query matching.",
    ],
  },
  {
    version: "0.68.3",
    date: "2026-12-18",
    changes: [
      "Album Jukebox API & Android Help: increased single-track Jukebox playback queues from 75 to up to 125 tracks across standard and custom profiles, and widened Gig Prep Spotify searches to pull tracks for more upcoming Going gig artists.",
    ],
  },
  {
    version: "0.68.2",
    date: "2026-12-18",
    changes: [
      "1001 Albums & Decade Ordering: removed empty 2010s and 2020s options from 1001 Albums decade selections and sorted all decade lists from latest to oldest across the web app, API, and Android app.",
      "Scrobbler Jukebox Android Auto: shortened the Jukeboxes tab label so it no longer truncates, replaced plain white list icons with distinct colour-coded badge icons per source, and added an Open Spotify button to the Now Playing screen.",
    ],
  },
  {
    version: "0.68.1",
    date: "2026-12-18",
    changes: [
      "Album Jukebox API & Android Help: updated Gig Prep to play exclusively from your upcoming Going gigs (excluding Interested and past gigs).",
    ],
  },
  {
    version: "0.68.0",
    date: "2026-12-18",
    changes: [
      "Album Jukebox API: added five new single sources (Listening History, Time Capsule, Gig Prep, BBC 6 Music Finds, and Friends' Recommendations with artist/genre library and Spotify Track Search padding), single count modes (Heavy Rotation, Hidden Gems, Recent Obsessions, Unplayed, Least Played, Most Played), and selectable queue ordering (Random, Most Played First, Least Played First, Newest First).",
      "Scrobbler Jukebox Android app: renamed all standard presets with clear - (Album) and - (Singles) labels and added seven new standard profiles, brought single count modes and queue order into the Customiser, added Hide/Unhide controls with a collapsible Hidden Profiles section (also excluding hidden profiles from Android Auto), and added an in-app Help & Guide dialog.",
      "Android visual & accessibility polish: added full dark mode support, a pinned header bar that prevents scrolled cards overlapping the status bar, 48dp touch targets with TalkBack labels, in-flight progress feedback, inline validation errors, tablet horizontal spacing, and Android Auto album-art metadata plus release R8 shrinking.",
    ],
  },
  {
    version: "0.67.0",
    date: "2026-12-18",
    changes: [
      "Album Jukebox API: when spinning Singles (custom jukebox mixes or standard single-track spins), Spotify playback now queues up to 75 shuffled songs matching your selected source, decades, and genres instead of stopping after a single track.",
      'Scrobbler Jukebox Android app: updated "Spin Library (Any)" to play a shuffled list of random songs from your library instead of one album, made Standard Jukeboxes editable and deletable (with a Reset defaults option) on both your phone and Android Auto, and added JSON profile Export & Import (Merge or Replace) so you can back up and restore all custom and standard profiles.',
    ],
  },
  {
    version: "0.66.3",
    date: "2026-12-17",
    changes: [
      "Scrobbler Jukebox Android app: replaced the browser APK link with an in-app OTA downloader and installer (`Install Update`), showing download progress and opening Android's package installer directly via `FileProvider` so updates do not stall in browser download sheets.",
    ],
  },
  {
    version: "0.66.2",
    date: "2026-12-17",
    changes: [
      "Scrobbler Jukebox Android app: added edge-to-edge system bar, display cutout, and keyboard inset padding so the Setup button at the top and version footer at the bottom stay clear of the phone's status and navigation bars on Android 15+.",
    ],
  },
  {
    version: "0.66.1",
    date: "2026-12-17",
    changes: [
      "Scrobbler Jukebox Android app: added an in-app Update available banner on your phone when a newer APK is published to the `android-latest` GitHub Release (with direct Download APK, GitHub Release, and Later buttons, plus a Check for updates footer), and published `version.json` release metadata alongside the APK so release-signed builds update in place while keeping your saved URL, token, Cloudflare credentials, and presets.",
    ],
  },
  {
    version: "0.66.0",
    date: "2026-12-17",
    changes: [
      "Scrobbler Jukebox Android app: tucked the Server URL, shortcut token, Cloudflare Access fields, and checklist behind a Setup button once connected, and added a tap-to-build Jukebox Customiser (pick a title, Singles or Albums, collection, decades, and genres) with one-tap preset buttons on your phone and a My Jukeboxes tab in Android Auto.",
      "Album Jukebox API: added genre filtering (`genres` / `genre`) and extended decade + genre filtering to Singles (`song` and `forgotten`) on `POST /jukebox/roll-and-play`.",
    ],
  },
  {
    version: "0.65.1",
    date: "2026-12-17",
    changes: [
      "Android Auto Jukebox APK: automatically strips `/jukebox/...` or web page paths if pasted into Server URL, adds clearer 404 guidance, and notes that Android Auto's Unknown sources developer toggle is required for Customise launcher.",
      "Settings → Album Jukebox: added a one-tap Copy Server URL button alongside Copy URL so the Android Auto APK root address and the HTTP Shortcuts POST URL are clearly separated.",
    ],
  },
  {
    version: "0.65.0",
    date: "2026-12-17",
    changes: [
      "Android Auto Jukebox APK: added a companion Android app (`android/`) with native Android Auto menus for Spin (Library, 1001 Albums, Rough Trade, Random Song, Forgotten Favourite, and Today's Daily Pick), Decades, and your Forgotten Favourites tracks, plus optional Cloudflare Access header support and automatic GitHub Releases APK builds.",
      "Album Jukebox API: added `daily` and `forgotten` sources to `POST /jukebox/roll-and-play` and a `GET /jukebox/car-menu` endpoint authenticated via your `jbx_` shortcut token.",
    ],
  },
  {
    version: "0.64.2",
    date: "2026-12-17",
    changes: [
      'Album Jukebox shortcuts: added optional decade filtering (`decades` or `decade`, supporting formats like `1990`, `"90s"`, `2000`, or `"2000s"`) to `POST /jukebox/roll-and-play` for 1001 Albums, Library saved albums, and Rough Trade, so you can build era-specific voice shortcuts while keeping unfiltered spins working as before.',
    ],
  },
  {
    version: "0.64.1",
    date: "2026-12-16",
    changes: [
      "Album Jukebox & Spotify Connect: added automatic fallback to available Spotify devices (preferring your phone) when no active device is registered, and recorded pending-play confirmations for 1001 Albums and Rough Trade spins.",
      "Settings → Album Jukebox: added one-tap Copy URL and Copy JSON buttons alongside the shortcut token, plus clearer Android HTTP Shortcuts and Cloudflare Access Service Token guidance.",
    ],
  },
  {
    version: "0.64.0",
    date: "2026-12-16",
    changes: [
      "Play → Album Jukebox: added a Play on Spotify button (via Spotify Connect) to start playing your rolled album directly on your active Spotify device.",
      "Settings → Album Jukebox: added a Voice & Phone Shortcut token generator so you can trigger hands-free Jukebox spins (My Library, 1001 Albums, Rough Trade, or a random song) from Android HTTP Shortcuts or Google Assistant while driving.",
    ],
  },
  {
    version: "0.63.0",
    date: "2026-12-12",
    changes: [
      "Following → Taste Match: added a compatibility % badge on each followed friend's card, with a breakdown modal showing shared top artists and artists to try next.",
      "Settings → Notifications: added an opt-in Weekly friend activity digest toggle.",
      "PWA Offline Queue: added an offline scrobble queue indicator in the offline banner.",
      "Reports → Gigs: made venues in Venue Stomping Grounds clickable to view the gigs you attended there in the selected period.",
      "Gigs & Reports: added an optional Ticket price (£) field when editing gigs, plus a new Gig costs card showing total spend, average per priced gig, cost per song heard, and most expensive gig.",
    ],
  },
  {
    version: "0.62.1",
    date: "2026-12-12",
    changes: [
      "Theming consistency: moved remaining hard-coded colours in Scope Creep tools, Settings, Source badges, the UK gig map, and Blocked items onto shared theme tokens so they follow your accent colour and dark mode.",
      "Touch responsiveness: added touch-action handling on the calendar picker, date range popover, and UK gig map to remove double-tap zoom delays on mobile.",
      "Accessibility guard: added an automated test ensuring every modal dialog uses the shared accessible ModalDialog component.",
    ],
  },
  {
    version: "0.62.0",
    date: "2026-12-10",
    changes: [
      "Gigs → Discover: reworked the filter bar with a compact Filters popover (with an active count badge) featuring a Venue scale switch (All / Major / Grassroots), New this week only, Shortlist only, and Within music toggles.",
      "Tribute acts, covers bands, open mic and jam nights, and classical concerts are now hidden by default to keep your gig list focused on original live music — flip any switch on in Filters whenever you want to include them.",
      "National mode's UK city checkboxes now fold neatly inside a collapsible UK cities picker, and out-of-centre arenas such as NEC Birmingham now group cleanly under Birmingham.",
    ],
  },
  {
    version: "0.61.0",
    date: "2026-12-10",
    changes: [
      "Accessibility & contrast: tuned all 8 accent colour presets (including Green Eyes, Orange Crush, Pretty in Pink, and Fool's Gold), Spotify action buttons, and Timeline's Now Playing badge to pass WCAG AA (≥ 4.5:1) contrast in light and dark modes.",
      "Keyboard & screen-reader polish: added a Skip to main content link, unified focus trapping and Escape dismissal across all dialogs, restored a visible focus ring on the FAQ search box, and fixed skipped heading levels across pages.",
      "Faster page loads & mobile ergonomics: split heavy pages and the UK gig map into on-demand bundles, loaded only the active skin's stylesheet and fonts at startup, expanded mobile touch targets to 44px minimum on row actions and tabs, and moved skin overrides onto CSS cascade layers.",
    ],
  },
  {
    version: "0.60.0",
    date: "2026-12-10",
    changes: [
      "Gigs → Discover: added a National view alongside My Artists and Local Radar so you can browse upcoming UK gigs across major cities and tick any combination of cities (such as Birmingham and Oxford) with checkboxes.",
      "Combine your chosen UK cities with Only gigs by my artists, When (This weekend / Next 7 days / Next 30 days), and Newly announced, and save your chosen cities as your default.",
    ],
  },
  {
    version: "0.59.0",
    date: "2026-12-10",
    changes: [
      "Gigs → Discover: added Gigstamp as a live source for mainstream UK touring rooms (arenas, academies and big theatres across 26 UK cities) alongside Skiddle, matching both headliners and support acts against your favourite artists.",
      "Duplicate listings shared between Gigstamp and Skiddle are merged automatically into one card while preserving gigs you have already marked Interested or Going, with direct ticket links and Gigstamp attribution on each listing.",
    ],
  },
  {
    version: "0.58.0",
    date: "2026-12-03",
    changes: [
      "Live Radio Scrobbler: added a new Live Radio tab under Settings → Scrobble so you can fetch and scrobble what played on BBC Radio 6 Music, BBC Radio 1 Anthems, and Absolute Radio (defaulting to Absolute Radio 90s, plus Absolute Radio, 80s, 00s, 10s, 20s, Classic Rock, Indie Disco, and Haven't Heard It for Ages) for any UK date and time window.",
      "Review the tracklist before scrobbling with select/deselect controls, automatic duplicate protection, estimated-time badges where BBC programme tracklists lack per-song offsets, and optional Spotify playlist export for matched BBC tracks.",
    ],
  },
  {
    version: "0.57.2",
    date: "2026-12-02",
    changes: [
      "Recommendations: you now have to pick a friend before sending a recommendation, with a clear prompt and keyboard-accessible friend buttons, plus cleaner artist metadata and validation.",
      "Push notifications: added safe delivery-count logging in the backend so phone push sends can be verified in server logs.",
    ],
  },
  {
    version: "0.57.1",
    date: "2026-11-27",
    changes: [
      'Gigs, Library & Wrapped: songs played at gigs now match to their real album from your listening history (or look it up in the background) instead of creating fake "Live at <Venue>" albums, and existing Wrapped stories are refreshed automatically to clear them.',
    ],
  },
  {
    version: "0.57.0",
    date: "2026-11-28",
    changes: [
      "Timeline is now the default look for new accounts. Anyone who signs up from now on starts in the calm, data-first Timeline theme. Classic and Sleeve are still there: switch any time in Settings → General.",
      "Nothing changes for existing accounts. Everyone who already has an account keeps the skin they have, including Classic.",
      "One small catch: if you use Classic and sign in on a new device or after clearing your browser data, you may see Timeline for a moment before your saved Classic look loads.",
      "The FAQ and User Guide now say Timeline is the default.",
    ],
  },
  {
    version: "0.56.2",
    date: "2026-11-28",
    changes: [
      "Timeline theme: the FAQ is easier to read and tap. Links are now readable in dark mode, long web addresses and file names wrap instead of being cut off on a phone, and bullet lists are the same size as the text around them.",
      "Questions are lighter and shorter, so the whole row is the tap target, the page is about 40% shorter, and answer lines stop at a comfortable width on a computer. The search box and Clear button are 44px tall, and the search text is 16px on a phone so iPhones no longer zoom in.",
      "The User Guide gets the same link, code and list fixes. Classic and Sleeve are unchanged.",
    ],
  },
  {
    version: "0.56.1",
    date: "2026-11-28",
    changes: [
      "Help catch-up: the FAQ has new answers on the Discover tab filters, the Cover band / Tribute act tick box, Lucky Dip and the Flat and Arcade jukebox views, the Gigs report widgets, finding your past Wrapped years and sharing a slide, the Today page markers and quiet gaps, and the fact that Share Scrobbles can't be undone.",
      "The page map in the FAQ now lists the Today page, the Discover tab and the Wrapped tab. The User Guide covers the same new ground.",
      "Fixed help text that sent you to the wrong place: Reconnect Spotify is in Settings → Scrobble, and blocked items are unblocked in Settings → Data.",
    ],
  },
  {
    version: "0.56.0",
    date: "2026-11-28",
    changes: [
      "Your past years in review: Wrapped now also builds one for each earlier year back to 2020 (for any year where you listened to at least 30 plays or went to a gig). They appear in the Wrapped tab on Reports, newest first, and open the same story as this year's. There is no banner or notification for them, and each is frozen once made.",
      "A year where your records start part way through says so (for example, From 14 March), and minutes are still estimated from track length.",
    ],
  },
  {
    version: "0.55.0",
    date: "2026-11-27",
    changes: [
      "New: your year in review. On the evening of 31 December a banner, a notification and a phone alert tell you your Wrapped is ready. Tap through slides for your minutes listened, top artists, songs, albums and genres, your busiest month, your listening clock, your biggest day and the artists new to you this year.",
      "Gigs get their own slides: gigs and festival nights, miles travelled there and back as the crow flies, which months you went to a gig in, and highlights like the artist you saw most. Every slide has a Share button that makes a picture for your phone's share menu.",
      "Your numbers are saved when they're made, so they won't change under you. On 1 January the full-year version quietly replaces the 31 December one, with an Updated tag on any slide that changed. Past years stay in the new Wrapped tab on Reports, after Gigs. Minutes are estimated from track length.",
    ],
  },
  {
    version: "0.54.2",
    date: "2026-11-27",
    changes: [
      "Gigs: same-date gigs in My Gigs now always put the headliner above support acts, no matter which order you logged them.",
      "Gigs: upcoming or manual gigs with a Setlist.fm link now pull the other acts on the night into On the bill so you can pick who you saw.",
    ],
  },
  {
    version: "0.54.1",
    date: "2026-11-27",
    changes: [
      "Gigs: a new Support act tick box when you edit or log a gig. Tick it on the act that played first and it gets the Support act label, links to the other gig you logged at the same venue that night, and moves just before the headliner on your timeline. Untick it to undo.",
    ],
  },
  {
    version: "0.54.0",
    date: "2026-11-27",
    changes: [
      "New Share Scrobbles button on the profile of anyone you follow, next to Copy Scrobbles. Pick the start and end time of a journey or hangout and your scrobbles from that period are added to their history. It is Copy Scrobbles the other way round, for when your music was playing and your friend will forget to add it.",
      "They get a notification saying who added how many scrobbles. Songs they already have are skipped, so sharing the same period twice does nothing, and your own history is not changed.",
    ],
  },
  {
    version: "0.53.7",
    date: "2026-11-20",
    changes: [
      "The Arcade view's record rack now shows the real album artwork instead of coloured squares. Albums with no artwork, or whose image will not load, keep a coloured square.",
      "The little label on the turntable's record shows the album artwork for your current pick too.",
    ],
  },
  {
    version: "0.53.6",
    date: "2026-11-20",
    changes: [
      "The Arcade view of the Jukebox now looks much more like the original design: bulbs around the arch, a rack of little album covers that fills as your filters change, a turntable with a tone arm, lamps that light up for the filters you are using, a boxed record counter, a Pick from panel, and a speaker grille at the foot.",
      "The result card shows the album cover (or a coloured stand-in when there is none) with a tag and the album's details, and a No records match box with a Clear filters button appears when your filters leave nothing to pick.",
      "Nothing changes in how picks work, and the Flat view is untouched.",
    ],
  },
  {
    version: "0.53.5",
    date: "2026-11-20",
    changes: [
      "New Rough Trade Top 100 card on Reports: it shows how many of the 700 albums you have completed and which ones you finished in the date range you picked. It sits beside the 1001 Albums and Live Artist cards, three across on a computer, stacking on a phone.",
      "New View all buttons: the 1001 Albums, Rough Trade and Live Artist cards each showed only five items. When there are more, a View all button opens a scrollable list of everything from that period.",
      "The Rough Trade card can be switched off under Customise Widgets, and the 1001 Albums chips now list your most recently completed albums first.",
    ],
  },
  {
    version: "0.53.4",
    date: "2026-11-20",
    changes: [
      'Fixed the 1001 Albums Challenge card on the Reports page: it listed the albums you completed as "Album #581" and so on instead of their names. It now shows the artist and title, such as The Smiths – The Queen is Dead.',
    ],
  },
  {
    version: "0.53.3",
    date: "2026-11-20",
    changes: [
      "Fixed the Delete by Import Batch list in Settings: when a Spotify batch and a YouTube batch were created in the same hour, picking the YouTube one showed the Spotify one instead, so it could not be selected.",
      "Safer batch deletes: deleting an import batch now removes only the source you picked. Before, it would also have removed any other source imported in the same hour. The confirmation message now names the source.",
    ],
  },
  {
    version: "0.53.2",
    date: "2026-11-20",
    changes: [
      "Fixed the squashed Play buttons on a phone in the Sleeve theme: Lucky Dip, Re-roll and Open in Spotify were crammed into one row so their labels broke over several lines. Lucky Dip now has its own full-width row, and Re-roll and Open in Spotify sit side by side beneath it.",
      "Tidier source tabs on a phone in Sleeve: My Library and 1001 Albums share the first row with Rough Trade across the second, so no tab label breaks over two lines.",
      "Nothing changes on a computer, in the other themes, or in the arcade jukebox.",
    ],
  },
  {
    version: "0.53.1",
    date: "2026-11-20",
    changes: [
      "Typos fixed in the 1001 Albums and Rough Trade lists: About 45 misspelt or muddled artists and titles are corrected, such as Bryter Layter, Grievous Angel, Cyndi Lauper, Pet Shop Boys and A$AP Rocky. Four albums that had their artist and title the wrong way round (Aimee Mann, Astor Piazzolla, Stephen Stills and Suba) now read correctly.",
      "Better matching of your listening: with the right spellings, albums you have already played should now be recognised, so a few may tick themselves off as completed.",
      "A few more album covers: seven albums that had no cover now show one. Your progress is unchanged.",
    ],
  },
  {
    version: "0.53.0",
    date: "2026-11-20",
    changes: [
      "Album covers in your progress lists: Most albums in the 1001 Albums and Rough Trade lists now show their cover when you open Progress, and the Jukebox shows them too. About 1,580 of 1,700 albums have one, found on Deezer and Apple Music.",
      "Cleaner, more reliable covers: The older covers that were linked from other websites have been replaced, so they no longer disappear when those sites change.",
      "Albums that could not be matched with confidence still show their initials, as before.",
    ],
  },
  {
    version: "0.52.1",
    date: "2026-11-20",
    changes: [
      "Slimmer Play buttons: In the Timeline theme, the buttons on the Play page are now one consistent size, a slim 36px on a computer and a roomy 44px on a phone, with matching corners and sentence-case labels. Lucky Dip is no longer a giant blue bar.",
      "Fixed the phone jukebox buttons: Lucky Dip, Re-roll and Open in Spotify were squashed into one row so their labels broke over several lines. Lucky Dip now has its own row, and the source tabs no longer break their labels.",
      "Calmer Open in Spotify and Re-roll: Open in Spotify now follows your theme instead of a fixed green, and a greyed-out Re-roll is easier to read.",
      "The arcade jukebox looks exactly as it did.",
    ],
  },
  {
    version: "0.52.0",
    date: "2026-11-19",
    changes: [
      "More Top Genres: Genres still come from Spotify first, one artist at a time. Artists Spotify has no genres for are now looked up on MusicBrainz, a free community music database, so more of your listening shows up in Top genres. MusicBrainz is credited under the chart.",
      "No more Last.fm: The app no longer uses a Last.fm key for genres.",
      "Fairer genre checks: Artists with no genres anywhere are checked again about once a month, instead of being asked about every few minutes and holding up newer artists.",
    ],
  },
  {
    version: "0.51.0",
    date: "2026-11-18",
    changes: [
      "Gig Discovery & Local Radar: A new Discover tab under Gigs shows upcoming UK shows from Skiddle. See gigs for the artists you listen to or have seen live, or switch to Local Radar for everything on within your own mile radius of your saved home city.",
      "Possible Matches: When one of your artists is only named in an event title (not the line-up), the gig is marked Possible match so you can check it. Tribute nights are never matched.",
      "Tailored Filters, Criteria Cog & Shortlist: Filter by This Weekend, Next 7/30 Days, Newly Announced, or Interested; customise what counts as your artists (Top N or played at least X times in the last Y months); save your default filters; and toggle 'I'm interested' or '+ I'm going' in one click.",
    ],
  },
  {
    version: "0.50.7",
    date: "2026-11-18",
    changes: [
      "Tidier Colours: Report badges and User Guide callouts are now plain and follow your theme and accent colour, instead of using fixed coloured stripes and labels.",
    ],
  },
  {
    version: "0.50.6",
    date: "2026-11-18",
    changes: [
      "Follower Alerts and Remove Follower: You now get a notification when someone starts following you, and you can see your followers and remove any of them from the Friends page.",
    ],
  },
  {
    version: "0.50.5",
    date: "2026-11-18",
    changes: [
      "Clearer Reports: Tap the new ⓘ next to a chart or card title on Reports to see a short plain-English note on what it shows.",
      "More Help Answers: The FAQ now covers importing history, what the Reports numbers mean, recommending music to friends, Rough Trade, getting started, per-track options, the page map, sharing cards and installing the app. The privacy answer now correctly says anyone who follows you can see your listening.",
    ],
  },
  {
    version: "0.50.4",
    date: "2026-11-18",
    changes: [
      "Cleaner Report Milestones: The four milestone cards on Reports are now plain cards that follow your accent colour and theme, instead of using fixed coloured side stripes.",
    ],
  },
  {
    version: "0.50.3",
    date: "2026-11-16",
    changes: [
      "Phone Layout Fixes: The Gigs page no longer wobbles sideways on phones, and Settings dropdowns now fit inside their boxes on small screens.",
    ],
  },
  {
    version: "0.50.2",
    date: "2026-11-15",
    changes: [
      "Faster, Reliable Bulk History Imports: Fixed timeouts and server errors when uploading large or multi-year Spotify/YouTube history files by skipping slow live artwork lookups during upload, batching duplicate checks, and keeping SSE progress streams unbuffered.",
    ],
  },
  {
    version: "0.50.1",
    date: "2026-11-15",
    changes: [
      "Bulk History Upload: Select multiple Spotify, YouTube Music, or prep-script JSON files at once in Settings → Data to import them sequentially with combined totals.",
    ],
  },
  {
    version: "0.50.0",
    date: "2026-11-15",
    changes: [
      "Import Listening History in Settings → Data: Moved the file importer into Settings → Data so it is easy to find in every skin, with a shortcut link on the Connect page.",
      "Spotify & YouTube Import Support: Supports both raw Spotify Extended Streaming History / YouTube Music watch-history exports and prep-script *_processed.json files (fixing Spotify prep-script files being misread as YouTube).",
    ],
  },
  {
    version: "0.49.3",
    date: "2026-11-15",
    changes: [
      "Security Headers & Hardening: Added browser security headers (Content-Security-Policy, X-Frame-Options, X-Content-Type-Options, Referrer-Policy) and moved theme initialisation to an external script.",
      "Offline Notice & Update Polish: Added a clear banner when you're offline, fixed a missing push notification badge icon, and let app updates wait until you click Update now.",
    ],
  },
  {
    version: "0.49.2",
    date: "2026-11-15",
    changes: [
      "Direct Setlist.fm Show Links Fixed: Pasting a Setlist.fm /show/... link with ?setlist=... now loads the exact band's setlist from the ?setlist= parameter instead of picking up the show ID and matching an unrelated gig.",
    ],
  },
  {
    version: "0.49.1",
    date: "2026-11-14",
    changes: [
      "Clearer Spotify Status on Profile: Your own Profile page now shows a 'Connected to Spotify' badge when signed in instead of a 'Connect Spotify' button, and clearly shows 'Not connected' when signed out.",
      "Direct Spotify Links for Shared Songs: Recommending a song you have listened to on Spotify now links straight to the track in Spotify instead of opening a search.",
    ],
  },
  {
    version: "0.49.0",
    date: "2026-11-13",
    changes: [
      "Clearer Recommendations: Recommendations from friends now sit under a Recommendations heading, with 'Jenny recommends' beneath it. Every pick waiting for you is listed at once, each with Play and Not for me, so there are no arrows to find.",
      "Readable Recommendation Text: The recommendation heading and title were invisible in the light theme and are now readable, and the button text meets contrast on every accent colour.",
    ],
  },
  {
    version: "0.48.0",
    date: "2026-11-12",
    changes: [
      "New Version Banner: When a newer version of the app is live, a thin banner now appears at the top of the page with Update now and Later buttons. Update now clears the saved offline copy and reloads, so you really get the new version first time. It never reloads by itself.",
    ],
  },
  {
    version: "0.47.0",
    date: "2026-11-12",
    changes: [
      "Phone Alerts For Friends' Activity: Music recommendations, 'Were you at this gig?' requests, 'Gig added' replies and finished Setlist.fm imports now also send a notification to your phone, not just the bell.",
      "Notification Status In Settings: Settings now shows whether this device is enabled, not enabled or blocked, and has a Turn Off Device Notifications button.",
    ],
  },
  {
    version: "0.46.4",
    date: "2026-11-12",
    changes: [
      "Phone Notifications Fixed: The live server was never given the keys it needs to send push notifications, so no device could sign up. They are now passed through to the app and the background worker.",
      "Clearer Test Notification: The Send Test Notification button now shows the real reason when something is wrong, instead of 'sent to undefined devices'.",
      "Tidier Push Registrations: Devices that a push service reports as gone are removed automatically, and the contact address sent to Apple and Google is now configurable.",
    ],
  },
  {
    version: "0.46.3",
    date: "2026-11-12",
    changes: [
      "Recommendations Proxy Routing: Added /recommendations to Nginx and Vite reverse proxy configurations, resolving HTTP 405 errors when sharing recommendations in production.",
      "Strict Past-Only Filtering for Live Stats: Excluded upcoming and future concerts from 'Seen-Live Artists Played' on the Reports page, as well as the 'Artists Seen', 'Songs Heard', and 'Venues Visited' leaderboards on the Gigs page so scheduled shows are never counted as concerts already attended.",
    ],
  },
  {
    version: "0.46.2",
    date: "2026-11-12",
    changes: [
      "Recommend Modal Full-Screen Portal: Mounted the recommendation modal directly to document body via React portal, preventing dialog containment inside album cards and containers.",
      "Recommendation API Error Clarity: Standardized recommendation network error extraction to surface specific server response details.",
    ],
  },
  {
    version: "0.46.1",
    date: "2026-11-12",
    changes: [
      "Recommend Modal Contrast & Legibility: Fixed friend selector row contrast in light and dark modes, and surfaced clear backend error messages if a send fails.",
      "Album Grid Cover Share Button: Refined the grid overlay actions bar with dedicated pill container formatting so the share button and like heart sit side-by-side without squishing.",
      "Expanded Music Recommendations: Added share buttons across the Today page timeline rail, the chronological scrobble feed, and artist rankings (with instant Spotify search links).",
    ],
  },
  {
    version: "0.46.0",
    date: "2026-11-12",
    changes: [
      "Music Recommendations to Friends: Tap the new Share icon next to any heart on tracks or albums to recommend music to people you follow, complete with an optional personal note.",
      "Play Page Discovery Hero: Incoming recommendations now appear right at the top of the Play page across all skins with friend notes, artwork, and a direct 'Play on Spotify' button that marks the recommendation as listened.",
      "Notification Stream Decluttering: Clean up clogged notifications with a new 'Clear read notifications' button and individual delete actions, plus direct links to Play on recommendation alerts.",
    ],
  },
  {
    version: "0.45.2",
    date: "2026-11-11",
    changes: [
      "Jukebox Mark Played Button Fix: Fixed an issue where clicking the 'Mark Played' button on the current album pick in Flat Jukebox appeared unresponsive and failed to toggle the visual played status.",
    ],
  },
  {
    version: "0.45.1",
    date: "2026-11-11",
    changes: [
      "Rough Trade Genre & Year Filtering: Enriched all 700 Rough Trade Top 100 albums with parent genre classifications (Rock, Pop, Electronic, Hip Hop, Soul, Jazz, Folk, Funk, Metal, and Punk), allowing you to combine year and genre filters (e.g. 2024 Pop albums) for focused lucky dips.",
      "Empty Filter Pool Handling: When a selected year and genre combination has no matching releases, the Jukebox clearly indicates zero available records and gracefully disables rolling.",
    ],
  },
  {
    version: "0.45.0",
    date: "2026-11-11",
    changes: [
      "Rough Trade Top 100 Albums: Added a new third catalogue source to the Album Jukebox featuring all 700 canonical records across 7 annual editions (2020 to 2026) of Rough Trade Records' prestigious Albums of the Year.",
      "Year-by-Year Filtering & Discovery: Explore Rough Trade picks across the entire multi-year collection or focus down to individual years (2020 through 2026), complete with parent genre filters and lucky dip spins.",
      "Played Tracking & Checklist Modal: Track your Rough Trade listening progress with an interactive progress pill, an 'Exclude previously played albums' toggle, post-listen confirmation prompts when opening in Spotify, and a full-featured checklist modal with per-year tabs and search.",
      "Dual View Support: Fully integrated across both the clean modern Flat View and the retro skeuomorphic arcade cabinet.",
    ],
  },
  {
    version: "0.44.0",
    date: "2026-11-10",
    changes: [
      "Gig Reports Past Events Cutoff: Filtered all widgets and leaderboards across the Gigs tab in Reports (Live Artist Rankings, Gig Odyssey Map, Live Gap, Venue Stomping Grounds, Cadence Grid, and Badges) to strictly exclude upcoming/future events whose date has not yet passed.",
      "Same-Day Festival Deduplication: Fixed festival outing counts across Venue Stomping Grounds, Gigs by Period, and Gig Odyssey Map pins so that multiple acts logged on the same festival date count as 1 festival visit / gig rather than inflating per act.",
      "Cover Band & Tribute Act Tagging: Added a dedicated 'Cover band / Tribute act' toggle when manually logging or editing gigs, complete with a visual badge in the gig detail header and timeline.",
    ],
  },
  {
    version: "0.43.0",
    date: "2026-11-10",
    changes: [
      "Listening Streaks & Personal Milestones: Added active scrobble streaks (with a 1-day grace period), best streak in selected range, peak listening day, and your most played on-repeat track.",
      "Period Persona Archetypes: Earn fun listening persona badges for the period based on your habits (Night Owl, Weekend Warrior, Discovery Voyager, Catalogue Loyalist, and Deep Diver).",
      "1001 Albums Challenge Milestone: Integrated canonical 1001 albums completed in the selected time window, overall challenge progress (e.g. 72 / 1001), and clickable album chips linking straight to the Jukebox.",
      "Live Concert Cross-Over: Linked your attended concert history with current listening habits, highlighting scrobbles for bands you've experienced in concert.",
      "Discovery Velocity & Music Ratios: Added a first-time artist discovery percentage to track exploration velocity alongside Explorer vs Repeater and Singles vs Albums.",
      "Customisable Widgets Dashboard: Introduced an interactive 'Customise Widgets' modal allowing you to toggle any section on or off and switch Top Leaderboards between Top 5 and Top 10 items, persisted to your device.",
      "Timeline Skin Aesthetic: Polished reports dashboard cards, pill badges, and customiser styling under the deep slate Timeline Skin theme.",
    ],
  },
  {
    version: "0.42.0",
    date: "2026-11-10",
    changes: [
      "Instant Gig Reports Tab Switching: Split data loading into staged progressive queries and introduced in-session memory caching, allowing the Gigs tab in Reports to render core widgets, maps, and cadence immediately without blocking on heavier calculations.",
      "Optimised Post-Gig Surge & Bump Queries: Replaced sequential per-gig database queries in the backend with batched time-window queries, dramatically speeding up listening surge analysis.",
      "Festival Venue Filtering: Added a 'Festivals on/off' filter button to the Gig Odyssey Map to seamlessly toggle between festival grounds and traditional music venues, alongside an active UK regional zoom focus.",
    ],
  },
  {
    version: "0.41.0",
    date: "2026-11-10",
    changes: [
      "Venue Stomping Grounds Date Deduplication: Fixed venue visit counts so that visiting a venue once for a main act and multiple support acts (or a multi-act festival lineup) on the same date counts as 1 visit rather than inflating per act.",
      "Instant Gig Reports Loading: Optimised post-gig queries and eliminated full unindexed scrobble scans so the Gigs tab in Reports loads immediately.",
      "Live Artist Rankings: Added a live hall of fame ranking the artists you return to see the most often in concert, complete with show counts and relative volume indicators.",
      "Annual Gig Cadence Activity Grid: Added a seasonal live concert activity matrix mapping gig frequency by month and day across every year.",
      "Setlist Replay Tracker: Added a dedicated showcase of songs you've experienced performed live in concert across attended setlists.",
      "Flexible Widget Customizer: Added individual on/off toggles in the widget customiser for all new live showcases, remembering your preferred dashboard configuration.",
    ],
  },
  {
    version: "0.40.0",
    date: "2026-11-10",
    changes: [
      "Gig Intelligence Dashboard: Overhauled the Gigs tab in Reports with an interactive, multi-dimensional concert analytics suite featuring round-trip travel odometers, gig frequency, festival counters, and milestone badges.",
      "Gig Odyssey Interactive Map: Rendered an interactive SVG world and regional map of all logged concert venues with hover tooltips, venue visit counts, and geodesic round-trip arcs radiating from your home city.",
      "Live Milestones & Gamification Badges: Introduced milestone achievement badges (Solo Explorer, Road Warrior, Century Club, Live First, Mud Survivor, and active monthly gig streak trackers) with live progress tracking and unlock dates.",
      "Live-First Discoveries & Venue Royalty: Added a dedicated discovery showcase highlighting artists seen live in concert before ever recording a scrobble, plus a Venue Stomping Grounds leaderboard ranking your top musical homes by distinct acts and visits.",
      "Post-Gig Surge Leaderboard & Day-of-Week Rhythm: Added top post-gig listening surges tracking streaming spikes (+% listening volume) after concerts alongside a day-of-week concert cadence distribution chart.",
      "Modular Sub-Tabs & Customiser Drawer: Grouped reports into focused sub-tabs (All Intelligence, Travel & Map, Badges & Streaks, Discoveries & Bump) and added a toggleable widget customiser that saves your preferred report view locally.",
    ],
  },
  {
    version: "0.39.1",
    date: "2026-11-08",
    changes: [
      "Timeline Skin Tablet & iPad Layout Consistency: Standardized container and card widths across Timeline skin pages (Today, Play, Library, Profile, and Connect) to 1120px to match the Gigs page, eliminating narrow squished columns on tablets.",
      "Library Text Visibility on Tablet: Unlocked adequate room for scrobble rows alongside the year breakdown chart on iPad and ensured track title, artist, and album copy wrap gracefully without premature truncation.",
      "Protected Mobile & Theme Invariants: Preserved all existing mobile (<= 640px) styles and Retro Jukebox arcade cabinet styles completely untouched.",
    ],
  },
  {
    version: "0.39.0",
    date: "2026-11-08",
    changes: [
      "Share Card Grid Dimensions & 3×3 Default: Upgraded the Library Share dialog to open to a default 3×3 collage (9 items), with quick dimension buttons to select 2×2 (4 items), 2×3 (6 items - portrait), 3×2 (6 items - landscape), or 3×3 (9 items).",
      "Share Card Stats Infusions: Added toggleable checkboxes to stamp listening highlights directly onto the generated share image: total listening time with percentage comparisons (green ▲ or red ▼ vs. prior period), active data sources breakdown (omitting unused sources), and newly discovered artists, albums, or tracks.",
    ],
  },
  {
    version: "0.38.5",
    date: "2026-11-08",
    changes: [
      "Consistent Source Badges Across Themes: Updated source keys in Timeline and Sleeve themes to use official brand colours (Spotify green, Apple blue, BBC orange, YouTube red) and authentic mini source badges matching the Library page.",
      "Live Gig Concert Scrobbles Badge: Added a dedicated live gig source badge (purple with concert microphone icon) for scrobbles logged from Setlist.fm concert setlists.",
      "Geometric Fallback Marker: Added a geometric teal diamond fallback badge for scrobbles from any future or untyped data source, ensuring complete visual clarity.",
    ],
  },
  {
    version: "0.38.4",
    date: "2026-11-08",
    changes: [
      "Reports Ranked Categories Text Restoration: Restored artist, album, and track names in the most-played category grids on the Reports page under both Timeline and Sleeve themes. Resolved an issue where flex layout overrides collapsed the text block into zero width.",
    ],
  },
  {
    version: "0.38.3",
    date: "2026-11-08",
    changes: [
      "Compact Mobile Reports Toolbar in Timeline Theme: Redesigned the Reports page comparison action buttons under the Timeline skin on mobile viewports into compact, inline pill chips, eliminating vertical whitespace and stacking above listening stats.",
    ],
  },
  {
    version: "0.38.2",
    date: "2026-11-07",
    changes: [
      "Timeline & Sleeve Theme Audit Polish: Refined prefers-reduced-motion in Sleeve skin to preserve essential state feedback and transitions while disabling heavy and disorienting motion.",
      "Dedicated High-Contrast Focus Visible Rings: Added explicit :focus-visible outlines with offset on Sleeve header bell, avatar, and bottom dock navigation tabs for seamless keyboard navigation.",
      "Expanded Header Avatar Tap Targets: Expanded Profile avatar touch targets in both Timeline and Sleeve headers to 44x44px for effortless mobile tapping and accessibility compliance.",
    ],
  },
  {
    version: "0.38.1",
    date: "2026-11-07",
    changes: [
      "Mobile Track & Artist Name Density: Resolved aggressive mobile truncation across Timeline and Sleeve skins so song titles, artist names, and album names display in full without clipping.",
      "Proportional Progress in Separator Lines: Replaced the fixed horizontal volume column on mobile ranked lists with a sleek 2px accent underline along each row's separator border, paired with clean tabular play counts.",
      "Responsive Time Capsule Rows: Redesigned Time Capsule & Rediscover cards on mobile screens so stats badges wrap cleanly to a secondary line, allowing song titles to use the full width of the card.",
      "Clean Mobile Scrobble Grid: Arranged mobile scrobble feeds into a responsive 2-row layout with artwork, title, time, artist, source badge, and liked heart, ensuring long titles have ample horizontal space.",
      "Suppressed Redundant Rank Source Badges: Hid repeated source icons on ranked artist, track, and album lists to prioritise essential entity titles and artist names.",
    ],
  },
  {
    version: "0.38.0",
    date: "2026-11-07",
    changes: [
      "Timeline Data-First Skin: Full live release of the Timeline visual skin across the entire application, presenting a calm, data-first listening interface in both Light and Dark modes with clean tabular typography.",
      "Dedicated Vertical Time Rail: Tracks today's scrobbles on a continuous vertical time rail with high-contrast geometric source markers (Spotify, Apple Music, BBC Sounds, YouTube), precise tabular timestamps, and quick-access heart actions.",
      "Quiet Gaps & Day Rhythm: Highlights quiet periods (60+ minute listening gaps) with subtle dashed connectors and duration labels, reflecting natural pauses and daily listening rhythms.",
      "Hourly Listening Distribution Chart: Interactive 24-hour listening histogram with an active playhead indicator, current-hour highlight, and hourly scrobble volume scaled to your busiest hour.",
      "Minimalist Navigation & Sub-Page Headers: Streamlined bottom tab navigation on mobile, persistent header navigation on desktop, and dedicated sub-page headers with instant Back navigation.",
      "Site-Wide Multi-Page Timeline Styling: Refined layouts across Library, Play, Reports, Gigs & Setlists, Profile, Following, Connect, and Settings while preserving Classic and Sleeve skins completely untouched.",
    ],
  },
  {
    version: "0.37.0",
    date: "2026-11-07",
    changes: [
      "Sleeve Editorial Skin: Complete release of the vinyl-inspired Sleeve visual theme across the entire application, featuring warm Young Serif display typography, editorial card layouts, and dedicated mobile and desktop navigation.",
      "Dedicated Sleeve Today Page: Added a rich, immersive Today experience with vinyl record disc visuals, live-playing status, and an Earlier Today horizontal listening carousel.",
      "Dynamic Ambient Artwork Tinting: Introduced automatic dominant colour extraction from album artwork using Pillow on the backend, dynamically tinting background surfaces (--sl-ground and --sl-card) with a smooth 300ms ambient transition.",
      "Automatic High-Contrast Overlay Calculation: Dynamically calculates high-contrast text and overlay colours (--sl-on-sleeve) against extracted album colours using WCAG relative luminance standards.",
      "Match Album Sleeve Preference: Added an Appearance toggle in Settings allowing users to customise whether the background ambiently tints to the current album sleeve or stays locked to their chosen accent palette.",
      "Site-Wide Multi-Page Sleeve Styling: Restyled Library, Gigs & Setlists, Reports & Stats, Profile, Following, Connect, and Settings into cohesive Sleeve editorial layouts while leaving Classic skin 100% untouched.",
    ],
  },
  {
    version: "0.36.0",
    date: "2026-11-07",
    changes: [
      "Skins Architecture Foundation: Introduced a unified skins framework supporting multiple visual themes (Classic, Sleeve, and Timeline) sharing the same data and routing with zero visual drift.",
      "Skin Selection & Preference Sync: Added skin preferences to the database and user settings, synchronised with local storage and instant inline document initialisation to eliminate theme flashing.",
      "Token Contract & Slot System: Established a shared design token contract and extensible component slot pattern (<Slot name='...' />) enabling isolated skin styles and components without modifying Classic markup.",
      "Automated Multi-Skin Testing: Added comprehensive automated test suites enforcing token contract compliance, flat-by-default rules (zero gradients/shadows), strict CSS selector scoping, and Retro Jukebox immutability.",
    ],
  },
  {
    version: "0.35.0",
    date: "2026-11-06",
    changes: [
      "Profile Account Dropdown Menu: Added an accessible dropdown menu to the Profile outline icon in the top navigation bar, offering quick one-click shortcuts to Profile, Friends, Settings, Connect, and Sign out across desktop and mobile.",
      "First-Visit Redirection & Connection Guidance: Visiting the root web address without an active session now automatically redirects to the Connect & Data Sources welcome hub, preventing empty dashboard states for new visitors and providing clear connection guidance across Profile and Gigs.",
      "Canonical Navigation Routes (/play & /gigs): Established clean, canonical routes for /play and /gigs with seamless backward-compatible redirects from /overview and /setlists.",
      "Standardized Page Eyebrows & Heading Hierarchy: Aligned category eyebrows across all primary sections (Jukebox, Collection, Profile, Community, Preferences, Live music) and promoted Profile to a semantic level-1 heading (<h1>) for screen readers and accessibility.",
      "Unified Secondary Button Styling: Standardized subtle, flat-by-default outline styling across all secondary buttons, retry actions, and status badges in both light and dark themes.",
    ],
  },
  {
    version: "0.34.0",
    date: "2026-11-06",
    changes: [
      "Spotify OAuth Token Rotation & Commit Safety: Hardened token rotation across background ingestion jobs with immediate transaction commits (db.commit()), guaranteeing rotated refresh tokens are safely saved to the database immediately and preventing lost sessions.",
      "Realtime Playback Quota Optimization: Implemented smart in-memory caching for Spotify access tokens in the 10-second playback polling loop, eliminating over 17,000 redundant refresh API calls per day while automatically retrying on token expiration.",
      "Client Cache Isolation & Public Sign Out: Restricted Service Worker offline caching strictly to static app shell assets (bypassing private user API data), purged all client-side CacheStorage entries upon sign-out, and added an accessible Sign Out button to the Profile and Home streaming cards.",
      "Network Security & Ingress Shielding: Protected YouTube channel lookups and Web Push subscriptions against SSRF with strict domain allowlists, shielded worker-internal routes (/internal/) and metrics endpoints from public reverse proxy ingress with HTTP 404 responses, and switched worker token comparison to constant-time verification (hmac.compare_digest).",
      "Database Pre-Migration Snapshots: Added an automated safety snapshot hook (pre_migration_backup.sh) in the backend container that verifies tools and database connectivity before applying Alembic migrations.",
    ],
  },
  {
    version: "0.33.1",
    date: "2026-11-06",
    changes: [
      "Site Integrity & Backend Modernization: Modernized datetime handling across all backend services, queries, models, and background workers to use naive UTC helpers, eliminating over 1,600 Python 3.12+ deprecation warnings while ensuring 100% database schema compatibility.",
      "Frontend Build & Navigation Cleanups: Resolved Vite dynamic import warnings in the Settings notifications panel with clean static imports, and enabled React Router v7 future flags (v7_startTransition and v7_relativeSplatPath) for future-proof route navigation.",
    ],
  },
  {
    version: "0.33.0",
    date: "2026-11-06",
    changes: [
      "Footer What's New Dialog: Replaced the static changelog link in the footer with an interactive version button ('v0.33.0 • What's new') that opens a modal dialog highlighting the latest release changes with a direct link to view full historical changelog updates.",
      "Mobile Header Navigation Alignment: Repositioned mobile navigation elements into a clean two-row header, placing the brand logo on the left with Profile, Connect, and Notifications outline icons in the top right, and the Menu toggle button neatly below the icons.",
    ],
  },
  {
    version: "0.32.0",
    date: "2026-11-06",
    changes: [
      "Header Navigation Polish & Right-Grouped Outline Icons: Renamed 'Overview' to 'Play' and 'Set Lists' to 'Gigs' so every primary section uses a crisp one-word label, and converted 'Profile' and 'Connect' into accessible outline SVG icons grouped on the far right alongside Notifications on both desktop and mobile.",
      "Focused Play Page Layout: Streamlined the Play page (formerly Overview) by placing the Album Jukebox at the top followed directly by Time Capsule & Rediscover, removing duplicate summary counters and top artist/album/track lists already covered by Library and Reports.",
      "Gigs Page Heading Alignment: Updated the Set Lists page heading to 'Gigs' (and '@username's Gigs' when viewing a followed friend's concerts) to match the primary navigation.",
    ],
  },
  {
    version: "0.31.3",
    date: "2026-11-05",
    changes: [
      "Classic Jukebox Dark-Mode Text Contrast Fix: Fixed an issue in the Classic (Retro) Jukebox view where the album title inherited white text in dark mode and became invisible against the light cream pick card. Explicit high-contrast retro ink styling ensures the album title and artist name remain crisp and fully legible across all themes.",
      "Arcade-Themed Filter Button & Drawer: Aligned the Jukebox filter button and expanded drawer in Classic view with the retro arcade cabinet aesthetic, featuring custom 2px slate borders, pastel highlights, and retro buttons instead of modern flat dark pills.",
    ],
  },
  {
    version: "0.31.2",
    date: "2026-11-05",
    changes: [
      "BBC Sounds Repeat Scrobble & Duplicate Fix: Resolved an HTTP 500 error when scrobbling BBC Sounds radio shows. Show scrobbles now embed the session timestamp (matching the YouTube scrobbler) so legitimate repeat listens over time are fully supported, and duplicate uniqueness conflicts are gracefully recognised and skipped rather than crashing.",
    ],
  },
  {
    version: "0.31.1",
    date: "2026-11-05",
    changes: [
      "Jukebox Mobile Text Wrapping & Legibility: Ensured album titles, artist names, and release years wrap naturally onto multiple lines across mobile screen sizes instead of cutting off or squashing against adjacent controls, allowing long titles like 'After The Gold Rush' to remain fully readable.",
      "1001 Checklist Artwork Dimensions & Overflow Protection: Constrained album artwork in the 1001 Albums decade checklist modal to strict 40×40px dimensions with clipped boundaries, preventing large cover images from expanding across adjacent list items.",
      "Exclude Completed Filter Alignment: Fixed an inherited CSS styling collision that caused the 'Exclude previously played albums' filter checkbox to render centred above its text label, restoring clean inline horizontal alignment.",
      "1001 Albums Dataset Character Encoding Cleanup: Repaired 13 double-encoded UTF-8 records in the canonical 1001 Albums dataset (such as Björk, Motörhead, and Déjà Vu) so accented artist names, album titles, and Spotify search URLs display correctly without mojibake.",
      "Retro Jukebox Long-Title Support & Action Parity: Added responsive text wrapping and 1001 completion toggle controls to the Retro Arcade Jukebox view while strictly preserving its original retro cabinet styling.",
    ],
  },
  {
    version: "0.31.0",
    date: "2026-11-05",
    changes: [
      "1001 Albums Generator in Jukebox: Added a dedicated '1001 Albums' mode to the Album Jukebox alongside 'My Library', letting you discover, roll, and play albums from the canonical '1001 Albums You Must Hear Before You Die' list.",
      "Decade & Unified Parent-Genre Filtering: Filter 1001 picks or your personal library albums by decade (1950s through 2020s) and top 10 parent genres (Rock, Pop, Electronic, Soul, Jazz, Punk, Hip Hop, Folk, Metal, Funk) with intelligent subgenre keyword matching.",
      "Exclude Previously Played Albums: Added an optional checkbox in 1001 mode to omit records you've already completed from the Lucky Dip pool so every spin gives you a fresh discovery.",
      "Interactive Decade Checklist Modal: Tapping the progress button in the Jukebox header opens an interactive modal with decade tabs, album artwork thumbnails, search filtering, and manual completion checkboxes to track your journey through all 1001 records.",
      "Automatic 90% Scrobble Threshold & Manual Unmarking: Historical listening data auto-credits an album as completed only when you have scrobbled at least 90% of its distinct track listing, preventing casual single-track shuffle listens from counting. If you manually unmark an album, your choice is permanently respected.",
      "Post-Listen Confirmation Prompt: When you tap 'Open in Spotify' on a 1001 pick, the app remembers and presents a quick prompt on your next visit asking 'Did you listen to this album?' to easily confirm and log your completed record.",
    ],
  },
  {
    version: "0.30.8",
    date: "2026-10-31",
    changes: [
      "Reports Category Grid Layout Fix: Fixed text squashing and proportional bar sizing on mobile Reports cards. Artist, album, and track names remain legible on a single line with neat text ellipsis, and frequency bars are properly bounded without squashing or overflowing.",
      "Component Styling Scoping: Scoped mobile Library list row layout specifically to the Library page, preventing style collisions with shared ranking lists used across Reports and gig summaries.",
    ],
  },
  {
    version: "0.30.7",
    date: "2026-10-31",
    changes: [
      "Slim, High-Density Library List Rows: Streamlined list row height from 64px to 48px, compacting artwork (38px) and row padding while preserving full typography, heart actions, and proportional play count bars.",
      "Clean Default Rows & Selection/Menu Toggle: Selection checkboxes and three-dots context menus are now hidden by default to keep browsing clean and minimal, and appear on demand when clicking the 'Select' toggle button next to List/Grid.",
      "Single-Line Mobile Layout: Mobile list rows now remain neatly on a single line with truncated text rather than wrapping into multiple vertical lines, dramatically increasing the number of visible albums and artists per screen.",
    ],
  },
  {
    version: "0.30.6",
    date: "2026-10-31",
    changes: [
      "Setlist-Style Proportional Play Count Bars: Artists, Albums, and Tracks in Library (list view) and Reports now display clean, proportional frequency bars filled with your active accent colour tint, exactly matching the Setlist leaderboard style.",
      "Clear Number-Inside Bar Presentation: The play count is rendered cleanly inside the proportional bar in bold tabular numbers, with consistent track alignment across all rows and tooltips for complete play counts.",
    ],
  },
  {
    version: "0.30.5",
    date: "2026-10-31",
    changes: [
      "Customisable Visible Amounts Per Category: In Settings → Views, you can now set your preferred visible items per page individually for Scrobbles, Artists, Albums, and Tracks, or have them inherit a global default.",
      "Expanded Page Size Options: Library pagination controls now offer 5, 10, 20, 50, 100, and 250 visible items per page, with instant on-the-fly switching at the bottom of the page and automatic page size adjustment when switching tabs.",
    ],
  },
  {
    version: "0.30.4",
    date: "2026-10-31",
    changes: [
      "Strict 100% Spotify Liked Songs Linking: Tracks that only have YouTube Music scrobbles in your history now automatically link to their Spotify Track ID and show as liked whenever a 100% exact track and artist name match exists in your synced Spotify Liked Songs.",
      "On-Demand Exact Spotify Track Liking: Tapping the heart on a YouTube-only track now searches Spotify for a strict 100% exact track and artist match and likes it on Spotify while keeping your YouTube play history and source badges intact.",
    ],
  },
  {
    version: "0.30.3",
    date: "2026-10-31",
    changes: [
      "Multi-Source Spotify Liking: Fixed a query bug where tracks played on both YouTube Music/Setlist.fm and Spotify could inherit the older non-Spotify ID instead of their Spotify track ID.",
      "Cross-Source Spotify ID Transfer: Any track or scrobble row that has ever been played on Spotify now automatically inherits its Spotify track ID so it can be hearted on Spotify regardless of older scrobble sources.",
    ],
  },
  {
    version: "0.30.2",
    date: "2026-10-31",
    changes: [
      "Spotify Unified Library API: Migrated track and album liking/unliking to Spotify's unified /v1/me/library?uris=... endpoint so likes save reliably without 403 Forbidden errors.",
      "Instant Red Heart Feedback: Updated heart button styling so tapped hearts turn bright solid red immediately without dimming while saving or showing a green hover background on mobile.",
      "Single-Word Album Resolution: Tightened Spotify album ID detection to 22-character Spotify IDs so single-word album titles resolve accurately via your saved albums or Spotify search.",
    ],
  },
  {
    version: "0.30.1",
    date: "2026-10-31",
    changes: [
      "Spotify Scope Alignment: Aligned default Spotify authorisation scopes across Docker Compose configuration to reliably grant library modify permissions.",
      "1-Click Reconnect: Added a direct 'Reconnect Spotify' button in Settings → Scrobble and inside error banners to effortlessly refresh Spotify permissions for track and album liking.",
      "Enhanced Spotify API Diagnostics: Updated track and album liking endpoints with resilient JSON payload delivery and detailed response logging.",
    ],
  },
  {
    version: "0.30.0",
    date: "2026-10-31",
    changes: [
      "Two-Way Spotify Liking: Tap the heart icon anywhere tracks or albums appear (Library, Overview top charts, Connect recent scrobbles, and the Album Jukebox pick) to instantly save them to your Spotify Liked Songs or Saved Albums. Tapping a saved heart unlikes it.",
      "Spotify Scopes & Safe Liking: Added the user-library-modify Spotify permission scope. Songs and albums scrobbled from other sources (e.g. BBC Sounds, YouTube) clearly notify that liking is only available for tracks played through Spotify.",
    ],
  },
  {
    version: "0.29.2",
    date: "2026-10-31",
    changes: [
      "Library Timeline: Limited the 'Scrobbles by year' chart to the last 5 years to eliminate horizontal scrollbars and remove sparse older archive years.",
    ],
  },
  {
    version: "0.29.1",
    date: "2026-10-31",
    changes: [
      "Album Jukebox Archive Depth: When choosing your Library Archive (scrobbled history) as the Jukebox catalogue source, you can now select your archive depth (top 100, 150, 200, 250, or 300 albums) in Settings → General.",
    ],
  },
  {
    version: "0.29.0",
    date: "2026-10-30",
    changes: [
      "Album Jukebox: Break choice paralysis and return to whole-album listening with Lucky Dip, a 3-roll limit, and daily picks on your Overview page. Toggle between a clean Flat Utility view and a nostalgic Arcade Jukebox cabinet.",
    ],
  },
  {
    version: "0.28.9",
    date: "2026-10-30",
    changes: [
      "Song-Title Accent Themes: Personalise your app theme across the whole site with 8 curated music presets inspired by classic songs (Blue Monday, Green Eyes, Red Red Wine, Purple Rain, Fool's Gold, Paint It Black, Pretty in Pink, Orange Crush). Switch presets instantly in Settings → General.",
    ],
  },
  {
    version: "0.28.8",
    date: "2026-10-30",
    changes: [
      "Fixed: the festival heading on a venue row now uses the same style as the other venue names.",
    ],
  },
  {
    version: "0.28.7",
    date: "2026-10-30",
    changes: [
      "Festivals on the Venues tab are listed by edition, with the year, such as V Festival 2009, and a count of the acts you saw there. Open one to see those acts.",
      "A venue where every gig was a festival is headed by the festival name, with the venue and address beneath it.",
    ],
  },
  {
    version: "0.28.6",
    date: "2026-10-30",
    changes: [
      "Artists Seen: a festival gig shows its festival alongside the venue, the same as My Gigs.",
      "Venues: a venue with festival gigs lists its festivals, with a count for each. Open a festival to see all of its gigs there.",
      "Festivals are grouped without their year, so V Festival – 2009 and V Festival – 2008 are one festival, shown as V Festival.",
    ],
  },
  {
    version: "0.28.5",
    date: "2026-10-30",
    changes: [
      "Festival names show where they belong: a festival gig's page puts the festival name above its venue, and My Gigs and Songs Heard show the festival in place of the venue. Festivals without a name still say Festival.",
    ],
  },
  {
    version: "0.28.4",
    date: "2026-10-30",
    changes: [
      "Exports now include the festival tick and name, in both CSV and JSON.",
      "Importing a file reads the festival tick and name, so a restored festival gig keeps them. Tick Update festival names and ticks on gigs I already have to apply an edited export to gigs already in your account. Everything else on those gigs is left as it is.",
    ],
  },
  {
    version: "0.28.3",
    date: "2026-10-30",
    changes: [
      "Festival name: when you tick This was a festival, you can type its name, such as Victorious Festival 2026. The name shows on the Festivals list and in each venue's gig list.",
    ],
  },
  {
    version: "0.28.2",
    date: "2026-10-30",
    changes: [
      "Furthest gigs now lists venues rather than single gigs. A festival appears once, and tapping it shows every band you saw there. The five entries are five different places.",
      "A venue the map doesn't know, such as a casino theatre, is placed at its city instead. Its distance is marked approximate.",
    ],
  },
  {
    version: "0.28.1",
    date: "2026-10-30",
    changes: [
      "Furthest gigs now checks every headline gig you've been to, not just a few per visit. The background job places each new venue on the map within a few minutes, so the list fills in on its own.",
    ],
  },
  {
    version: "0.28.0",
    date: "2026-10-30",
    changes: [
      "Home city: set where you live in Settings > General. The Gigs tab on Reports then shows your five furthest headline gigs from home, in kilometres. Only you see these distances.",
      "Gigs per year now shows the last five calendar years, moving on each year. Show all years reveals the rest.",
      "Live gap shows the top five artists, with Show more for the rest.",
    ],
  },
  {
    version: "0.27.1",
    date: "2026-10-30",
    changes: [
      "Fixed: the Live gap no longer lists artists you've already seen live just because Spotify and Setlist.fm spell their name differently, such as an accent (Maxïmo Park) or a curly apostrophe (Noel Gallagher’s).",
    ],
  },
  {
    version: "0.27.0",
    date: "2026-10-30",
    changes: [
      "Use your Setlist.fm allowance once: after you preview a profile, tap Download these gigs to save every show on it to a file. Import that file later with Import from file and it adds the gigs with their songs without using any Setlist.fm calls.",
      "Profile pages are kept for a day, so previewing a profile and then importing it no longer fetches every page twice.",
      "Gigs with no setlist on Setlist.fm now come through the file import without a lookup each.",
    ],
  },
  {
    version: "0.26.0",
    date: "2026-10-30",
    changes: [
      "Festivals: tick This was a festival when you add or edit a gig. Festival gigs are listed under a Festivals heading at the bottom of the Venues tab, newest first, and get a Festival tag in each venue's list.",
      "Gigs tab on Reports: a new Gigs tab next to Listening shows how many gigs you've been to per month and per year (with festivals), the live gap (artists you play a lot but have never seen live) and your gig bump (average Spotify plays in the two weeks before and after each gig).",
    ],
  },
  {
    version: "0.25.0",
    date: "2026-10-29",
    changes: [
      "See a friend's gigs: on the profile of someone you follow, tap View Gigs to browse their gigs, artists seen, songs heard and venues, the same way View Library shows their scrobbles. Their notes stay private, and nothing can be changed from there.",
      "I was there too: on a friend's gig page, tap + I was there too to add that gig (songs and support acts included) to your own gigs in one go. It answers any Were you there? invite for that gig, and they get a notification.",
    ],
  },
  {
    version: "0.24.0",
    date: "2026-10-29",
    changes: [
      "Edit a gig: logged the wrong date, artist or venue? Tap Edit details on the gig's page. The songs you heard move with it, and so do any support acts you logged that night. Refresh from Setlist.fm keeps your corrections and only updates the songs.",
      "Went with: add the people you follow to a gig from its page. They're asked first: a Were you there? box on their My Gigs lets them add it (songs and support acts included) or dismiss it. People who already logged the show are shown first and just linked.",
      "Artwork for gig songs: songs you've streamed reuse their artwork straight away, and the rest is filled in quietly in the background from Deezer or iTunes, or the artist's photo for things like intros and covers. Refreshing a gig keeps its artwork, and artwork you clear stays cleared.",
    ],
  },
  {
    version: "0.23.0",
    date: "2026-10-29",
    changes: [
      "Much lighter on your Setlist.fm allowance: importing your profile now takes about one request per 20 gigs instead of 21, and logging a gig from search results or the bill needs no extra request.",
      "Imports that hit the daily Setlist.fm limit now carry on by themselves after midnight UTC. Import / Export shows how far a paused import has got, with a Cancel link, and you'll get a notification when it finishes.",
      "File imports that ran out of allowance now fetch the missing songs automatically later.",
      "Fixed: Refresh from Setlist.fm now always fetches the latest setlist instead of a saved copy up to a week old.",
    ],
  },
  {
    version: "0.22.0",
    date: "2026-10-29",
    changes: [
      "On the bill: each gig's page now lists the other acts at that venue that night, under My notes, with a tick for the ones you've logged.",
      "Tap + I was there next to an act to log it in place (as a support act when you're on the headliner's page), with Undo straight after.",
      "Faster, quota-friendly support act lookups: who-else-played results are now cached, so revisiting a gig doesn't use your Setlist.fm allowance.",
    ],
  },
  {
    version: "0.21.0",
    date: "2026-10-29",
    changes: [
      "Import from a file: Import / Export can now read back a CSV or JSON file made with Export. Gigs you've already logged are skipped, and any rows that can't be read are listed by line.",
      "Gig already logged: logging a show you already have (or the same artist on the same day) now asks before logging it again.",
      "Undo and Remove: after logging a gig, tap Undo in the confirmation to take it back, and each My Gigs row has a small Remove link for mistakes.",
      "Venues count one visit per night, even when a support act was saved with a slightly different venue spelling or country.",
    ],
  },
  {
    version: "0.20.0",
    date: "2026-10-29",
    changes: [
      "Fixed the Set Lists layout: the previous redesign used styling the app doesn't load, so rows stacked vertically and the bars were invisible. Every Set Lists page and dialog is now properly styled on desktop and mobile.",
      "Setlist.fm-style statistics: Artists, Songs and Venues show rank (shared on ties), name and a light-blue proportional bar, and each row expands in place.",
      "Songs Heard sidebar: filter the table to one year or one artist, and expand any song to see the gigs you heard it at.",
      "Venues now expand to show every act you've seen at each venue.",
      "Gig setlist pages: tap any gig to open its own page with the date, venue, tour, numbered songs and your notes. Refresh, Copy and Delete live here, and Back returns you to the exact list you came from.",
      "Cleaner navigation: folder-style tabs with plain text links for + Log a Gig and Import / Export, and no more blue pill buttons on titles or rows.",
      "Artists Seen is now sorted by times seen, then most recently seen, matching the page description.",
      "My Gigs now shows every gig you've logged (it previously stopped at your 50 most recent), with numbered pages and a choice of 10, 15, 25 or 50 gigs per page.",
    ],
  },
  {
    version: "0.19.1",
    date: "2026-10-29",
    changes: [
      "Authentic Setlist.fm Visual Redesign: eliminated heavy global button backgrounds so artist names, gig titles, and songs render as clean text links without blue pill boxes.",
      "Setlist.fm Tab Strip Layout: sub-navigation tabs now span the full width as clean underlined text links with a solid tab on the active selection, matching Setlist.fm's Concert Statistics / Song Statistics / Attendance Statistics layout.",
      "Attended Shows Row Structure: My Gigs timeline now displays the stacked date badge (Month / Day / Year) with a vertical divider, blue artist text link, and clean subtitle without bulky action buttons.",
      "Proportional Frequency Bars: aligned proportional progress bars and numbers to match the desktop layout from Setlist.fm.",
    ],
  },
  {
    version: "0.19.0",
    date: "2026-10-29",
    changes: [
      "Setlist.fm Dense Table Redesign: transformed Artists Seen, Songs Heard, and Venues into compact, striped data tables matching Setlist.fm layout and density.",
      "Tie-Aware Ranking: items sharing identical attendance counts share the same rank number, displayed only on the first item with subsequent ties blanked out (1, –, 3, –, 5).",
      "Left-Aligned Frequency Bars: proportional frequency bars now render count values inside on the left with clean hairline borders.",
      "Numbered Ellipsis Pagination: browse leaderboard pages using compact numeric pagination with ellipsis jumping (‹ 1 2 3 … 14 ›) and items-per-page selectors.",
      "Setlist Tracklist & Set Times Redesign: setlist detail drawers now feature blue date pills, artist/venue headings, Set Times information cards, slanted section banners, and continuous track numbering with grey annotations for guests and covers.",
      "Upcoming Gig Left-Accent Rails: future concerts and tour dates in My Gigs and search results now display a solid left primary accent rail.",
    ],
  },
  {
    version: "0.18.0",
    date: "2026-10-29",
    changes: [
      "In-Place Actions on Artists Seen Tab: expanding an artist in the Artists Seen leaderboard now lets you view songs & notes in-place and delete gigs with an inline double-confirmation banner directly where pressed.",
      "Direct Setlist.fm Link & Show ID Lookup: paste full Setlist.fm URLs (like /show/... or /setlist/...) or 8-character setlist IDs directly into the search bar to load upcoming tour dates or specific concerts instantly.",
      "Manual Upcoming & Custom Gig Logger: add upcoming concerts or tour dates not yet cataloged on Setlist.fm directly into your live timeline with Artist, Venue, Date, and personal notes.",
      "Multi-Page Month Search Scanning: searches filtered by Month now scan across multiple pages on Setlist.fm to prevent false empty states on active tour calendars.",
      "Mobile Navigation Bar Polish: redesigned sub-navigation tabs into a sleek, horizontally scrollable segmented pill bar with touch momentum, preventing uneven multi-line wrapping on mobile screens.",
    ],
  },
  {
    version: "0.17.0",
    date: "2026-10-29",
    changes: [
      "In-Place Gig Card Actions: 'View Songs' and 'Delete' now expand and confirm directly inline on the concert card where pressed, keeping your scroll position steady on mobile and desktop without jumping to detached top-level modals.",
      "Inline Setlist & Notes Drawer: seamlessly expand structured setlists with encores, tape tags, copy to clipboard, and personal concert memories editor directly inside your timeline cards.",
      "Month Filter for Concert Searches: added Month selector (01 - January through 12 - December) in search filters and backend search endpoint to easily pinpoint upcoming tour dates.",
      "Upcoming Shows & Search Pagination: search results now group into 'Upcoming Shows' and 'Past Shows' matching Setlist.fm layout, with 'View More Shows (+20)' pagination to browse through extensive tours.",
    ],
  },
  {
    version: "0.16.0",
    date: "2026-10-29",
    changes: [
      "Added Setlist Song Detail Modal: click any concert title or 'View Songs' to see the full setlist broken down into main sets and encores with continuous song numbering, guest features, cover artist notes, and tape intro tags.",
      "Added Setlist Copy to Clipboard: copy nicely formatted concert tracklists with one click.",
      "Added Personal Gig Notes & Diary: record memories (standing spots, ticket info, favourite encore moments) directly on your gigs with inline editing and timeline display.",
      "Added Future Gig & 'I'M GOING' support: concerts occurring in the future automatically display '+ I'M GOING' and an 'Upcoming' badge, with timeline sub-filter tabs ('All Gigs', 'Attended', 'Upcoming').",
      "Redesigned Set Lists visual styling inspired by Setlist.fm: stacked calendar date badges (Month, Day, Year) and proportional count bars on Artists Seen, Songs Heard, and Venues leaderboards adhering strictly to Flat-By-Default design rules.",
    ],
  },
  {
    version: "0.15.4",
    date: "2026-10-29",
    changes: [
      "Fixed Setlist.fm username casing resolution: preserves exact casing and transparently queries candidate casing variations (raw, Capitalized, lowercase) to accommodate Setlist.fm API case-sensitivity.",
      "Added support for Setlist.fm '/attended/' URL paths in profile link input.",
      "Added diagnostic request and response logging for Setlist.fm HTTP calls in container logs.",
      "Refined concert search empty-state messaging to suggest checking earlier tour years if results are not found.",
    ],
  },
  {
    version: "0.15.3",
    date: "2026-10-29",
    changes: [
      "Added Setlist.fm server diagnostics endpoint and warning banner if SETLIST_FM_API_KEY is missing or unconfigured in the production environment.",
      "Added URL parsing and username sanitization to accept full Setlist.fm user profile links (e.g. setlist.fm/user/username) as well as raw usernames.",
      "Fixed silent empty response handling from Setlist.fm API, returning explicit error feedback for missing keys, 401/403 authorisation failures, and 404 users.",
      "Added explicit empty-state feedback when concert search queries return 0 results with guidance to check spelling or broaden filters.",
    ],
  },
  {
    version: "0.15.2",
    date: "2026-10-29",
    changes: [
      "Fixed reverse proxy routing for Set Lists by aligning API prefix with nginx.conf and Vite proxy rules, resolving JSON parse error on gig search and import preview.",
      "Added Setlist.fm Terms of Service attribution footer on Set Lists page.",
    ],
  },
  {
    version: "0.15.1",
    date: "2026-10-29",
    changes: [
      "Added selective Setlist.fm concert import: preview attended gigs from any username with interactive checkboxes, 'Select All' / 'Deselect All' toggles, and total selection counters.",
      "Optimised desktop top navigation by placing 'Set Lists' directly into the primary menu and moving 'Following' alongside 'Settings' in the Profile section.",
      "Wired SETLIST_FM_API_KEY into Docker Compose and production compose files with documented .env.example guidelines.",
      "Fixed Docker container startup packaging in CI smoke tests by aligning service import paths.",
    ],
  },
  {
    version: "0.15.0",
    date: "2026-10-28",
    changes: [
      "Introduced Set Lists navigation hub for concert and gig attendance tracking powered by Setlist.fm.",
      "Added Setlist.fm gig search with Country, Venue, and Year filters.",
      "Added 'I WAS THERE' 1-click attendance logging with automatic support acts detection on the bill.",
      "Automatic concert scrobbling into listening history with non-overlapping chronological sequencing for support acts and headliners.",
      "Added live music leaderboards: Artists Seen with expandable gig date/venue accordions, Songs Heard Live, and Venues Visited.",
      "Added 1-click Setlist.fm historical profile import with automatic daily rate-limit throttling and JSON/CSV gig export.",
      "Added double-confirmation gig deletion modal with support act cascade and automatic concert scrobble removal.",
    ],
  },
  {
    version: "0.14.1",
    date: "2026-10-28",
    changes: [
      "Optimised YouTube Music & Concert Scrobbler for mobile viewports, completely eliminating horizontal scrolling with fluid track row stacking and responsive input layouts.",
      "Expanded touch targets on channel unfollow buttons and track selection checkboxes to meet the >= 44pt mobile accessibility standard.",
      "Added accessible names (aria-labels) to inline editable track title and artist inputs.",
      "Refined dark mode contrast in feedback alerts and channel selector chips using system theme tokens.",
      "Added native lazy-loading and asynchronous decoding across all concert and channel thumbnail assets.",
    ],
  },
  {
    version: "0.14.0",
    date: "2026-10-28",
    changes: [
      "Introduced YouTube Music & Concert Scrobbler in Settings > Scrobble to extract and scrobble live performances from NPR Tiny Desk, KEXP sessions, BBC Music Live Lounge, and festival concerts.",
      "Added Followed Channels support with instant quick-add chips for NPR Music, KEXP, and BBC Music, plus custom channel handles and direct video URL loading.",
      "Built automatic setlist extraction engine supporting timestamped descriptions, setlist headers, and single-song video title parsing with inline editable song titles and artists.",
      "Added 1-click Spotify playlist export for extracted live concert tracklists and seamless repeat concert scrobbling support without database collisions.",
    ],
  },
  {
    version: "0.13.0",
    date: "2026-10-24",
    changes: [
      "Added a full, friendly User Guide directly in Settings with step-by-step walkthroughs for everyday listening, road trip/party scrobble copying with friends, BBC Sounds radio extraction, and library management.",
      "Added an interactive FAQ section in Settings with instant keyword search and accordion answers covering sync delay timing, duplicate prevention, artwork backfills, and device notifications.",
      "Added direct deep-linking support for Settings tabs via ?tab=guide and ?tab=faq.",
    ],
  },
  {
    version: "0.12.0",
    date: "2026-10-18",
    changes: [
      "Added full listening history data export (CSV and JSON) in Settings > Data with high-performance chunked streaming downloads.",
      "Introduced Time Capsule & Rediscover on the Overview page featuring Forgotten Favourites (unplayed tracks with 3+ past plays) and On This Day anniversary tracks.",
      "Added 1-click Spotify playlist creation from rediscovered tracks directly into the connected Spotify account.",
      "Expanded Spotify track URI normaliser to seamlessly support raw 22-character track IDs for playlist creation.",
    ],
  },
  {
    version: "0.11.11",
    date: "2026-10-18",
    changes: [
      "Distilled the Monthly Listening Summary into a high-density Archive Ledger with stat cards, instant Year filter chips, and relative volume bars.",
      "Streamlined the Connect page by pruning redundant chart panels in favor of direct handoff cards to Overview and Reports.",
      "Transformed recent scrobbles on Connect into a focused Recent Ingestion Activity feed with source badges and a direct link to the full Library.",
      "Removed dead monthly card styles and refined Overview page loading feedback to prevent layout shift during date range switches.",
    ],
  },
  {
    version: "0.11.10",
    date: "2026-10-18",
    changes: [
      "Corrected top-level heading hierarchy on the Connect page (WCAG 1.3.1).",
      "Added standard Escape key dismissal to the Copy Scrobbles modal.",
      "Improved Changelog version badge text contrast to satisfy WCAG AA (>= 4.5:1).",
      "Normalised BBC Scope Creep tools styling to use standard design tokens and 0.5px hairline borders.",
      "Refined loading spinner for reduced-motion preferences, using a gentle opacity pulse instead of an abrupt freeze.",
      "Elevated mobile touch targets across menus, compare toggles, calendar chips, and segmented tabs to the >= 44pt accessibility standard.",
    ],
  },
  {
    version: "0.11.9",
    date: "2026-10-18",
    changes: [
      "Redesigned the Connect page into a unified Data Sources Hub with clear cards for Spotify Streaming, History File Imports, and Radio/Tools.",
      "Replaced raw emoji notification bell with an accessible, crisp SVG outline icon and dynamic screen-reader count announcements.",
      "Isolated developer token bypass tools to local development only (stripped from production builds).",
      "Restored mobile touch parity for Library bulk selection, removing suppression rules and adding a sticky, touch-friendly action bar (>= 44pt touch targets).",
      "Added smooth loading feedback when switching date ranges or user views on the Reports page.",
      "Hardened design token fallbacks and resolved dark mode contrast in the bulk action bar.",
    ],
  },
  {
    version: "0.11.8",
    date: "2026-10-18",
    changes: [
      "Added green (positive) and red (negative) colour indicators for percentage differences on the Reports summary cards when comparing previous periods.",
      "Introduced WCAG AA accessible theme tokens (--color-success and dark-mode --color-danger) for clear high-contrast stat comparisons across both light and dark themes.",
    ],
  },
  {
    version: "0.11.7",
    date: "2026-10-18",
    changes: [
      "Added previous period percentage comparisons to Listening minutes and Average per day on the Reports page, giving a complete comparison breakdown across all 3 summary metrics.",
      'Normalised toolbar button text casing so "Compare with Friends" matches the clean title/sentence case of the period comparison toggle.',
    ],
  },
  {
    version: "0.11.6",
    date: "2026-10-18",
    changes: [
      "Streamlined the Reports page layout: removed the clutter banner and unified the summary statistics into a balanced 3-card grid (Scrobbles this period, Listening minutes, and Average per day).",
      'Unified comparison controls: "Compare previous period" and "Compare with friends" now share matching, polished toggle buttons in the toolbar.',
      "Fixed the Overview summary bar grid alignment to evenly balance the active metrics.",
      "Standardized the Following page heading structure to match the rest of the application.",
    ],
  },
  {
    version: "0.11.5",
    date: "2026-10-17",
    changes: [
      "Updated service worker cache name to v5 to ensure existing browsers and installed PWAs immediately load the latest application updates.",
      "Configured production Watchtower instance to ensure future GitHub releases are automatically deployed to the NUC.",
    ],
  },
  {
    version: "0.11.4",
    date: "2026-10-17",
    changes: [
      'Added "Compare with Friends" social listening stats to the Reports page: compare top shared artists, top shared songs, and a minutes-listened leaderboard across your followed friends for any selected date range.',
      "Added responsive cards with individual friend play breakdowns and empty states prompting to follow friends.",
    ],
  },
  {
    version: "0.11.3",
    date: "2026-10-10",
    changes: [
      "Added automated code linting and formatting across the project (Ruff for Python, ShellCheck for Bash scripts, and ESLint + Prettier for React) and wired them into CI alongside the backup restore drill tests.",
      "Fixed a React Hook ordering issue on the Settings page when redirecting to the Changelog, and cleaned up unused imports and legacy scratch scripts.",
    ],
  },
  {
    version: "0.11.2",
    date: "2026-10-09",
    changes: [
      "Increased the default login session duration from 1 hour to 90 days, so you stay logged in without needing to reconnect constantly.",
    ],
  },
  {
    version: "0.11.1",
    date: "2026-10-06",
    changes: [
      "Fixed a bug preventing the notifications page from loading when clicking the bell icon.",
      "Added real-time notification syncing so the bell instantly clears when notifications are read.",
      "Added periodic polling (every 1 minute) to update the unread notification badge automatically while the app is open.",
    ],
  },
  {
    version: "0.10.0",
    date: "2026-10-02",
    changes: [
      "Added support for importing Apple Music (iTunes) listening history exports.",
      "Updated the import functionality to automatically detect processed Apple Music files.",
      "Added Apple Music badge and visual integration to the frontend.",
    ],
  },
  {
    version: "0.9.9",
    date: "2026-09-27",
    changes: [
      "Fixed Scope Creep unfollow button contrast: replaced red-on-blue styling with a high-contrast danger outline design on a transparent background.",
      'Fixed mobile horizontal scrolling in Scope Creep: constrained the "Search BBC Shows" drawer and search results flex layout with text truncation to prevent page overflow on mobile screens.',
      "Added secondary button styling aliases and viewport-safe card constraints in CSS.",
    ],
  },
  {
    version: "0.9.8",
    date: "2026-09-27",
    changes: [
      "Design system & accessibility overhaul: refactored Copy Scrobbles modal to native design tokens and standard modal primitives.",
      "Improved text contrast to meet WCAG AA standards (≥ 4.5:1) for secondary metadata and timestamps.",
      "Eradicated hard-coded light colours across cards, badges, and calendar controls, ensuring clean dark theme rendering.",
      "Expanded mobile touch targets (≥ 44px) for calendar buttons, date presets, and track controls on touchscreen devices.",
      "Made listening heatmap responsive with horizontal scrolling to prevent layout clipping on small viewports.",
      "Enhanced motion performance: removed layout reflows on progress bars and refined like heart animations with clean deceleration.",
    ],
  },
  {
    version: "0.9.7",
    date: "2026-09-27",
    changes: [
      'Redesigned Followed Shows to a visual list with inline "✕ Unfollow" buttons on every show, so you can unfollow any show directly without selecting it first.',
      "Replaced the dropdown picker with a clickable list of followed shows — tap a show to select it, tap again to deselect.",
      "Improved mobile layout for the Followed Shows section with touch-friendly card-style rows.",
    ],
  },
  {
    version: "0.9.6",
    date: "2026-09-27",
    changes: [
      "Added Followed Shows UI and backend support in Scope Creep, allowing you to follow BBC Sounds shows, select episodes, and load tracklists without manual URLs.",
      "Implemented FollowedShow model, migration, and API endpoints for listing, following, unfollowing, fetching episodes, and searching shows.",
      "Updated changelog and bumped frontend version.",
    ],
  },
  {
    version: "0.9.5",
    date: "2026-09-27",
    changes: [
      "Automated playlist loading: added 1-click Spotify authorisation in Scope Creep to automatically pull your playlist library without manual links.",
      "Added playlist search filter to quickly find and select any existing playlist from your library.",
      "Expanded playlist fetching to paginate and load up to 200 of your Spotify playlists.",
    ],
  },
  {
    version: "0.9.4",
    date: "2026-09-27",
    changes: [
      "Added Spotify playlist destination choice in Scope Creep: choose between creating a brand new playlist or appending imported tracks directly to an existing Spotify playlist.",
      "Added Spotify playlist selector to choose from your personal playlists, recently used playlists, or paste any Spotify playlist link or ID.",
    ],
  },
  {
    version: "0.9.3",
    date: "2026-09-27",
    changes: [
      "Added the official BBC Sounds logo badge for all tracks and scrobbles imported from BBC Sounds.",
      "Added automatic album artwork resolution for BBC Sounds tracks, displaying official album covers in the tracklist preview and scrobble history.",
      "Fixed Spotify playlist creation error by migrating to Spotify's latest API specifications.",
      "Fixed scrobble timestamps to accurately display your local listening time (e.g. BST) instead of UTC.",
      "Organised Settings: moved the Scope Creep BBC Sounds tool directly into the Scrobble settings tab.",
    ],
  },
  {
    version: "0.9.1",
    date: "2026-09-26",
    changes: [
      "Enhanced Scope Creep with track selection and direct scrobbling: preview show tracklists, uncheck tracks you skipped, and mark them as listened directly in your history.",
    ],
  },
  {
    version: "0.9.0",
    date: "2026-09-26",
    changes: [
      "Added ability to copy someone's scrobbles (Designed to be used if shared a car journey for example).",
      "Added Scope Creep tool to automatically generate a Spotify playlist from a BBC Sounds show URL.",
    ],
  },
  {
    version: "0.8.4",
    date: "2026-09-25",
    changes: [
      "Added Community Leaderboards to the Following page.",
      "Added a Dark Mode theme toggle to the Settings page.",
    ],
  },
  {
    version: "0.8.3",
    date: "2026-09-25",
    changes: [
      "Improved the user interface with updated styling and touch-friendly buttons.",
      "Added delightful empty states with a heart animation.",
    ],
  },
  {
    version: "0.8.2",
    date: "2026-09-24",
    changes: [
      "Fixed missing genres by automatically fetching them from Last.fm when Spotify is restricted.",
      'Fixed a bug causing "Music Ratio" statistics to display incorrectly.',
    ],
  },
  {
    version: "0.8.1",
    date: "2026-09-23",
    changes: [
      "Added the ability to create shareable image cards for your top artists, albums, and tracks.",
      "Added new Explorer vs Repeater and Singles vs Albums listening ratios.",
      "Added an option to clear broken artwork from your library.",
    ],
  },
  {
    version: "0.8.0",
    date: "2026-09-17",
    changes: [
      "Fixed Spotify rate-limiting issues by optimising background polling.",
      "Removed automatic Liked Tracks sync to prevent Spotify connection drops.",
    ],
  },
  {
    version: "0.7.0",
    date: "2026-08-10",
    changes: [
      "Added Data management settings.",
      "Added ability to backfill missing artwork.",
      "Added advanced delete options by batch or date.",
    ],
  },
];
