package uk.audioscrobbler.jukebox

import android.content.ContentResolver
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.support.v4.media.MediaBrowserCompat
import android.support.v4.media.MediaDescriptionCompat
import android.support.v4.media.MediaMetadataCompat
import android.support.v4.media.session.MediaSessionCompat
import android.support.v4.media.session.PlaybackStateCompat
import androidx.media.MediaBrowserServiceCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class JukeboxMediaService : MediaBrowserServiceCompat() {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var prefs: SecurePreferences
    private lateinit var apiClient: JukeboxApiClient
    private lateinit var mediaSession: MediaSessionCompat

    @Volatile
    private var cachedMenu: CarMenuResult? = null
    @Volatile
    private var cachedAtMs: Long = 0L
    @Volatile
    private var lastRollRequest: RollRequest = RollRequest(source = "library", mode = "any")

    override fun onCreate() {
        super.onCreate()
        prefs = SecurePreferences(applicationContext)
        apiClient = JukeboxApiClient()

        mediaSession = MediaSessionCompat(this, "ScrobblerJukeboxSession").apply {
            setCallback(SessionCallback())
            setPlaybackState(
                PlaybackStateCompat.Builder()
                    .setActions(
                        PlaybackStateCompat.ACTION_PLAY or
                            PlaybackStateCompat.ACTION_PLAY_FROM_MEDIA_ID or
                            PlaybackStateCompat.ACTION_PLAY_FROM_SEARCH or
                            PlaybackStateCompat.ACTION_SKIP_TO_NEXT
                    )
                    .setState(PlaybackStateCompat.STATE_NONE, 0L, 1f)
                    .build()
            )
            isActive = true
        }
        sessionToken = mediaSession.sessionToken
    }

    override fun onDestroy() {
        mediaSession.release()
        serviceScope.cancel()
        super.onDestroy()
    }

    override fun onGetRoot(
        clientPackageName: String,
        clientUid: Int,
        rootHints: Bundle?
    ): BrowserRoot? {
        if (!MediaCallerValidator.isAllowedCaller(applicationContext, clientPackageName, clientUid)) {
            return null
        }
        val extras = Bundle().apply {
            putBoolean(CONTENT_STYLE_SUPPORTED, true)
            putInt(CONTENT_STYLE_BROWSABLE_HINT, JukeboxMenuTree.browsableStyleForParent(JukeboxMenuTree.ROOT_ID).hintValue)
            putInt(CONTENT_STYLE_PLAYABLE_HINT, MenuContentStyle.GRID.hintValue)
        }
        return BrowserRoot(JukeboxMenuTree.ROOT_ID, extras)
    }

    override fun onLoadChildren(
        parentId: String,
        result: Result<MutableList<MediaBrowserCompat.MediaItem>>
    ) {
        val config = prefs.loadConfig()
        val customPresets = prefs.loadCustomPresets()
        val standardPresets = prefs.loadStandardPresets()
        val needsRemoteRefresh =
            config.isConfigured() &&
                (
                    parentId == JukeboxMenuTree.TAB_CUSTOM_ID ||
                        parentId == JukeboxMenuTree.TAB_SPIN_ID ||
                        parentId == JukeboxMenuTree.TAB_FORGOTTEN_ID
                    ) &&
                (cachedMenu == null || System.currentTimeMillis() - cachedAtMs > CACHE_TTL_MS)

        if (!needsRemoteRefresh) {
            result.sendResult(buildMediaItems(parentId, config.isConfigured(), cachedMenu, customPresets, standardPresets))
            return
        }

        result.detach()
        serviceScope.launch {
            val freshMenu = withContext(Dispatchers.IO) {
                try {
                    apiClient.fetchCarMenu(config)
                } catch (_: Exception) {
                    cachedMenu
                }
            }
            if (freshMenu != null) {
                cachedMenu = freshMenu
                cachedAtMs = System.currentTimeMillis()
            }
            result.sendResult(buildMediaItems(parentId, config.isConfigured(), cachedMenu, customPresets, standardPresets))
        }
    }

    private fun buildMediaItems(
        parentId: String,
        isConfigured: Boolean,
        carMenu: CarMenuResult?,
        customPresets: List<CustomPreset>,
        standardPresets: List<CustomPreset>,
    ): MutableList<MediaBrowserCompat.MediaItem> {
        return JukeboxMenuTree.getChildren(parentId, isConfigured, carMenu, customPresets, standardPresets)
            .map { entry -> toMediaItem(parentId, entry) }
            .toMutableList()
    }

    private fun toMediaItem(parentId: String, entry: MenuEntry): MediaBrowserCompat.MediaItem {
        val iconRes = when (entry.icon) {
            MenuIconKind.DISC -> R.drawable.ic_disc
            MenuIconKind.DECADE -> R.drawable.ic_decade
            MenuIconKind.FORGOTTEN -> R.drawable.ic_forgotten
            MenuIconKind.DAILY -> R.drawable.ic_daily
            MenuIconKind.SONG -> R.drawable.ic_song
            MenuIconKind.ITEM_DISC -> R.drawable.ic_item_disc
            MenuIconKind.ITEM_DECADE -> R.drawable.ic_item_decade
            MenuIconKind.ITEM_FORGOTTEN -> R.drawable.ic_item_forgotten
            MenuIconKind.ITEM_DAILY -> R.drawable.ic_item_daily
            MenuIconKind.ITEM_SONG -> R.drawable.ic_item_song
            MenuIconKind.ITEM_GIG -> R.drawable.ic_item_gig
            MenuIconKind.ITEM_GIG_NEXT -> R.drawable.ic_item_gig_next
            MenuIconKind.ITEM_RADIO -> R.drawable.ic_item_radio
            MenuIconKind.ITEM_FRIENDS -> R.drawable.ic_item_friends
        }
        val iconUri = Uri.Builder()
            .scheme(ContentResolver.SCHEME_ANDROID_RESOURCE)
            .authority(packageName)
            .appendPath("drawable")
            .appendPath(resources.getResourceEntryName(iconRes))
            .build()

        val itemExtras = Bundle().apply {
            if (entry.browsable) {
                putInt(
                    CONTENT_STYLE_BROWSABLE_HINT,
                    JukeboxMenuTree.browsableStyleForParent(entry.mediaId).hintValue,
                )
                putInt(
                    CONTENT_STYLE_PLAYABLE_HINT,
                    JukeboxMenuTree.playableStyleForParent(entry.mediaId).hintValue,
                )
            } else {
                putInt(
                    CONTENT_STYLE_SINGLE_ITEM_HINT,
                    JukeboxMenuTree.playableStyleForParent(parentId).hintValue,
                )
            }
        }

        val desc = MediaDescriptionCompat.Builder()
            .setMediaId(entry.mediaId)
            .setTitle(entry.title)
            .setSubtitle(entry.subtitle)
            .setIconUri(iconUri)
            .setExtras(itemExtras)
            .build()

        val flags = if (entry.browsable) {
            MediaBrowserCompat.MediaItem.FLAG_BROWSABLE
        } else {
            MediaBrowserCompat.MediaItem.FLAG_PLAYABLE
        }
        return MediaBrowserCompat.MediaItem(desc, flags)
    }

    private fun openSpotifyCustomAction(): PlaybackStateCompat.CustomAction {
        return PlaybackStateCompat.CustomAction.Builder(
            ACTION_OPEN_SPOTIFY,
            "Open Spotify",
            R.drawable.ic_open_spotify,
        ).build()
    }

    private fun triggerRoll(rollRequest: RollRequest) {
        lastRollRequest = rollRequest
        val config = prefs.loadConfig()
        if (!config.isConfigured()) {
            setErrorState(
                PlaybackStateCompat.ERROR_CODE_AUTHENTICATION_EXPIRED,
                "Open Scrobbler Jukebox on your phone and tap Setup to save your URL and token."
            )
            return
        }

        mediaSession.setMetadata(
            MediaMetadataCompat.Builder()
                .putString(MediaMetadataCompat.METADATA_KEY_TITLE, "Spinning Jukebox…")
                .putString(MediaMetadataCompat.METADATA_KEY_ARTIST, "Audio Scrobbler")
                .build()
        )
        mediaSession.setPlaybackState(
            PlaybackStateCompat.Builder()
                .setActions(
                    PlaybackStateCompat.ACTION_PLAY or
                        PlaybackStateCompat.ACTION_SKIP_TO_NEXT
                )
                .setState(PlaybackStateCompat.STATE_BUFFERING, 0L, 1f)
                .build()
        )

        serviceScope.launch {
            try {
                val res = withContext(Dispatchers.IO) {
                    apiClient.rollAndPlay(config, rollRequest)
                }
                val metaBuilder = MediaMetadataCompat.Builder()
                    .putString(MediaMetadataCompat.METADATA_KEY_TITLE, res.title)
                    .putString(MediaMetadataCompat.METADATA_KEY_ARTIST, res.artist)
                    .putString(MediaMetadataCompat.METADATA_KEY_ALBUM, res.album ?: res.title)
                    .putString(MediaMetadataCompat.METADATA_KEY_DISPLAY_DESCRIPTION, "Tap Open Spotify · Next to re-roll")
                if (!res.artworkUrl.isNullOrBlank()) {
                    metaBuilder.putString(MediaMetadataCompat.METADATA_KEY_ALBUM_ART_URI, res.artworkUrl)
                    metaBuilder.putString(MediaMetadataCompat.METADATA_KEY_ART_URI, res.artworkUrl)
                }
                mediaSession.setMetadata(metaBuilder.build())
                mediaSession.setPlaybackState(
                    PlaybackStateCompat.Builder()
                        .setActions(
                            PlaybackStateCompat.ACTION_PLAY or
                                PlaybackStateCompat.ACTION_SKIP_TO_NEXT
                        )
                        .addCustomAction(openSpotifyCustomAction())
                        .setState(PlaybackStateCompat.STATE_PAUSED, 0L, 1f)
                        .build()
                )
            } catch (exc: JukeboxApiException) {
                val errorCode = if (exc.statusCode == 401) {
                    PlaybackStateCompat.ERROR_CODE_AUTHENTICATION_EXPIRED
                } else {
                    PlaybackStateCompat.ERROR_CODE_APP_ERROR
                }
                setErrorState(errorCode, exc.message)
            } catch (exc: Exception) {
                setErrorState(
                    PlaybackStateCompat.ERROR_CODE_APP_ERROR,
                    exc.message ?: "Failed to trigger Jukebox playback."
                )
            }
        }
    }

    private fun setErrorState(errorCode: Int, message: String) {
        mediaSession.setPlaybackState(
            PlaybackStateCompat.Builder()
                .setActions(
                    PlaybackStateCompat.ACTION_PLAY or
                        PlaybackStateCompat.ACTION_PLAY_FROM_MEDIA_ID or
                        PlaybackStateCompat.ACTION_SKIP_TO_NEXT
                )
                .setState(PlaybackStateCompat.STATE_ERROR, 0L, 1f)
                .setErrorMessage(errorCode, message)
                .build()
        )
    }

    private inner class SessionCallback : MediaSessionCompat.Callback() {
        override fun onPlay() {
            triggerRoll(lastRollRequest)
        }

        override fun onSkipToNext() {
            triggerRoll(lastRollRequest)
        }

        override fun onPlayFromMediaId(mediaId: String?, extras: Bundle?) {
            val id = mediaId ?: return
            if (id == JukeboxMenuTree.SETUP_REQUIRED_ID) {
                setErrorState(
                    PlaybackStateCompat.ERROR_CODE_AUTHENTICATION_EXPIRED,
                    "Open Scrobbler Jukebox on your phone and tap Setup to save your URL and token."
                )
                return
            }
            if (id == JukeboxMenuTree.CUSTOM_EMPTY_ID) {
                setErrorState(
                    PlaybackStateCompat.ERROR_CODE_APP_ERROR,
                    "Open Scrobbler Jukebox on your phone and tap + New to create a custom jukebox."
                )
                return
            }
            if (id == JukeboxMenuTree.STANDARD_EMPTY_ID) {
                setErrorState(
                    PlaybackStateCompat.ERROR_CODE_APP_ERROR,
                    "Open Scrobbler Jukebox on your phone to restore standard profiles."
                )
                return
            }
            val customPresets = prefs.loadCustomPresets()
            val standardPresets = prefs.loadStandardPresets()
            val request = JukeboxMenuTree.resolveMediaId(id, cachedMenu, customPresets, standardPresets)
            if (request == null) {
                setErrorState(PlaybackStateCompat.ERROR_CODE_APP_ERROR, "Selected item is no longer available.")
                return
            }
            triggerRoll(request)
        }

        override fun onPlayFromSearch(query: String?, extras: Bundle?) {
            val customPresets = prefs.loadCustomPresets()
            val standardPresets = prefs.loadStandardPresets()
            triggerRoll(JukeboxMenuTree.resolveVoiceQuery(query, customPresets, standardPresets))
        }

        override fun onCustomAction(action: String?, extras: Bundle?) {
            if (action == ACTION_OPEN_SPOTIFY) {
                try {
                    val launchIntent = packageManager.getLaunchIntentForPackage(SPOTIFY_PACKAGE)
                        ?.apply { addFlags(Intent.FLAG_ACTIVITY_NEW_TASK) }
                    if (launchIntent != null) {
                        startActivity(launchIntent)
                    }
                } catch (_: Exception) {
                    // Android Auto may restrict background activity launches while driving;
                    // Spotify's bottom-bar mini-player remains one tap away.
                }
            }
        }
    }

    companion object {
        private const val CACHE_TTL_MS = 2 * 60 * 1000L
        private const val ACTION_OPEN_SPOTIFY = "uk.audioscrobbler.jukebox.ACTION_OPEN_SPOTIFY"
        private const val SPOTIFY_PACKAGE = "com.spotify.music"
        private const val CONTENT_STYLE_SUPPORTED = "android.media.browse.CONTENT_STYLE_SUPPORTED"
        private const val CONTENT_STYLE_BROWSABLE_HINT = "android.media.browse.CONTENT_STYLE_BROWSABLE_HINT"
        private const val CONTENT_STYLE_PLAYABLE_HINT = "android.media.browse.CONTENT_STYLE_PLAYABLE_HINT"
        private const val CONTENT_STYLE_SINGLE_ITEM_HINT = "android.media.browse.CONTENT_STYLE_SINGLE_ITEM_HINT"
    }
}
