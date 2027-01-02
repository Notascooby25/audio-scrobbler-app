import React, { useState } from "react";
import { REPORT_HINTS } from "../../reportHints";

const REPORT_MEANINGS = [
  ["Explorer vs. Repeater", "ratios.explorer"],
  ["Singles vs. Albums", "ratios.singles"],
  ["New vs. Familiar", "ratios.new"],
  ["Current Streak", "milestones.streak"],
  ["Peak Listening Day", "milestones.peak"],
  ["Heavy Rotation", "milestones.rotation"],
  ["Period Persona", "milestones.persona"],
  ["Listening routines", "routines"],
  ["Listening clock", "clock"],
];

const FAQ_DATA = [
  {
    id: "getting-started-spotify",
    category: "Getting Started",
    question: "How do I get started and connect my Spotify account?",
    answer: (
      <>
        <p>
          Open the <strong>Profile icon</strong> menu in the top right and choose{" "}
          <strong>Connect</strong>, then click <em>Connect Spotify</em> and sign in with Spotify.
          From then on, the app logs your listening in the background, so you don&apos;t need to
          keep the website open.
        </p>
        <p>
          You can disconnect or reconnect at any time. If the app asks you to reconnect, it needs a
          new Spotify permission, for example to save songs you like. Click{" "}
          <em>Reconnect Spotify</em> in <strong>Settings → Scrobble</strong> and approve it.
        </p>
      </>
    ),
  },
  {
    id: "import-history",
    category: "Getting Started",
    question: "How do I import my past Spotify or YouTube listening history?",
    answer: (
      <>
        <p>
          Go to <strong>Settings → Data → Import Listening History</strong> and upload your history
          files. The app accepts Spotify&apos;s Extended Streaming History (
          <code>Streaming_History_Audio_*.json</code> or <code>endsong*.json</code>), YouTube
          Music&apos;s <code>watch-history.json</code>, and prep-script{" "}
          <code>*_processed.json</code> files.
        </p>
        <p>
          You can pick several files at once. They are imported one after another, and you see
          combined totals at the end. Plays you already have are detected and skipped, so
          overlapping files are safe.
        </p>
      </>
    ),
  },
  {
    id: "page-map",
    category: "Getting Started",
    question: "What does each page in the app do?",
    answer: (
      <ul>
        <li>
          <strong>Play:</strong> your listening and discovery hub, with the Album Jukebox, the Time
          Capsule, and any music friends have recommended.
        </li>
        <li>
          <strong>Today:</strong> in the Timeline and Sleeve skins, a live view of what you have
          played today.
        </li>
        <li>
          <strong>Library:</strong> every play you have logged, by scrobble, artist, album or track.
        </li>
        <li>
          <strong>Reports:</strong> stats and trends for a date range you choose. Its tabs are
          Listening, Gigs and Wrapped (your years in review).
        </li>
        <li>
          <strong>Gigs:</strong> log concerts, see setlists, and track your live history. The{" "}
          <em>Discover</em> tab finds upcoming shows.
        </li>
        <li>
          <strong>Profile icon menu:</strong> your Profile, Friends, Settings, Connect, and Sign
          out.
        </li>
      </ul>
    ),
  },
  {
    id: "offline-install",
    category: "Getting Started",
    question: "Can I install the app, and does it work offline?",
    answer: (
      <>
        <p>
          <strong>Yes, you can install it.</strong> On iPhone or iPad, open the site in Safari, tap{" "}
          <strong>Share</strong>, then <strong>Add to Home Screen</strong>. On Android and desktop,
          use your browser&apos;s <em>Install app</em> option.
        </p>
        <p>
          Offline, the app itself still opens and shows a banner saying you are offline. Your
          listening data is private and is not stored on the device, so lists and reports need a
          connection to load.
        </p>
      </>
    ),
  },
  {
    id: "year-wrapped",
    category: "Reports & Stats",
    question: "When does my year in review (Wrapped) arrive, and can it change?",
    answer: (
      <>
        <p>
          It unlocks at 6pm UK time on 31 December, with a banner, a bell notification and, if you
          have phone alerts on, a push. You need at least 30 plays or one gig in the year to get
          one.
        </p>
        <p>
          The numbers are saved when they&apos;re made. Just after midnight on 1 January a full-year
          version replaces the 31 December one, so anything logged late is included, and any slide
          that changed shows an Updated tag. Minutes are estimated from track length, and gig miles
          are there and back as the crow flies from your home city.
        </p>
        <p>
          Earlier years are built too, back to 2020, for any year where you had at least 30 plays or
          a gig. They sit in the Wrapped tab on Reports with no banner or notification, and they
          don&apos;t change once made.
        </p>
      </>
    ),
  },
  {
    id: "wrapped-where-and-share",
    category: "Reports & Stats",
    question: "Where do I find my past Wrapped years, and can I share a slide?",
    answer: (
      <>
        <p>
          Open <strong>Reports</strong> and choose the <strong>Wrapped</strong> tab. It lists your
          years in review, newest first, and <em>Play story</em> opens one. Wrapped also builds one
          for each earlier year back to 2020, as long as you had at least 30 plays or a gig that
          year. Those earlier years have no banner or notification, and they don&apos;t change once
          made. The tab is only on your own Reports, so friends can&apos;t see yours.
        </p>
        <p>
          Every slide has a <strong>Share</strong> button. It makes a picture, which your phone
          offers to send through its share menu, or which downloads on a computer. To share the
          whole story, tap <strong>Share link</strong> on the Wrapped card or inside the
          story—anyone with that link can tap through all the slides without signing in, and you can
          tap <strong>Stop sharing</strong> anytime to turn the link off. A year that starts part
          way through your records says so, for example <em>From 14 March</em>.
        </p>
      </>
    ),
  },
  {
    id: "gig-report-widgets",
    category: "Reports & Stats",
    question: "What are the widgets on the Gigs report, and can I hide them?",
    answer: (
      <>
        <p>
          The Gigs tab on Reports is split into <em>All Intelligence</em>, <em>Travel &amp; Map</em>
          , <em>Badges &amp; Streaks</em> and <em>Discoveries &amp; Bump</em>. The widgets are:
        </p>
        <ul>
          <li>
            <strong>Gig Odyssey Map:</strong> every venue you have visited, with a Festivals on/off
            switch.
          </li>
          <li>
            <strong>Live Artist Rankings:</strong> the artists you have seen most often.
          </li>
          <li>
            <strong>Annual Gig Cadence:</strong> a grid of when in each year you go to gigs.
          </li>
          <li>
            <strong>Venue Stomping Grounds:</strong> your most visited venues. A night counts once,
            however many acts you saw.
          </li>
          <li>
            <strong>Badges &amp; Streaks:</strong> milestones you have unlocked.
          </li>
          <li>
            <strong>Post-Gig Surge:</strong> how much more you play an act after seeing them.
          </li>
          <li>
            <strong>Setlist Replay Tracker:</strong> songs you have heard live.
          </li>
          <li>
            <strong>Day of Week Rhythm, Furthest Gigs, Gigs by Month &amp; Year</strong> and{" "}
            <strong>Live Gap</strong> round it out.
          </li>
        </ul>
        <p>
          Use the <em>Customise widgets</em> button on the Gigs tab to turn any widget on or off.
          Gigs that haven&apos;t happened yet are never counted.
        </p>
      </>
    ),
  },
  {
    id: "reports-overview",
    category: "Reports & Stats",
    question: "What do the numbers and charts on the Reports page mean?",
    answer: (
      <>
        <p>
          Reports summarises the date range you pick at the top. Tap the small <strong>ⓘ</strong>{" "}
          next to a chart or card title to see a short explanation. The main ones:
        </p>
        <ul>
          {REPORT_MEANINGS.map(([name, hintId]) => (
            <li key={hintId}>
              <strong>{name}:</strong> {REPORT_HINTS[hintId]}
            </li>
          ))}
        </ul>
        <p>
          <em>Compare previous period</em> shows how this range compares with the one before it, and{" "}
          <em>Compare with Friends</em> adds the people you follow. Use <em>Customise Widgets</em>{" "}
          to turn any card on or off.
        </p>
      </>
    ),
  },
  {
    id: "reports-album-cards",
    category: "Reports & Stats",
    question: "What are the 1001 Albums, Rough Trade and Live Artist cards on Reports?",
    answer: (
      <>
        <p>
          These three cards sit side by side near the top of Reports. The{" "}
          <strong>1001 Albums</strong> and <strong>Rough Trade Top 100</strong> cards show how many
          of those albums you have completed, and which ones you finished in the date range you
          picked. The <strong>Live Artist</strong> card shows which artists you have seen live that
          you also played in that range.
        </p>
        <p>
          Each card shows the first five, with a <strong>View all</strong> button underneath when
          there are more. It opens a scrollable list of everything from that period.
        </p>
        <p>
          <strong>Why is an album I just played missing?</strong> Albums are ticked off when you
          open the Jukebox, so a record you have only scrobbled may not appear until your next visit
          there. You can hide any of the cards with <em>Customise Widgets</em>.
        </p>
      </>
    ),
  },
  {
    id: "genre-sources",
    category: "Reports & Stats",
    question: "Where do the genres in Top genres come from, and why are some artists missing?",
    answer: (
      <>
        <p>
          Spotify supplies the genres for each artist where it has any. For artists Spotify has no
          genres for, the app asks{" "}
          <a href="https://musicbrainz.org" target="_blank" rel="noopener noreferrer">
            MusicBrainz
          </a>
          , a free community music database, as a backup. A few artists are in neither, and those
          stay out of Top genres.
        </p>
        <p>
          Genres are looked up in the background, a few artists every five minutes, so a new artist
          can take a while to appear. An artist with no genres anywhere is checked again about once
          a month.
        </p>
      </>
    ),
  },
  {
    id: "recommend-music",
    category: "Friends & Social",
    question: "How do I recommend a song or album to a friend?",
    answer: (
      <>
        <p>
          Tap the <strong>share icon</strong> next to the heart on a track or album, choose a friend
          you follow, optionally add a short note, and press <em>Send Recommendation</em>.
        </p>
        <p>
          Your friend sees it at the top of their <strong>Play</strong> page under{" "}
          <em>Recommendations</em>, with buttons to play it, rate it with a thumbs up or down, and
          leave a quick reply. Both of you can also open <em>View all</em> (or{" "}
          <strong>Account menu → Recommendations</strong>) to browse past Received and Sent picks
          and see your thumbs up / down hit rate.
        </p>
      </>
    ),
  },
  {
    id: "jukebox-rough-trade",
    category: "General & Appearance",
    question: "What is the Rough Trade Top 100 in the Album Jukebox?",
    answer: (
      <p>
        On the Play page, the Album Jukebox can draw from <strong>My Library</strong>,{" "}
        <strong>1001 Albums</strong>, or <strong>Rough Trade Top 100</strong>: 700 records from
        seven yearly editions, 2020 to 2026. Filter by year and genre, exclude albums you have
        already played, and use the progress button to see your checklist and tick records off by
        hand.
      </p>
    ),
  },
  {
    id: "jukebox-lucky-dip",
    category: "General & Appearance",
    question: "How do Lucky Dip and Re-roll work, and what are Flat and Arcade views?",
    answer: (
      <>
        <p>
          On the Play page, <strong>Lucky Dip</strong> picks a whole album for you to listen to. You
          get up to <strong>three</strong> rolls: <em>Re-roll</em> shows how many are left, and
          after the third you stick with your pick. <em>Open in Spotify</em> starts it, and{" "}
          <em>Mark Played</em> ticks it off.
        </p>
        <p>
          The button at the bottom of the Jukebox switches between the clean <strong>Flat</strong>{" "}
          view and the retro <strong>Arcade</strong> view. Both use the same filters and picks. In
          the Flat view, <em>Play on Spotify</em> starts playback on your active Spotify Connect
          device, and you can also generate a personal token in{" "}
          <em>Settings → General → Album Jukebox</em> for the companion{" "}
          <strong>Scrobbler Jukebox</strong> Android Auto APK, which tucks connection details behind
          a <em>Setup</em> button, includes an in-app <em>Help</em> guide, labels standard profiles
          as <em>(Album)</em> or <em>(Singles)</em>, lets you hide or unhide profiles, provides a
          tap-to-select Jukebox Customiser for sources such as Listening History, Time Capsule, Gig
          Prep, BBC 6 Music Finds, and Friends&apos; Recommendations with single count modes and
          queue order, and notifies you inside the phone app when a newer APK build is released on
          GitHub.
        </p>
      </>
    ),
  },
  {
    id: "entry-menu",
    category: "Library & Data Maintenance",
    question: "How do I delete, block or clear artwork for a single track, album or artist?",
    answer: (
      <p>
        In the <strong>Library</strong>, open the options menu on a row. In list view, tap{" "}
        <strong>Select</strong> first if you don&apos;t see it. Choose <em>Delete…</em> (asks you to
        confirm), <em>Block</em>, or <em>Clear Artwork</em>. The Blocking vs Deleting entry in this
        section explains which to pick.
      </p>
    ),
  },
  {
    id: "share-card",
    category: "Friends & Social",
    question: "How do I share an image card of my top music?",
    answer: (
      <p>
        In the <strong>Library</strong>, click <strong>Share</strong> to make an image card of your
        top items, ready to download or send. Choose a 2×2, 2×3, 3×2 or 3×3 layout, and optionally
        stamp stats such as total listening time onto the card.
      </p>
    ),
  },
  {
    id: "sync-delay",
    category: "Sync & Scrobbles",
    question: "Why is there a delay before my song appears?",
    answer: (
      <>
        <p>
          By default, the app uses <strong>Background Polling</strong>, which checks Spotify once
          every 5 minutes for newly finished songs. This prevents hitting Spotify's strict API rate
          limits.
        </p>
        <p>
          If you have <strong>Spotify Premium</strong> and want songs to log immediately while
          listening, you can enable <em>Real-time Scrobbling</em> in{" "}
          <strong>Settings → Scrobble</strong>. This checks current playback every 5 minutes and
          logs tracks as soon as they reach your completion threshold (e.g. 50%).
        </p>
      </>
    ),
  },
  {
    id: "spotify-heart-likes",
    category: "Sync & Scrobbles",
    question: "How does liking tracks and albums to Spotify work?",
    answer: (
      <>
        <p>
          You can tap the heart icon next to any track or album in your Library, recent scrobbles,
          or Album Jukebox pick. Tapping an outline heart instantly saves the song to your Spotify{" "}
          <em>Liked Songs</em> or the album to your Spotify <em>Saved Albums</em>. Tapping a filled
          red heart removes it.
        </p>
        <p>
          <strong>Why do I see a reconnect prompt?</strong> Saving songs to Spotify requires the{" "}
          <code>user-library-modify</code> permission scope. If you connected before this feature
          was added, click <em>Reconnect Spotify</em> in <strong>Settings → Scrobble</strong> to
          grant this new permission.
        </p>
        <p>
          <strong>Can I like BBC Sounds or YouTube tracks?</strong> No, songs scrobbled from
          external radio or video services cannot be saved directly to Spotify; clicking their heart
          will display a reminder that liking is only supported for music played through Spotify.
        </p>
      </>
    ),
  },
  {
    id: "jukebox-1001-albums",
    category: "General & Appearance",
    question: "How does the 1001 Albums generator in the Jukebox work?",
    answer: (
      <>
        <p>
          The Album Jukebox features a <strong>1001 Albums</strong> mode that pulls from the
          acclaimed <em>1001 Albums You Must Hear Before You Die</em> list. You can roll random
          records across all eras or filter down by decade and 10 unified parent genres (Rock, Pop,
          Electronic, Soul, Jazz, Punk, Hip Hop, Folk, Metal, Funk).
        </p>
        <p>
          <strong>What counts as played?</strong> To ensure casual single-track shuffle plays don't
          accidentally credit an entire album, the app requires you to have scrobbled at least{" "}
          <strong>70% of the distinct tracks</strong> on that album. When you open a 1001 pick in
          Spotify, the app also presents a quick confirmation prompt on your next visit asking if
          you listened to the full album. You can also view your overall progress and manually check
          off records anytime by clicking the progress button in the Jukebox header.
        </p>
      </>
    ),
  },
  {
    id: "theme-accent-color",
    category: "General & Appearance",
    question: "Can I customise the site theme and accent colour?",
    answer: (
      <p>
        <strong>Yes!</strong> In <strong>Settings → General</strong>, you can switch between Light,
        Dark, or System theme modes. You can also customise the site's accent colour across buttons,
        active nav tabs, charts, and activity heatmaps using 8 curated song-title presets:{" "}
        <em>Blue Monday</em>, <em>Green Eyes</em>, <em>Red Red Wine</em>, <em>Purple Rain</em>,{" "}
        <em>Fool's Gold</em>, <em>Paint It Black</em>, <em>Pretty in Pink</em>, or{" "}
        <em>Orange Crush</em>.
      </p>
    ),
  },
  {
    id: "skins-visual-themes",
    category: "General & Appearance",
    question: "What are visual skins, and which skins are available?",
    answer: (
      <>
        <p>
          In <strong>Settings → General</strong>, the <strong>Skin</strong> selector allows you to
          choose between three distinct visual experiences: <em>Classic</em> (the crisp, utility
          dashboard), <em>Sleeve</em> (an editorial, vinyl-inspired theme with Young Serif
          typography and dedicated navigation), and <em>Timeline</em> (a calm, data-first vertical
          rail of plays with quiet gaps, hourly charts, and high-contrast source markers in light
          and dark themes). Timeline is the default for new accounts. People who already had an
          account keep the skin they already have, and can switch at any time.
        </p>
        <p>
          When using the Sleeve skin, you can turn on <strong>Match the album sleeve</strong> to let
          the background atmosphere dynamically tint to match the dominant colours of whatever album
          is currently playing.
        </p>
      </>
    ),
  },
  {
    id: "timeline-skin-guide",
    category: "General & Appearance",
    question: "What do the markers and quiet gaps on the Today page mean?",
    answer: (
      <>
        <p>
          In the Timeline skin, Today is a vertical rail of your plays. Each play has a small marker
          showing where it came from, such as Spotify, Apple Music, BBC Sounds, YouTube or a gig
          from Setlist.fm. When nothing played for an hour or more, a dashed{" "}
          <strong>quiet gap</strong> shows how long the pause was. The chart above the rail shows
          your plays hour by hour.
        </p>
        <p>
          In the <strong>Library</strong>, the <em>List</em> and <em>Grid</em> buttons switch how
          artists, albums and tracks are shown. Grid shows covers, and List shows a row for each
          with a bar for its play count.
        </p>
      </>
    ),
  },
  {
    id: "account-menu-shortcuts",
    category: "General & Appearance",
    question: "Where do I find my profile, friends list, or sign-out option?",
    answer: (
      <p>
        Click the <strong>Profile icon</strong> on the far right of the top navigation bar. An
        accessible dropdown menu will appear with quick links to your <strong>Profile</strong>,{" "}
        <strong>Friends</strong> (following & community leaderboards), <strong>Settings</strong>,{" "}
        <strong>Connect</strong>, and an immediate <strong>Sign out</strong> option.
      </p>
    ),
  },
  {
    id: "whats-new-updates",
    category: "General & Appearance",
    question: "Where can I see what has changed in the latest update?",
    answer: (
      <p>
        At the bottom of every page, click the <strong>vX.X.X • What's new</strong> link in the
        footer. This opens a pop-up dialog highlighting the newest features and fixes in the current
        version, with a button to view the full changelog history anytime.
      </p>
    ),
  },
  {
    id: "sign-out-cache",
    category: "General & Appearance",
    question: "How do I sign out, and does it clear my browser cache?",
    answer: (
      <p>
        You can sign out anytime using the <strong>Sign out</strong> button on your Profile page or
        from the Spotify connection card on the <strong>Connect</strong> page. Signing out removes
        your local session tokens and automatically purges all offline application cache storage
        from your browser.
      </p>
    ),
  },
  {
    id: "sync-closed-browser",
    category: "Sync & Scrobbles",
    question: "Does the app keep scrobbling if I close the browser?",
    answer: (
      <p>
        <strong>Yes!</strong> Your listening is scrobbled by our background server independently of
        your browser. Once you connect your Spotify account, you can close the browser or shut down
        your computer, and all your plays will continue logging automatically.
      </p>
    ),
  },
  {
    id: "remaster-tags",
    category: "Sync & Scrobbles",
    question: 'Why are songs with "(Remastered)" or "[Live]" grouped separately?',
    answer: (
      <p>
        Streaming services often append labels like <em>"(2011 Remaster)"</em> or{" "}
        <em>"- Live at Wembley"</em> to track titles. If you want these merged into clean song names
        for cleaner analytics and charts, turn on <strong>"Strip remaster tags"</strong> in{" "}
        <strong>Settings → Scrobble</strong>.
      </p>
    ),
  },
  {
    id: "youtube-scrobbler",
    category: "Sync & Scrobbles",
    question: "Can I scrobble music concerts and live sessions from YouTube?",
    answer: (
      <p>
        <strong>Yes!</strong> Head to <strong>Settings → Scrobble</strong> and switch to the{" "}
        <strong>YouTube Concerts</strong> tab. You can follow channels like NPR Music (Tiny Desk),
        KEXP, or BBC Music, browse recent concert uploads or search within the channel, or paste any
        YouTube video URL directly. The app extracts the setlist, allows you to edit track names
        inline, and scrobbles them directly into your history.
      </p>
    ),
  },
  {
    id: "car-friends",
    category: "Friends & Social",
    question: "How do I scrobble music a friend played in the car or at a party?",
    answer: (
      <>
        <p>
          If you shared a car journey or hangout where someone else was connected to the aux or
          speaker:
        </p>
        <ol style={{ paddingLeft: "1.25rem", margin: "0.5rem 0" }}>
          <li>
            Go to <strong>Profile → Following</strong> and open your friend's profile.
          </li>
          <li>
            Click the <strong>Copy Scrobbles</strong> button at the top of their profile.
          </li>
          <li>
            Select the <strong>Start Time</strong> and <strong>End Time</strong> of the trip or
            hangout.
          </li>
          <li>
            Click <strong>Copy Scrobbles</strong>.
          </li>
        </ol>
        <p>The songs they listened to during that time window will be added to your own history.</p>
      </>
    ),
  },
  {
    id: "share-scrobbles",
    category: "Friends & Social",
    question: "Can I add the music I played to a friend's history?",
    answer: (
      <>
        <p>
          Yes. Open the profile of a friend where you both follow each other, click{" "}
          <strong>Share Scrobbles</strong>, choose the <strong>Start Time</strong> and{" "}
          <strong>End Time</strong>, and confirm.
        </p>
        <p>
          Your songs from that time window are added to their history, and they get a notification
          saying how many were added. Songs they already have are skipped, and your own history is
          not changed.
        </p>
      </>
    ),
  },
  {
    id: "share-scrobbles-undo",
    category: "Friends & Social",
    question: "Can I undo Share Scrobbles?",
    answer: (
      <p>
        <strong>Not yet.</strong> Once you confirm, the songs are added to your friend&apos;s
        history and it cannot be undone from your side. They aren&apos;t marked as coming from you,
        though your friend gets a notification saying how many were added. Check the start and end
        time before you confirm. Sharing the same period again does nothing, because songs they
        already have are skipped.
      </p>
    ),
  },
  {
    id: "car-duplicates",
    category: "Friends & Social",
    question: "Will copying a friend's scrobbles duplicate songs I already listened to?",
    answer: (
      <p>
        <strong>No.</strong> The app contains built-in deduplication. Any tracks you had already
        scrobbled during that time range are automatically detected and safely skipped.
      </p>
    ),
  },
  {
    id: "privacy-visibility",
    category: "Friends & Social",
    question: "Can other people see my listening history?",
    answer: (
      <>
        <p>
          Anyone who follows you can view your profile and listening reports, and following does not
          need your approval first. People who don&apos;t follow you can&apos;t see your listening.
          Furthermore, any artist, album, or track you have added to your{" "}
          <strong>Blocked Items</strong> is automatically hidden from everyone, including yourself,
          across all public reports and rankings.
        </p>
        <p>
          You get a notification when someone follows you. To see who follows you, open the{" "}
          <strong>Friends</strong> page from the Profile menu and look under <em>Followers</em>.
          Press <strong>Remove</strong> next to anyone you don&apos;t want following you. They are
          not told, they lose access straight away, and they can follow you again if they choose.
        </p>
      </>
    ),
  },
  {
    id: "bbc-playlists",
    category: "BBC Sounds & Radio",
    question: "Can I add BBC Sounds tracks directly to my Spotify playlists?",
    answer: (
      <p>
        <strong>Yes!</strong> When you extract an episode tracklist using the{" "}
        <em>Scope Creep Tools</em> in <strong>Settings → Scrobble</strong>, you have the option to
        either scrobble the tracks into your listening history, export them as a brand-new Spotify
        playlist, or append them to one of your existing Spotify playlists.
      </p>
    ),
  },
  {
    id: "bbc-followed-shows",
    category: "BBC Sounds & Radio",
    question: "What does 'Followed Shows' do in the radio tool?",
    answer: (
      <p>
        Instead of manually copying web links from the BBC Sounds website every time a new episode
        airs, you can "Follow" shows (like Gilles Peterson, Mary Anne Hobbs, or Essential Mix).
        Their latest episodes will automatically appear in a convenient dropdown inside the radio
        tool.
      </p>
    ),
  },
  {
    id: "live-radio-scrobbler",
    category: "BBC Sounds & Radio",
    question:
      "How do I scrobble Absolute Radio, BBC Radio 6 Music, BBC Radio 6 Music Indie Forever, or BBC Radio 1 Anthems?",
    answer: (
      <p>
        Open <strong>Settings → Scrobble</strong> and choose the <strong>Live Radio</strong> tab.
        Pick your station (defaulting to Absolute Radio 90s), choose a date and a UK time window
        (From and To), then click <strong>Fetch Tracklist</strong>. You can untick any songs you
        missed before scrobbling, and re-submitting the same window will never create duplicates.
      </p>
    ),
  },
  {
    id: "blocking-vs-deleting",
    category: "Library & Data Maintenance",
    question: "What's the difference between Blocking an artist and Deleting scrobbles?",
    answer: (
      <ul>
        <li>
          <strong>Blocking:</strong> Excludes an artist, album, or track from your charts, heatmaps,
          top lists, and reports. The underlying scrobble remains in the database so you can unblock
          it later in <em>Settings → Data</em> if you change your mind. Great for podcasts, white
          noise, or sleep tracks.
        </li>
        <li>
          <strong>Deleting:</strong> Permanently and irreversibly wipes the scrobbles from your
          database. Use <em>Settings → Danger Zone</em> when you need to erase an accidental import
          or bad date range.
        </li>
      </ul>
    ),
  },
  {
    id: "artwork-missing",
    category: "Library & Data Maintenance",
    question: "How do I fix missing album artwork?",
    answer: (
      <p>
        If some tracks in your library are missing artwork (common with older YouTube files or rare
        singles), go to <strong>Settings → Data</strong> and click{" "}
        <strong>"Backfill Missing Artwork"</strong>. The app will automatically search Apple Music
        and Deezer to fetch high-resolution covers. Songs from gigs you&apos;ve logged get their
        artwork automatically in the background, so you don&apos;t need to do anything for those.
      </p>
    ),
  },
  {
    id: "export-data",
    category: "Library & Data Maintenance",
    question: "Can I download all my listening data?",
    answer: (
      <p>
        <strong>Yes.</strong> You have full ownership of your data. Visit{" "}
        <strong>Settings → Data</strong> to download your entire scrobble history anytime as a
        spreadsheet-ready <code>CSV</code> file or raw <code>JSON</code>.
      </p>
    ),
  },
  {
    id: "visible-amounts-per-page",
    category: "Library & Data Maintenance",
    question: "Can I customise how many items appear on each page in the Library?",
    answer: (
      <p>
        <strong>Yes.</strong> At the bottom of any Library tab, you can quickly toggle between{" "}
        <strong>5, 10, 20, 50, 100, or 250</strong> visible items per page using the segmented bar.
        To customize your permanent defaults, visit <strong>Settings → Views</strong>. There you can
        choose your global default visible amount per page as well as distinct default amounts for{" "}
        <em>Scrobbles</em>, <em>Artists</em>, <em>Albums</em>, and <em>Tracks</em>.
      </p>
    ),
  },
  {
    id: "proportional-play-bars",
    category: "Library & Data Maintenance",
    question: "What do the coloured horizontal bars next to play counts mean?",
    answer: (
      <p>
        In both your <strong>Library</strong> (artists, albums, and tracks) and{" "}
        <strong>Reports</strong> top categories, play counts are styled with proportional horizontal
        bars tinted with your active theme accent color. The width reflects each item&apos;s
        relative play frequency compared to the top item on the current page or report, making it
        effortless to visualise relative popularity at a glance.
      </p>
    ),
  },
  {
    id: "mobile-push",
    category: "Mobile & Notifications",
    question: "How do I enable device push notifications on iPhone or Android?",
    answer: (
      <>
        <p>
          You can receive recap summaries, music recommendations from friends, and gig requests
          right on your device. Settings shows whether this device is enabled, and you can turn it
          off again there:
        </p>
        <ul>
          <li>
            <strong>iPhone / iPad (iOS):</strong> You must first add this app to your Home Screen.
            In Safari, tap the <strong>Share</strong> button, select{" "}
            <strong>Add to Home Screen</strong>, open the app from your home screen icon, and visit{" "}
            <em>Settings → Notifications</em> to enable push alerts.
          </li>
          <li>
            <strong>Android & Desktop:</strong> Visit <em>Settings → Notifications</em>, click{" "}
            <strong>Enable Device Notifications</strong>, and accept your browser's permission
            prompt.
          </li>
        </ul>
      </>
    ),
  },
  {
    id: "new-version-banner",
    category: "General & Appearance",
    question: "Why does a banner say a new version is available?",
    answer: (
      <>
        <p>
          The app checks every few minutes, and whenever you come back to it, whether a newer
          version has been released. If one has, a thin banner appears at the top of the page.
        </p>
        <ul>
          <li>
            <strong>Update now</strong> clears the app&apos;s saved offline copy and reloads, so you
            get the new version straight away. You stay signed in.
          </li>
          <li>
            <strong>Later</strong> hides the banner for now. It comes back at the next check if you
            haven&apos;t updated.
          </li>
        </ul>
        <p>The app never reloads on its own, so it won&apos;t interrupt what you&apos;re doing.</p>
      </>
    ),
  },
  {
    id: "setlists-scrobbling",
    category: "Set Lists & Gigs",
    question: "How does concert scrobbling from Setlist.fm work?",
    answer: (
      <>
        <p>
          When you log attendance for a concert under the <strong>Gigs</strong> tab, the app
          retrieves the artist's full setlist and checks for any support bands who played at that
          venue that evening.
        </p>
        <p>
          The songs are sequenced chronologically backwards through the evening (support acts first,
          headliner later) and stored in your primary listening history with source{" "}
          <code>setlistfm</code>. If you delete a gig from its setlist page, those concert scrobbles
          are removed too, and you can choose whether to remove the support acts logged that night.
        </p>
      </>
    ),
  },
  {
    id: "setlists-support-act",
    category: "Set Lists & Gigs",
    question: "A support act is labelled the wrong way round. How do I fix it?",
    answer: (
      <>
        <p>
          Open the act&apos;s gig, choose <strong>Edit details</strong>, tick <em>Support act</em>{" "}
          and save. The gig gets the Support act label and is linked to the other gig you logged at
          the same venue on the same night, which becomes the headliner. Its songs move to just
          before the headliner on your timeline.
        </p>
        <p>
          To undo it, untick the box and save. A gig that has support acts of its own can&apos;t be
          ticked as a support act until you remove those first.
        </p>
      </>
    ),
  },
  {
    id: "setlists-import-export",
    category: "Set Lists & Gigs",
    question: "Can I import past attended gigs from my Setlist.fm profile (or a friend's profile)?",
    answer: (
      <p>
        <strong>Yes!</strong> Click the <strong>Import / Export</strong> button in the Gigs tab,
        enter their Setlist.fm username or paste their full profile link (e.g.{" "}
        <code>crispylettuce</code> or <code>https://www.setlist.fm/user/crispylettuce</code>), and
        click Preview Gigs. You can review the full concert list and tick checkboxes for only the
        gigs you actually attended before importing, or use Select All / Deselect All. The app will
        import only the selected concerts while safely honoring Setlist.fm's daily rate limits. If a
        big import reaches the daily limit, it pauses and carries on automatically after midnight
        UTC; you&apos;ll get a notification when it&apos;s done.
      </p>
    ),
  },
  {
    id: "discover-gigs-sources",
    category: "Set Lists & Gigs",
    question: "Where do the gigs on the Discover tab come from, and how fresh are they?",
    answer: (
      <p>
        Discover combines upcoming UK events from <strong>Gigstamp</strong> (major arenas, academies
        and big touring rooms across 26 UK cities, including support acts) and{" "}
        <strong>Skiddle</strong> (local and grassroots UK venues and festivals). When both list the
        same show on the same night, Discover merges them into a single card. The app fetches
        updates in the background a few times a day and keeps a copy, so the tab opens instantly and
        a gig that was announced this morning may take a few hours to appear. Always check the date,
        time and price with the venue or ticket seller before you buy. Use <em>Tickets</em> or{" "}
        <em>Gigstamp</em> (or <em>View on Skiddle</em>) to open the listing. If you have already
        logged a gig (from Setlist.fm or by hand), Discover recognises it by artist name and date,
        even when the spelling differs slightly, and shows <strong>✓ Going</strong> instead of the
        Going button. This app is not affiliated with or endorsed by Skiddle or Gigstamp.
      </p>
    ),
  },
  {
    id: "discover-filters",
    category: "Set Lists & Gigs",
    question: "How do I use the filters on the Discover tab?",
    answer: (
      <>
        <p>
          At the top, choose <strong>My Artists</strong> (shows by artists you listen to, with an
          optional country), <strong>Local Radar</strong> (everything on within a number of miles of
          your home city, which you set in <em>Settings → General</em>), or{" "}
          <strong>National</strong> (upcoming UK shows across major touring cities — open the{" "}
          <em>UK cities</em> picker to tick as many cities as you like, such as Birmingham and
          Oxford, or leave them all unticked for the whole UK). Both Local Radar and National let
          you tick <em>Only gigs by my artists</em>, and the <em>When</em> chips narrow to Any time,
          This weekend, Next 7 days, or Next 30 days.
        </p>
        <p>
          Open the <strong>Filters</strong> button (top right) for <em>New this week only</em>{" "}
          (newly announced gigs), <em>Shortlist only (Interested)</em>, <em>Venue scale</em> (All,
          Major touring rooms only, or Grassroots venues only), and the <em>Within music</em>{" "}
          switches. Tribute acts, covers bands, open mic and jam nights, and classical concerts are
          hidden by default so the list stays focused on original live music — turn any switch on
          whenever you want to include them.
        </p>
        <p>
          Tap <em>I&apos;m interested</em> on a gig to put it on your shortlist. The Shortlist
          switch shows your starred gigs wherever they are (even if hidden by scale or music-type
          filters). <em>+ I&apos;m going</em> logs the gig.
        </p>
        <p>
          <strong>Artist criteria</strong> decides which artists count as yours: your top 50, 100 or
          200 most played, or those played at least a set number of times, over the last 3, 6, 12 or
          24 months or all time, with an option to include artists you have seen live. When you
          change the filters, <em>Save these as my default</em> appears so they are used next time.
          The <em>What do the labels mean?</em> button explains the badges on each gig.
        </p>
      </>
    ),
  },
  {
    id: "setlists-cover-band",
    category: "Set Lists & Gigs",
    question: "What does the Cover band or Tribute act tick box do?",
    answer: (
      <p>
        When you log a gig by hand or choose <em>Edit details</em>, tick{" "}
        <em>Cover band / Tribute act</em> if you saw a tribute rather than the real artist. The gig
        gets a <strong>Cover band</strong> tag on its page and in My Gigs, so it is clear in your
        history that it wasn&apos;t the original act. Untick it and save to remove the tag.
      </p>
    ),
  },
  {
    id: "discover-possible-match",
    category: "Set Lists & Gigs",
    question: "What does 'Check line-up' mean on a Discover gig?",
    answer: (
      <p>
        Some listings do not name their bands in a proper line-up, only in the event title (for
        example a local night with three bands). When one of your artists appears in that title, the
        gig is labelled <strong>Check line-up</strong> instead of <em>Your artist</em>, because the
        app cannot be sure it is the same act. Tribute nights are never matched, and very short
        artist names are ignored to avoid false matches. Open the event to check the line-up.
      </p>
    ),
  },
  {
    id: "setlists-festival-name",
    category: "Set Lists & Gigs",
    question: "Can I say which festival a gig was at?",
    answer: (
      <p>
        <strong>Yes.</strong> When you tick <em>This was a festival</em> on a gig, type its name in
        the <em>Festival name</em> box, such as Victorious Festival 2026. The name appears above the
        venue on the gig page, and in My Gigs and Songs Heard in place of the venue. Festivals are
        grouped without their year, so V Festival – 2009 and V Festival – 2008 count as one festival
        on a venue's page. Setlist.fm doesn&apos;t record festival names, so the app can&apos;t fill
        this in for you.
      </p>
    ),
  },
  {
    id: "setlists-furthest-gigs",
    category: "Set Lists & Gigs",
    question: "How far have I travelled to gigs?",
    answer: (
      <p>
        <strong>Set your home city.</strong> Go to <em>Settings → General</em> and enter the city
        you live in, such as Leeds, United Kingdom. The Gigs tab on Reports then shows your five
        furthest venues in kilometres, measured as the crow flies. A festival appears once, and
        tapping it shows every band you saw there. A venue the map doesn't know is placed at its
        city and marked approximate. Venues are looked up on OpenStreetMap in the background, a
        batch every couple of minutes, so a long history fills in by itself. Only you see these
        distances.
      </p>
    ),
  },
  {
    id: "setlists-download-profile",
    category: "Set Lists & Gigs",
    question: "I hit the Setlist.fm daily limit. How do I avoid fetching the same profile again?",
    answer: (
      <p>
        <strong>Download it once.</strong> After you preview a profile, tap{" "}
        <em>Download these gigs</em>. It saves every show on that profile, with its songs, to a
        file. Later, use <em>Import from file</em> with that file. Importing a downloaded file uses
        no Setlist.fm calls. Profile pages are also kept for a day, so previewing and importing the
        same profile doesn&apos;t fetch them twice.
      </p>
    ),
  },
  {
    id: "setlists-import-file",
    category: "Set Lists & Gigs",
    question: "Can I import gigs from a CSV or JSON file?",
    answer: (
      <p>
        <strong>Yes.</strong> In <strong>Import / Export</strong>, choose a .csv or .json file under{" "}
        <em>Import from a File</em>. It reads the same files the Export buttons create, so you can
        restore a backup or move gigs between accounts. JSON files bring their songs with them; CSV
        files look the songs up on Setlist.fm from each gig&apos;s link. Gigs you&apos;ve already
        logged are skipped, and any rows that can&apos;t be read are listed by line number.
      </p>
    ),
  },
  {
    id: "setlists-daily-limit",
    category: "Set Lists & Gigs",
    question: 'What does "daily Setlist.fm limit reached" mean?',
    answer: (
      <p>
        Setlist.fm allows the app around 1,400 requests a day, shared by everyone using it, and the
        count resets at midnight UTC. The app reuses what it has already downloaded, so normal use
        rarely gets close. If an import does reach the limit, it pauses and finishes itself after
        the reset. You can see or cancel a paused import in <strong>Import / Export</strong>.
      </p>
    ),
  },
  {
    id: "setlists-on-the-bill",
    category: "Set Lists & Gigs",
    question: "Can I see who else played at a gig, and log the support acts I saw?",
    answer: (
      <p>
        <strong>Yes.</strong> Open any gig and look under <em>My notes</em> for{" "}
        <strong>On the bill</strong>. It lists the other acts Setlist.fm has for that venue and
        night (up to 10), plus any you&apos;ve logged yourself. A tick means you&apos;ve already
        logged them; tap <em>+ I was there</em> to add one. Upcoming gigs usually have nobody listed
        until after the show.
      </p>
    ),
  },
  {
    id: "setlists-edit-gig",
    category: "Set Lists & Gigs",
    question: "I logged a gig with the wrong date or venue. Can I fix it?",
    answer: (
      <p>
        <strong>Yes.</strong> Open the gig and tap <em>Edit details</em>. You can change the artist,
        venue, city, country, date and tour. The songs you heard move to the corrected night, and
        support acts you logged with it move too. <em>Refresh from Setlist.fm</em> keeps your
        corrections and only updates the song list.
      </p>
    ),
  },
  {
    id: "setlists-went-with",
    category: "Set Lists & Gigs",
    question: "Can I add the friends I went to a gig with?",
    answer: (
      <p>
        <strong>Yes, if you follow them.</strong> On the gig&apos;s page, tap <em>+ Add people</em>{" "}
        under <em>Went with</em>. Each person gets a notification and a <em>Were you there?</em> box
        on their My Gigs. The gig is only added to their account if they choose{" "}
        <em>Add to my gigs</em>, and your notes are never shared. Anyone who already logged the show
        is simply linked.
      </p>
    ),
  },
  {
    id: "setlists-friends-gigs",
    category: "Set Lists & Gigs",
    question: "Can I see the gigs my friends have been to?",
    answer: (
      <p>
        <strong>Yes, if you follow them.</strong> Open their profile and tap <em>View Gigs</em> to
        browse their gigs, artists seen, songs heard and venues. It&apos;s read-only and their notes
        are never shown. If you were at one of their gigs too, open it and tap{" "}
        <em>+ I was there too</em> to add it to your own gigs, songs and support acts included.
      </p>
    ),
  },
  {
    id: "setlists-festivals",
    category: "Set Lists & Gigs",
    question: "How do I mark a gig as a festival?",
    answer: (
      <p>
        <strong>Tick the box.</strong> When you add a gig, or tap <em>Edit details</em> on an
        existing one, tick <em>This was a festival</em>. Festival gigs appear under a{" "}
        <em>Festivals</em> heading at the bottom of the <em>Venues</em> tab.
      </p>
    ),
  },
  {
    id: "setlists-gig-reports",
    category: "Set Lists & Gigs",
    question: "What do the gig reports show?",
    answer: (
      <p>
        <strong>The Gigs tab on Reports.</strong> It shows how many gigs you've been to per month
        and per year, with festivals counted separately. The <em>live gap</em> lists artists you
        play a lot on Spotify but have never seen live. The <em>gig bump</em> compares your average
        Spotify plays in the two weeks before and after each past gig. Gigs from the last two weeks
        are left out of the bump until their full window has passed.
      </p>
    ),
  },
  {
    id: "setlists-duplicates",
    category: "Set Lists & Gigs",
    question: "What happens if I log a gig I've already logged, or log one by mistake?",
    answer: (
      <p>
        You&apos;ll see a <strong>Gig already logged</strong> message asking if you&apos;re sure.
        Logging the same Setlist.fm show again just refreshes its songs; it never adds a second
        copy. To undo a mistake, tap <em>Undo</em> in the confirmation straight after logging, or
        use the small <em>Remove</em> link on the gig in My Gigs.
      </p>
    ),
  },
  {
    id: "setlists-view-songs",
    category: "Set Lists & Gigs",
    question: "Can I view the songs played at a gig, see encores, or copy the setlist?",
    answer: (
      <p>
        <strong>Yes!</strong> Tap any gig in <em>My Gigs</em> (or inside an expanded artist, song or
        venue) to open its setlist page. Songs are numbered in order and split into main sets and
        encores, with guest features, cover artist notes and tape intro tags. Tap{" "}
        <em>Copy setlist</em> to copy it as text, and <em>&larr; Back</em> to return to the list
        where you left it.
      </p>
    ),
  },
  {
    id: "setlists-gig-notes",
    category: "Set Lists & Gigs",
    question: "Can I add personal notes or memories to my gigs?",
    answer: (
      <p>
        <strong>Yes.</strong> Every attended gig supports personal diary notes. Open the gig from My
        Gigs and use the <em>My notes</em> box to write any personal memories (e.g. standing spots,
        who you attended with, favourite encore track). Your notes are securely saved in your
        database and displayed alongside the concert.
      </p>
    ),
  },
  {
    id: "setlists-future-gigs",
    category: "Set Lists & Gigs",
    question: "Can I track future gigs or concerts I'm planning to go to?",
    answer: (
      <p>
        <strong>Yes.</strong> Any concert with a future date automatically displays{" "}
        <strong>+ I&apos;m going</strong> instead of <em>✓ I was there</em>. In My Gigs, tap{" "}
        <strong>Upcoming</strong> under the heading to see shows on your horizon.
      </p>
    ),
  },
  {
    id: "setlists-stats-features",
    category: "Set Lists & Gigs",
    question: "How do the Artists Seen, Songs Heard, and Venues statistics work?",
    answer: (
      <>
        <p>The statistics tabs reflect every gig you have logged:</p>
        <ul>
          <li>
            <strong>Artists Seen:</strong> Ranked by times seen, then most recently seen. Uses
            tie-aware ranks (artists with the same count share a position) and proportional visual
            bars. Tap an artist to expand every gig you saw them at.
          </li>
          <li>
            <strong>Songs Heard:</strong> Counts live song plays. Use the sidebar to filter down to
            a single year or artist, and tap any song to see the exact concerts where you heard it.
          </li>
          <li>
            <strong>Venues:</strong> Ranks venues by distinct nights visited (even if support acts
            were saved with slight venue naming variations). Tap a venue to see all acts you watched
            there.
          </li>
        </ul>
      </>
    ),
  },
  {
    id: "setlists-refresh-latest",
    category: "Set Lists & Gigs",
    question: "Does 'Refresh from Setlist.fm' always get the newest tracklist?",
    answer: (
      <p>
        <strong>Yes.</strong> Clicking <em>Refresh from Setlist.fm</em> on any gig page always
        fetches the latest version directly from Setlist.fm, bypassing older cached copies so newly
        updated encore tracks or tape intros appear immediately.
      </p>
    ),
  },
  {
    id: "setlists-upcoming-missing",
    category: "Set Lists & Gigs",
    question: "What if an upcoming gig isn't appearing in search on Setlist.fm?",
    answer: (
      <p>
        Setlist.fm's general search API only indexes past concerts. To log an upcoming show, you can
        paste its direct Setlist.fm show/setlist link (e.g.{" "}
        <code>https://www.setlist.fm/show/...</code>) or 8-character setlist ID directly into the
        search bar, or tap <strong>+ Add Upcoming Show Manually</strong> in the Log a Gig tab to
        enter the artist, venue, city, and date.
      </p>
    ),
  },
];

export default function FaqSection() {
  const [searchQuery, setSearchQuery] = useState("");

  const trimmedQuery = searchQuery.trim().toLowerCase();
  const filteredFaqs = FAQ_DATA.filter((item) => {
    if (!trimmedQuery) return true;
    return (
      item.question.toLowerCase().includes(trimmedQuery) ||
      item.category.toLowerCase().includes(trimmedQuery)
    );
  });

  // Group by category
  const categories = Array.from(new Set(filteredFaqs.map((item) => item.category)));

  return (
    <section className="faq-section" aria-labelledby="faq-main-heading">
      <div className="faq-header">
        <h2 id="faq-main-heading">Frequently Asked Questions</h2>
        <p className="faq-subtitle">
          Quick answers to common questions about syncing, copying tracks, radio tools, and privacy.
        </p>

        <div className="faq-search-bar">
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search questions..."
            aria-label="Search FAQ questions"
            className="faq-search-input"
          />
          {searchQuery && (
            <button
              type="button"
              className="faq-search-clear"
              onClick={() => setSearchQuery("")}
              aria-label="Clear search"
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {filteredFaqs.length === 0 ? (
        <div className="faq-empty">
          <p>
            No questions matched your search. Try searching for "sync", "car", "radio", or "delete".
          </p>
        </div>
      ) : (
        <div className="faq-groups">
          {categories.map((category) => (
            <div key={category} className="faq-category-group">
              <h3 className="faq-category-title">{category}</h3>
              <div className="faq-items-list">
                {filteredFaqs
                  .filter((item) => item.category === category)
                  .map((item) => (
                    <details key={item.id} className="faq-item">
                      <summary className="faq-question">
                        <span>{item.question}</span>
                      </summary>
                      <div className="faq-answer">{item.answer}</div>
                    </details>
                  ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
