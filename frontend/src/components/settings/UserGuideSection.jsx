import React from "react";

export default function UserGuideSection() {
  return (
    <section className="user-guide-section" aria-labelledby="guide-main-heading">
      <div className="guide-header">
        <h2 id="guide-main-heading">User Guide & Manual</h2>
        <p className="guide-subtitle">
          Everything you need to know about tracking your music, listening with friends, and
          unlocking radio tracklists.
        </p>
      </div>

      <nav className="guide-nav-pills" aria-label="Guide Chapters">
        <a href="#guide-getting-started" className="guide-pill">
          Getting Started
        </a>
        <a href="#guide-connecting" className="guide-pill">
          Connecting & Imports
        </a>
        <a href="#guide-friends" className="guide-pill">
          Copying Scrobbles
        </a>
        <a href="#guide-radio" className="guide-pill">
          BBC Sounds
        </a>
        <a href="#guide-exploring" className="guide-pill">
          Reports & Library
        </a>
        <a href="#guide-privacy" className="guide-pill">
          Privacy & Ownership
        </a>
        <a href="#guide-setlists" className="guide-pill">
          Gigs & Concerts
        </a>
      </nav>

      {/* Chapter 1 */}
      <article id="guide-getting-started" className="guide-chapter">
        <h3>1. Getting Started & How It Works</h3>
        <p>
          Welcome to Audio Scrobbler! This app is your personal listening hub. It automatically logs
          the music you listen to across different services, building an independent history and
          deep insights that you own forever.
        </p>

        <div className="guide-callout">
          <strong>What happens automatically?</strong>
          <p>
            Once your Spotify account is connected, our background worker continuously polls your
            account (every 5 minutes by default). You do <em>not</em> need to keep this website open
            for your music to scrobble—it logs safely 24 hours a day, 7 days a week.
          </p>
        </div>

        <h4>Navigating the App & Account Menu</h4>
        <p>
          The navigation bar at the top lets you jump between your primary listening hubs:{" "}
          <strong>Play</strong> (Jukebox & Time Capsule), <strong>Library</strong> (your complete
          song archive), <strong>Reports</strong> (listening stats and trends), and{" "}
          <strong>Gigs</strong> (live concert history). Clicking the <strong>Profile icon</strong>{" "}
          on the far right opens your <strong>Account Menu</strong>, giving you instant access to
          your Profile, Friends, Settings, Connect, and a quick Sign out option.
        </p>

        <h4>Visual Themes & Skins (Classic, Sleeve & Timeline)</h4>
        <p>
          You can personalize your visual experience in <strong>Settings → General</strong> using
          the <strong>Skin switcher</strong>. Timeline is the default skin for new accounts, and
          existing accounts keep the skin they already chose:
        </p>
        <ul>
          <li>
            <strong>Classic:</strong> The familiar, crisp dashboard interface designed for clean
            daily scrobble tracking.
          </li>
          <li>
            <strong>Sleeve:</strong> An editorial, vinyl-inspired music layout featuring warm serif
            typography, vinyl records, and dedicated bottom navigation.
          </li>
          <li>
            <strong>Timeline:</strong> A calm, data-first vertical rail of plays with quiet gaps,
            hourly listening charts, and geometric source markers in both light and dark themes. The
            Today page is that rail: a marker shows where each play came from, and a dashed quiet
            gap appears after an hour or more with nothing played. In the Library, the List and Grid
            buttons switch between rows with play-count bars and a grid of covers.
          </li>
        </ul>
        <p>
          When using the Sleeve skin, enable <strong>Match the album sleeve</strong> in{" "}
          <em>Settings → General</em> to let your ambient background dynamically adapt to the
          extracted dominant tones of your current album artwork with a smooth cross-fade
          transition.
        </p>

        <h4>Scrobbling Modes</h4>
        <ul>
          <li>
            <strong>Standard Background Polling:</strong> Checks your Spotify history every 5
            minutes (customizable in <em>Settings → Scrobble</em>). It grabs all newly completed
            songs since the last check.
          </li>
          <li>
            <strong>Real-time Scrobbling (Optional):</strong> If you have Spotify Premium and want
            mid-track scrobbling before a song finishes, you can turn on Real-time Scrobbling in{" "}
            <em>Settings → Scrobble</em>. This checks your current Spotify playback every 5 minutes
            and logs a track as soon as you listen past your chosen completion percentage (e.g.,
            50%).
          </li>
          <li>
            <strong>Liked Songs Sync:</strong> Automatically keeps a mirror of your Spotify Liked
            Songs in your library, syncing once a day.
          </li>
        </ul>
      </article>

      {/* Chapter 2 */}
      <article id="guide-connecting" className="guide-chapter">
        <h3>2. Connecting & Importing History</h3>
        <p>
          You can access all data sources from the <strong>Connect</strong> page (linked from your
          Profile).
        </p>
        <ol className="guide-steps">
          <li>
            <strong>Spotify Account:</strong> Click "Connect Spotify" on the Connect page to
            authenticate via Spotify's secure login. You can disconnect or reconnect at any time.
          </li>
          <li>
            <strong>Import Past History:</strong> Have years of Spotify or YouTube listening before
            joining this app? You can upload your official history files. Go to{" "}
            <strong>Settings → Data → Import Listening History</strong> and upload your Spotify{" "}
            <code>Streaming_History_Audio_*.json</code> / <code>endsong*.json</code>, YouTube{" "}
            <code>watch-history.json</code>, or prep-script <code>*_processed.json</code> files.
          </li>
          <li>
            <strong>Source Badges:</strong> Every track in your library displays a small badge
            (Spotify, YouTube, or BBC Sounds) showing exactly where that play came from. You can
            toggle these badges on or off in <em>Settings → General</em>.
          </li>
        </ol>
      </article>

      {/* Chapter 3 */}
      <article id="guide-friends" className="guide-chapter">
        <h3>3. Listening with Friends & Copying Scrobbles</h3>
        <p>
          A common dilemma with music scrobbling: you took a shared{" "}
          <strong>car journey or road trip</strong>, or hung out at a party, where a friend was
          connected to the car stereo or speaker. Their account logged the music, but yours missed
          out!
        </p>

        <div className="guide-callout">
          <strong>How to copy tracks you listened to together:</strong>
          <ol className="guide-steps" style={{ marginTop: "0.5rem" }}>
            <li>
              Go to <strong>Profile → Following</strong> and find your friend's profile (or search
              for their username under "Discover Users").
            </li>
            <li>
              On their Profile page, click the <strong>Copy Scrobbles</strong> button.
            </li>
            <li>
              Choose the <strong>Start Time</strong> and <strong>End Time</strong> of your journey
              or hangout.
            </li>
            <li>
              Click <strong>Copy Scrobbles</strong>. All songs played during that period will be
              added to your own listening history!
            </li>
          </ol>
        </div>

        <div className="guide-callout">
          <strong>Or the other way round: share your tracks with a friend.</strong>
          <p style={{ margin: "0.5rem 0" }}>
            If it was <em>your</em> music that played and your friend will forget to add it, open
            their Profile page, click <strong>Share Scrobbles</strong>, choose the{" "}
            <strong>Start Time</strong> and <strong>End Time</strong>, and click{" "}
            <strong>Share Scrobbles</strong>. Your songs from that period are added to their
            history, and they get a notification so they know. You can only share with people you
            follow. Sharing cannot be undone from your side, and the songs are not marked as coming
            from you, so check the times before you confirm.
          </p>
        </div>

        <p className="guide-note">
          <strong>Safe & Smart Deduplication:</strong> If you played music on your own phone during
          part of that time, don't worry. The app automatically checks your library and skips any
          duplicate songs you had already scrobbled during that window.
        </p>

        <h4>Who Follows You</h4>
        <p>
          You get a notification whenever someone starts following you. Open the{" "}
          <strong>Friends</strong> page from the Profile menu to see who follows you under{" "}
          <em>Followers</em>. Press <strong>Remove</strong> next to anyone you don't want following
          you. They aren't told, they lose access to your listening straight away, and they can
          follow you again if they choose.
        </p>
      </article>

      {/* Chapter 4 */}
      <article id="guide-radio" className="guide-chapter">
        <h3>4. BBC Sounds & Radio Tracklists (plus YouTube Concerts)</h3>
        <p>
          Listening to BBC Radio shows, or watching full live performances on YouTube like{" "}
          <strong>NPR Music Tiny Desk Concerts</strong>, <strong>KEXP in-studio sessions</strong>,
          or <strong>BBC Music Live Lounge</strong>? Our built-in extraction tools let you capture
          tracklists and scrobble them with ease.
        </p>

        <h4>Where to find them:</h4>
        <p>
          Go to <strong>Settings → Scrobble tab</strong> and scroll down to the bottom tools
          section. Use the segmented toggle to switch between <strong>Radio / BBC Sounds</strong>,{" "}
          <strong>Live Radio</strong> (Absolute Radio Network, BBC Radio 6 Music, BBC Radio 6 Music
          Indie Forever, and BBC Radio 1 Anthems by UK date and time window), and{" "}
          <strong>YouTube Concerts</strong>.
        </p>

        <h4>Using the YouTube Scrobbler:</h4>
        <ol className="guide-steps">
          <li>
            <strong>Followed Channels:</strong> Follow go-to music channels like NPR Music (
            <code>@nprmusic</code>), KEXP (<code>@kexp</code>), or BBC Music (<code>@BBCMusic</code>
            ). Clicking a channel immediately loads its recent concert uploads and lets you search
            within that channel.
          </li>
          <li>
            <strong>Direct Video Link:</strong> Paste any YouTube video link directly into the URL
            input and click "Load Video & Setlist".
          </li>
          <li>
            <strong>Automatic Setlist Extraction:</strong> The app parses timestamps and setlist
            sections from the video description. You can check/uncheck tracks, edit any song or
            artist names inline, and adjust the listened-at time before scrobbling!
          </li>
        </ol>

        <h4>Using BBC Sounds (Scope Creep):</h4>
        <ol className="guide-steps">
          <li>
            <strong>Paste a Web Link:</strong> Copy the URL of any BBC Sounds episode from your
            browser (e.g., <code>https://www.bbc.co.uk/sounds/play/...</code>) and click "Fetch
            Tracklist".
          </li>
          <li>
            <strong>Followed Radio Shows:</strong> Follow your favorite radio shows so their latest
            episodes appear right inside the tool—no link hunting required!
          </li>
        </ol>

        <h4>What you can do with the extracted songs:</h4>
        <ul>
          <li>
            <strong>Scrobble into your history:</strong> Review the tracklist, uncheck any songs you
            didn't hear, choose the date and time you listened, and click "Scrobble Selected
            Tracks".
          </li>
          <li>
            <strong>Save as a Spotify Playlist:</strong> Click "Export to Spotify Playlist" to
            instantly create a new playlist in your Spotify account or append the songs to an
            existing playlist.
          </li>
        </ul>
      </article>

      {/* Chapter 5 */}
      <article id="guide-exploring" className="guide-chapter">
        <h3>5. Exploring Your Music & Reports</h3>
        <p>Your music comes alive through dedicated dashboards:</p>
        <ul>
          <li>
            <strong>Play:</strong> Your active listening and discovery hub. Features the{" "}
            <strong>Album Jukebox</strong> at the top followed by the{" "}
            <strong>Time Capsule &amp; Rediscover</strong> section (rediscover "Forgotten
            Favourites" and "On This Day" moments, with one-click export to Spotify).
          </li>
          <li>
            <strong>Library:</strong> Browse every play you've ever logged. Filter by entity, toggle
            between list and grid views, view proportional frequency bars showing play distributions
            at a glance, search by keyword, and filter by custom date ranges. Rows in list view are
            streamlined for high information density; clicking the <strong>Select</strong> toggle
            reveals row checkboxes and item options (Block, Delete, Clear Artwork) on demand.
          </li>
          <li>
            <strong>Reports:</strong> Deep analytical insights. Explore your listening heatmap (what
            days and times you listen most), your 24-hour listening clock, music breakdown by
            decade, top genres, and compare stats side-by-side with friends you follow. The{" "}
            <em>Gigs</em> tab next to Listening shows your gigs per month and year, artists you play
            a lot but have never seen live, and how your listening changes around each gig. Gigs per
            year shows the last five years, and <em>Show all years</em> reveals the rest. With a
            home city set in <em>Settings → General</em>, the <em>Furthest gigs</em> panel lists
            your five furthest headline gigs from home.
          </li>
          <li>
            <strong>Your year in review (Wrapped):</strong> On the evening of 31 December a banner
            and a notification tell you your Wrapped is ready. Tap the right side of the screen to
            go on and the left to go back. It covers your music, then your gigs: how many, the miles
            travelled there and back as the crow flies, and which months you went. The Share button
            turns the slide you are on into a picture, and <strong>Share link</strong> creates a
            private link so anyone can tap through the whole story without signing in (use{" "}
            <strong>Stop sharing</strong> anytime to turn the link off). Past years, back to 2020,
            are kept in the Wrapped tab on Reports, after Gigs. Earlier years have no banner or
            notification and don&apos;t change once made. Minutes are estimated from track length,
            and miles need a home city set in <em>Settings → General</em>.
          </li>
          <li>
            <strong>Hints on Reports:</strong> Tap the ⓘ next to a chart or card title to see a
            short plain-English note on what it shows and how to read it.
          </li>
          <li>
            <strong>Recommend Music to Friends:</strong> Tap the share icon next to the heart on a
            track or album, pick a friend you follow, add an optional note, and send. Your friend
            sees it at the top of their Play page, can rate it with a thumbs up or down and send a
            reply, and gets a phone alert if notifications are on. Use <em>View all</em> (or{" "}
            <em>Account menu → Recommendations</em>) to browse all Received and Sent recommendations
            and track your thumbs up / down success rate.
          </li>
          <li>
            <strong>Theme & Accent Colour Personalization:</strong> Make the site feel like yours by
            picking your favorite accent color in <em>Settings → General</em>. Choose from 8 curated
            music presets based on iconic song titles (Blue Monday, Green Eyes, Red Red Wine, Purple
            Rain, Fool's Gold, Paint It Black, Pretty in Pink, Orange Crush). Your choice updates
            buttons, active tabs, charts, and heatmaps seamlessly.
          </li>
          <li>
            <strong>Album Jukebox, 1001 Albums & Rough Trade Challenges:</strong> Return to
            whole-album listening and beat choice paralysis with the Album Jukebox on your Play
            page. You can toggle between <strong>My Library</strong> (drawing from your Spotify
            Saved Albums or most-scrobbled Library Archive), <strong>1001 Albums</strong> (the full
            canonical <em>1001 Albums You Must Hear Before You Die</em> list), and{" "}
            <strong>Rough Trade Top 100</strong> (700 canonical records across 7 annual editions
            from 2020 through 2026). All modes offer unified parent genre filtering (Rock, Pop,
            Electronic, Soul, Jazz, Punk, Hip Hop, Folk, Metal, Funk) with year/decade selectors. In
            both challenge modes, you can exclude previously played records, track overall
            completion via the progress button, open a dedicated checklist modal to manually check
            off records, and confirm completed albums via the post-listen prompt when you open a
            pick in Spotify. Lucky Dip gives you up to three rolls (Re-roll shows how many are
            left), and the button at the bottom of the Jukebox switches between the Flat and Arcade
            views. In the Flat view, you can also tap <strong>Play on Spotify</strong> to start
            playback on your active Spotify Connect device, or generate a personal token in{" "}
            <em>Settings → General → Album Jukebox</em> for the <strong>Scrobbler Jukebox</strong>{" "}
            Android Auto companion app—including standard and customisable profiles clearly labelled
            as <em>(Album)</em> or <em>(Singles)</em> for Library, 1001, Rough Trade, Listening
            History, Time Capsule, Gig Prep All, Gig Prep Next, BBC 6 Music Finds, Friends&apos;
            Recommendations, Singles count modes, Queue Order, Decades, Genres, Daily Pick, and
            Forgotten Favourites, Hide/Unhide profile management, an in-app Help &amp; Guide, plus
            automatic GitHub update alerts inside the phone app.
          </li>
          <li>
            <strong>Customisable Visible Amounts & Pagination:</strong> In the Library, you can
            select how many items appear on each page (5, 10, 20, 50, 100, or 250) using the
            segmented buttons at the bottom. In <em>Settings → Views</em>, you can also set your
            global default visible amount per page, or customise default visible amounts
            individually for Scrobbles, Artists, Albums, and Tracks so each tab opens at your
            preferred density.
          </li>
          <li>
            <strong>Two-Way Spotify Liking:</strong> Heart icons appear on tracks and albums across
            the app (in your Library, Connect recent scrobbles, and the Album Jukebox pick). Tapping
            an outline heart immediately saves the song to your Spotify Liked Songs or the album to
            your Spotify Saved Albums. Tapping an active red heart removes it. If a track or album
            was scrobbled from another source (such as BBC Sounds or YouTube Music), tapping the
            heart explains that liking is only supported for music played through Spotify.
          </li>
          <li>
            <strong>Shareable Image Cards:</strong> Want to brag about your top music? In the
            Library, click the "Share" button to generate a beautiful, formatted image card ready to
            download or send directly to friends. Choose between 2×2 (4 items), 2×3 (6 items -
            portrait), 3×2 (6 items - landscape), or 3×3 (9 items - square collage, default). You
            can also optionally stamp key stats directly onto the card, including total listening
            time with percentage change, active sources breakdown, and discovery counts!
          </li>
          <li>
            <strong>Streaks, Personas & Milestones:</strong> The Reports dashboard now celebrates
            your listening habits with active streaks, peak listening days, heavy rotation tracks,
            and earned persona archetypes (Night Owl, Weekend Warrior, Discovery Voyager, Catalogue
            Loyalist, and Deep Diver).
          </li>
          <li>
            <strong>1001 Challenge, Rough Trade Top 100 & Live Gig Cross-Over:</strong> Track how
            many albums you've checked off from the{" "}
            <em>1001 Albums You Must Hear Before You Die</em> challenge and from Rough Trade's
            Albums of the Year lists in the selected timeframe, and see which artists you've
            experienced live in concert that you played this period. Each card shows the first five;
            click <em>View all</em> to see the full list for the period.
          </li>
          <li>
            <strong>Customisable Report Widgets:</strong> Click <em>⚙ Customise Widgets</em> in the
            reports toolbar to toggle any card on or off, and choose whether your top leaderboards
            display Top 5 or Top 10 items. Your preferences are saved automatically on your device.
          </li>
        </ul>
      </article>

      {/* Chapter 6 */}
      <article id="guide-privacy" className="guide-chapter">
        <h3>6. Privacy, Cleanup & Data Ownership</h3>
        <p>You are always in complete control of your data:</p>
        <ul>
          <li>
            <strong>Blocking Items:</strong> Left background white noise or a podcast playing on
            Spotify? Click the three-dots menu on any track, album, or artist in your Library and
            select <em>Block</em>. Blocked items are permanently excluded from all stats, reports,
            and rankings without deleting your raw play logs. You can review and unblock items at
            any time in <em>Settings → Data</em>.
          </li>
          <li>
            <strong>Cleaning Up Accidental Imports:</strong> Need to remove an import batch or wipe
            a specific date range? Visit <em>Settings → Danger Zone</em> to permanently delete
            scrobbles by source, date span, or file batch.
          </li>
          <li>
            <strong>Backfill Missing Artwork:</strong> If an imported track or obscure single is
            missing album art, go to <em>Settings → Data</em>
            and run "Backfill Missing Artwork" to automatically search Apple Music and Deezer for
            cover art.
          </li>
          <li>
            <strong>Export Your Complete History:</strong> You own your data. Go to{" "}
            <em>Settings → Data</em> to download your complete listening history anytime as a clean
            spreadsheet CSV or structured JSON file.
          </li>
          <li>
            <strong>Signing Out &amp; Cache Privacy:</strong> Need to switch accounts or sign out on
            a shared computer? You can sign out at any time from your Profile page or from the
            Spotify card on the Connect page. Signing out clears your local session tokens and
            automatically wipes all offline application CacheStorage data from your browser.
          </li>
        </ul>
      </article>

      {/* Chapter 7 */}
      <article id="guide-setlists" className="guide-chapter">
        <h3>7. Gigs & Live Concert Tracking</h3>
        <p>
          Audio Scrobbler lets you track in-person concerts and gigs you attend, powered by
          Setlist.fm:
        </p>
        <ul>
          <li>
            <strong>Discover Upcoming &amp; Local Gigs:</strong> Open the <em>Discover</em> tab
            under <em>Gigs</em> to see upcoming and newly announced shows (mainstream UK touring
            rooms come from Gigstamp and grassroots/local UK events come from Skiddle) for your
            regularly played or seen-live artists (<em>My Artists</em>), switch to{" "}
            <em>Local Radar</em> to browse shows within a mile radius of your saved{" "}
            <em>Home city</em>, or choose <em>National</em> to browse upcoming UK shows and pick
            specific cities (such as Birmingham and Oxford) from the collapsible <em>UK cities</em>{" "}
            picker (both Local Radar and National have an <em>Only gigs by my artists</em> tick
            box). Open the <strong>Filters</strong> button at the top right to filter by{" "}
            <em>New this week only</em>, <em>Shortlist only (Interested)</em>, <em>Venue scale</em>{" "}
            (All, Major, or Grassroots), and <em>Within music</em> toggles (tribute acts, covers
            bands, open mic and jam nights, and classical concerts are hidden by default so the list
            stays focused on original live music, and can be switched on individually). Pick{" "}
            <em>When</em> (any time, this weekend, next 7 or 30 days) and use{" "}
            <em>Artist criteria</em> to choose between your Top N artists or artists you played at
            least X times in the last Y months. When you change the filters,{" "}
            <em>Save these as my default</em> appears so they are remembered. Mark gigs with{" "}
            <strong>I&apos;m interested</strong> or <strong>+ I&apos;m going</strong>, and tap{" "}
            <em>What do the labels mean?</em> for a key to the badges. A <em>Check line-up</em>{" "}
            label means one of your artists is named in the event title but not in the listed
            line-up, so check it before you plan around it. The list refreshes a few times a day, so
            a brand new gig may take a few hours to appear. Gigs you have already logged show{" "}
            <strong>✓ Going</strong>, which opens that gig.
          </li>
          <li>
            <strong>Find &amp; Log a Gig:</strong> Head to the <em>Gigs</em> tab and tap{" "}
            <em>+ Log a Gig</em>. Search by artist name with optional filters for country, venue,
            month, or year. You can also paste direct Setlist.fm show/setlist links (e.g.{" "}
            <code>https://www.setlist.fm/show/...</code> or <code>/setlist/...</code>) or
            8-character setlist IDs directly into the search box to load any concert immediately
            without extra API quota. If an upcoming tour date isn't listed on Setlist.fm yet, tap{" "}
            <strong>+ Add Upcoming Show Manually</strong> to save it to your timeline with
            countdowns and notes. Results group into <em>Upcoming Shows</em> and <em>Past Shows</em>{" "}
            with a <em>View More Shows (+20)</em> button for long tours. Tap a show's title to
            preview its setlist before logging. Click <strong>✓ I WAS THERE</strong> to log past
            shows, or <strong>+ I'M GOING</strong> for future concerts.
          </li>
          <li>
            <strong>Dedicated Gig Pages:</strong> Tap any gig in <em>My Gigs</em>, or inside an
            expanded artist, song or venue row, to open its full gig page: date, venue, city, and
            tour, followed by the setlist numbered in continuous order, split into main sets and
            encores, with guest, cover, and tape notes. Use <em>&larr; Back</em> to return to
            exactly where you were (same tab, pagination page, and expanded row). From the gig page
            you can also <em>Refresh from Setlist.fm</em> (always pulls the fresh live version,
            bypassing older caches), <em>Copy setlist</em> to clipboard, <em>Edit details</em> to
            fix a wrong date, artist, venue or tour (its scrobbles and support acts move with it,
            and Refresh keeps your corrections), or <em>Delete gig</em> (with an option to remove
            the support acts logged that night).
          </li>
          <li>
            <strong>Went With:</strong> On a gig&apos;s page, tap <em>+ Add people</em> under{" "}
            <em>Went with</em> to add people you follow who were there too (anyone who already
            logged the show is listed first). Nothing is added to their account without asking: they
            get a notification and a <em>Were you there?</em> box at the top of their{" "}
            <em>My Gigs</em> to <em>Add to my gigs</em> (songs and support acts included) or{" "}
            <em>Dismiss</em>. Your notes are never shared.
          </li>
          <li>
            <strong>Friends&apos; Gigs:</strong> On the profile of someone you follow, tap{" "}
            <em>View Gigs</em> to browse their gigs, artists, songs and venues (read-only; their
            notes stay private). On one of their gig pages, tap <em>+ I was there too</em> to add
            it, with its songs and support acts, to your own gigs.
          </li>
          <li>
            <strong>Festivals:</strong> When you add a gig, or tap <em>Edit details</em> on an
            existing one, tick <em>This was a festival</em>. Festival gigs are listed under a{" "}
            <em>Festivals</em> heading at the bottom of the <em>Venues</em> tab.
          </li>
          <li>
            <strong>On the Bill:</strong> Under <em>My notes</em> on any gig page, see the other
            acts who played that venue the same night. Acts you&apos;ve already logged display{" "}
            <em>✓ I was there</em> and link to their own gig page. Tap <em>+ I was there</em> next
            to any unlogged act to record it in place (from a headliner&apos;s page it automatically
            saves as a support act), with an instant <em>Undo</em> option straight after. Support
            act lookups are cached so revisiting a gig uses no Setlist.fm quota.
          </li>
          <li>
            <strong>Already-Logged Protection &amp; Instant Undo:</strong> If you try to log a show
            you already have (or the same artist on the same day), the app prompts you first to
            prevent accidental duplicates. Made a mistake? Tap <em>Undo</em> in the toast
            notification right after logging, or click the small <em>Remove</em> link directly on
            the gig&apos;s row in <em>My Gigs</em>.
          </li>
          <li>
            <strong>Personal Gig Diary &amp; Memories:</strong> Add personal concert memories (who
            you went with, standing spots, favourite encore moment, ticket details) in the{" "}
            <em>My notes</em> editor on each gig&apos;s page.
          </li>
          <li>
            <strong>Future Gigs &amp; &ldquo;I&apos;M GOING&rdquo;:</strong> Shows with a future
            date automatically show <em>+ I&apos;M GOING</em> instead of <em>✓ I WAS THERE</em>. In{" "}
            <em>My Gigs</em>, use the sub-filters under the heading to toggle between <em>All</em>,{" "}
            <em>Attended</em>, or <em>Upcoming</em>.
          </li>
          <li>
            <strong>Support Act Prompts:</strong> When logging a show from search, the app
            automatically checks for other performers who played at the venue that night and prompts
            you to select any support bands you watched.
          </li>
          <li>
            <strong>Automatic Concert Scrobbles:</strong> All songs from your logged gigs are
            sequenced chronologically and added to your listening library with source{" "}
            <code>setlistfm</code>, seamlessly appearing in your scrobble charts, top tracks, and
            listening reports. Songs you&apos;ve also streamed reuse that artwork straight away; the
            rest is looked up in the background (Deezer, then iTunes, then the artist&apos;s photo),
            a few dozen songs every 15 minutes.
          </li>
          <li>
            <strong>Setlist.fm-Style Music Statistics:</strong>
            <ul style={{ marginTop: "0.4rem" }}>
              <li>
                <em>Artists Seen:</em> Ranks artists by times seen, then most recently seen, with a
                light-blue proportional bar and tie-aware ranking (tied counts share a rank number).
                Tap an artist to expand every gig you saw them at.
              </li>
              <li>
                <em>Songs Heard:</em> Counts every live song heard in concert. Features a sidebar to
                filter by year or artist, and expands to show which gigs you heard that track at.
              </li>
              <li>
                <em>Venues:</em> Ranks venues by nights visited (counting one visit per night even
                if support acts had slight venue spelling differences). Tap a venue to expand every
                act you saw there. Multi-act festival bills on the same date count as 1 festival
                visit.
              </li>
              <li>
                <em>Gig Intelligence &amp; Odyssey Map:</em> On the Reports &gt; Gigs tab, explore
                an interactive map of your past concert history (strictly events that have already
                occurred) with round-trip journey arcs radiating from your home city, total travel
                odometers, and milestone achievement badges (Solo Explorer, Road Warrior, Century
                Club, Live First, Mud Survivor, and active monthly gig streaks).
              </li>
              <li>
                <em>Gig report widgets:</em> The Gigs tab also has Live Artist Rankings, Annual Gig
                Cadence, Venue Stomping Grounds, Post-Gig Surge, the Setlist Replay Tracker, Day of
                Week Rhythm, Furthest Gigs, Gigs by Month &amp; Year and Live Gap. Use{" "}
                <em>Customise widgets</em> to turn any of them off.
              </li>
              <li>
                <em>Live-First Discoveries &amp; Listening Surges:</em> Uncover bands you saw live
                in person before you ever recorded a stream, track post-concert listening surges (+%
                bump in plays), and explore your concert cadence across days of the week. Customise
                which panels you see or filter by focus sub-tabs. You can also tag gigs as
                <em>Cover band / Tribute act</em> or <em>Support act</em> when logging or editing
                shows.
              </li>
            </ul>
          </li>
          <li>
            <strong>Setlist.fm Account Import, File Import &amp; Export:</strong>
            <ul style={{ marginTop: "0.4rem" }}>
              <li>
                <em>Profile Import:</em> Enter your Setlist.fm username or profile URL (e.g.{" "}
                <code>https://www.setlist.fm/user/crispylettuce</code>) under{" "}
                <em>Import / Export</em>. You can preview all shows, tick specific gigs, and import
                them in bulk. Imports are optimised to use ~1 request per 20 gigs. If an import hits
                Setlist.fm&apos;s daily rate limit, it pauses gracefully and resumes automatically
                after midnight UTC; you can track progress, cancel anytime, and receive a
                notification when finished.
              </li>
              <li>
                <em>Download Once, Import Free:</em> After you preview a profile, tap{" "}
                <em>Download these gigs</em> to save every show on it, with its songs, to a file.
                Importing that file later uses no Setlist.fm calls, so it's the way to avoid using
                your daily allowance twice. Profile pages are also kept for a day.
              </li>
              <li>
                <em>File Import &amp; Backup:</em> Download your full gig history as JSON or CSV
                anytime. Use <em>Import from a File</em> to restore your data or migrate between
                accounts; existing gigs are skipped, and file imports that run out of quota
                automatically fetch missing songs later. Festival ticks and names come through too;
                tick <em>Update festival names and ticks on gigs I already have</em> to apply an
                edited export to gigs you already have.
              </li>
            </ul>
          </li>
        </ul>
      </article>
    </section>
  );
}
