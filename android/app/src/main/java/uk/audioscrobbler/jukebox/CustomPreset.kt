package uk.audioscrobbler.jukebox

import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

data class CustomPreset(
    val id: String = UUID.randomUUID().toString(),
    val title: String,
    val mediaType: String = MEDIA_ALBUMS,
    val source: String = "library",
    val mode: String = "any",
    val queueOrder: String = ORDER_RANDOM,
    val decades: List<Int> = emptyList(),
    val years: List<Int> = emptyList(),
    val genres: List<String> = emptyList(),
    val hidden: Boolean = false,
) {
    fun toRollRequest(): RollRequest {
        val effectiveMode = if (source == "daily") "any" else mode
        val effectiveOrder = if (mediaType == MEDIA_SINGLES && source != "daily") queueOrder else ORDER_RANDOM
        val effectiveYears = if (source == "rough_trade") years.sorted() else emptyList()
        return RollRequest(
            source = source,
            mode = effectiveMode,
            queueOrder = effectiveOrder,
            decades = decades.sorted(),
            years = effectiveYears,
            genres = genres,
        )
    }

    fun summaryLabel(): String {
        val parts = mutableListOf<String>()
        parts.add(if (mediaType == MEDIA_SINGLES) "Singles" else "Albums")
        parts.add(sourceLabel(source))
        if (source != "daily" && mode != "any") {
            parts.add(modeLabel(mode))
        }
        if (mediaType == MEDIA_SINGLES && source != "daily" && queueOrder != ORDER_RANDOM) {
            parts.add(queueOrderLabel(queueOrder))
        }
        if (source == "rough_trade" && years.isNotEmpty()) {
            parts.add(years.sortedDescending().joinToString(", "))
        } else if (decades.isNotEmpty()) {
            parts.add(decades.sortedDescending().joinToString(", ") { "${it}s" })
        }
        if (genres.isNotEmpty()) {
            parts.add(genres.joinToString(", "))
        }
        return parts.joinToString(" · ")
    }

    fun toJson(): JSONObject {
        return JSONObject().apply {
            put("id", id)
            put("title", title)
            put("mediaType", mediaType)
            put("source", source)
            put("mode", mode)
            put("queueOrder", queueOrder)
            put("decades", JSONArray(decades.sorted()))
            if (years.isNotEmpty()) {
                put("years", JSONArray(years.sorted()))
            }
            put("genres", JSONArray(genres))
            put("hidden", hidden)
        }
    }

    companion object {
        const val MEDIA_ALBUMS = "albums"
        const val MEDIA_SINGLES = "singles"
        const val ORDER_RANDOM = "random"

        val AVAILABLE_DECADES = listOf(2020, 2010, 2000, 1990, 1980, 1970, 1960, 1950)
        val AVAILABLE_DECADES_1001 = listOf(2000, 1990, 1980, 1970, 1960, 1950)
        val AVAILABLE_DECADES_ROUGH_TRADE = listOf(2020)
        val AVAILABLE_YEARS_ROUGH_TRADE = listOf(2026, 2025, 2024, 2023, 2022, 2021, 2020)

        fun decadesForSource(source: String): List<Int> = when (source) {
            "1001" -> AVAILABLE_DECADES_1001
            "rough_trade" -> AVAILABLE_DECADES_ROUGH_TRADE
            else -> AVAILABLE_DECADES
        }

        fun yearsForSource(source: String): List<Int> =
            if (source == "rough_trade") AVAILABLE_YEARS_ROUGH_TRADE else emptyList()

        val AVAILABLE_GENRES = listOf(
            "Rock",
            "Pop",
            "Electronic",
            "Soul",
            "Jazz",
            "Punk",
            "Hip Hop",
            "Folk",
            "Metal",
            "Funk",
        )

        val ALBUM_SOURCES = listOf(
            "library" to "My Library",
            "1001" to "1001 Albums",
            "rough_trade" to "Rough Trade",
        )

        val SINGLE_SOURCES = listOf(
            "song" to "Liked Songs",
            "history" to "Listening History",
            "forgotten" to "Forgotten Favourites",
            "on_this_day" to "Time Capsule",
            "gig_prep" to "Gig Prep All",
            "gig_prep_next" to "Gig Prep Next",
            "bbc_6music" to "BBC 6 Music Finds",
            "friends_recs" to "Friends' Recommendations",
        )

        val ALBUM_MODES = listOf(
            "any" to "Any",
            "unplayed" to "Unplayed",
            "least" to "Least Played",
            "most" to "Most Played",
        )

        val SINGLE_MODES = listOf(
            "any" to "Any",
            "heavy" to "Heavy Rotation",
            "hidden_gems" to "One-Hit Wonders",
            "recent" to "Recent Obsessions",
            "unplayed" to "Unplayed",
            "least" to "Least Played",
        )

        fun modesFor(mediaType: String, source: String): List<Pair<String, String>> {
            if (source == "daily") return emptyList()
            if (mediaType != MEDIA_SINGLES) return ALBUM_MODES
            return when (source) {
                "history", "on_this_day" -> SINGLE_MODES.filter { it.first != "unplayed" }
                "forgotten" -> SINGLE_MODES.filter { it.first != "unplayed" && it.first != "recent" }
                else -> SINGLE_MODES
            }
        }

        val QUEUE_ORDERS = listOf(
            "random" to "Random",
            "most_played" to "Most Played First",
            "least_played" to "Least Played First",
            "newest" to "Newest First",
        )

        private val ALL_ALBUM_SOURCE_KEYS = setOf("library", "1001", "rough_trade", "daily")
        private val ALL_SINGLE_SOURCE_KEYS = setOf(
            "song",
            "history",
            "forgotten",
            "on_this_day",
            "gig_prep",
            "gig_prep_next",
            "bbc_6music",
            "friends_recs",
        )
        private val ALL_ALBUM_MODE_KEYS = setOf("any", "unplayed", "least", "most")
        private val ALL_SINGLE_MODE_KEYS = setOf("any", "heavy", "most", "hidden_gems", "recent", "unplayed", "least")
        private val ALL_QUEUE_ORDER_KEYS = setOf("random", "most_played", "least_played", "newest")

        fun sourceLabel(source: String): String = when (source) {
            "library" -> "My Library"
            "1001" -> "1001 Albums"
            "rough_trade" -> "Rough Trade"
            "song" -> "Liked Songs"
            "history" -> "Listening History"
            "forgotten" -> "Forgotten Favourites"
            "on_this_day" -> "Time Capsule"
            "gig_prep" -> "Gig Prep All"
            "gig_prep_next" -> "Gig Prep Next"
            "bbc_6music" -> "BBC 6 Music Finds"
            "friends_recs" -> "Friends' Recommendations"
            "daily" -> "Today's Daily Pick"
            else -> source
        }

        fun modeLabel(mode: String): String = when (mode) {
            "unplayed" -> "Unplayed"
            "least" -> "Least Played"
            "most" -> "Most Played"
            "heavy" -> "Heavy Rotation"
            "hidden_gems" -> "One-Hit Wonders"
            "recent" -> "Recent Obsessions"
            else -> "Any"
        }

        fun queueOrderLabel(order: String): String = when (order) {
            "most_played" -> "Most Played First"
            "least_played" -> "Least Played First"
            "newest" -> "Newest First"
            else -> "Random"
        }

        fun defaultStandardPresets(): List<CustomPreset> = listOf(
            CustomPreset(
                id = "std_library_any",
                title = "Spin Library (Any) - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "history",
                mode = "any",
            ),
            CustomPreset(
                id = "std_library_unplayed",
                title = "Library: Unplayed - (Album)",
                mediaType = MEDIA_ALBUMS,
                source = "library",
                mode = "unplayed",
            ),
            CustomPreset(
                id = "std_library_least",
                title = "Library: Least Played - (Album)",
                mediaType = MEDIA_ALBUMS,
                source = "library",
                mode = "least",
            ),
            CustomPreset(
                id = "std_1001_any",
                title = "1001 Albums (Any) - (Album)",
                mediaType = MEDIA_ALBUMS,
                source = "1001",
                mode = "any",
            ),
            CustomPreset(
                id = "std_1001_unplayed",
                title = "1001 Albums (Unplayed) - (Album)",
                mediaType = MEDIA_ALBUMS,
                source = "1001",
                mode = "unplayed",
            ),
            CustomPreset(
                id = "std_rough_trade_any",
                title = "Rough Trade Top 100 - (Album)",
                mediaType = MEDIA_ALBUMS,
                source = "rough_trade",
                mode = "any",
            ),
            CustomPreset(
                id = "std_song_any",
                title = "Random Liked Song - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "song",
                mode = "any",
            ),
            CustomPreset(
                id = "std_forgotten_any",
                title = "Forgotten Favourite - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "forgotten",
                mode = "any",
            ),
            CustomPreset(
                id = "std_daily_any",
                title = "Today's Daily Pick - (Album)",
                mediaType = MEDIA_ALBUMS,
                source = "daily",
                mode = "any",
            ),
            CustomPreset(
                id = "std_heavy_rotation",
                title = "Heavy Rotation - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "history",
                mode = "heavy",
            ),
            CustomPreset(
                id = "std_one_hit_wonders",
                title = "One-Hit Wonders - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "history",
                mode = "hidden_gems",
            ),
            CustomPreset(
                id = "std_recent_obsessions",
                title = "Recent Obsessions - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "history",
                mode = "recent",
            ),
            CustomPreset(
                id = "std_time_capsule",
                title = "Time Capsule - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "on_this_day",
                mode = "any",
            ),
            CustomPreset(
                id = "std_gig_prep",
                title = "Gig Prep All - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "gig_prep",
                mode = "any",
            ),
            CustomPreset(
                id = "std_gig_prep_next",
                title = "Gig Prep Next - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "gig_prep_next",
                mode = "any",
            ),
            CustomPreset(
                id = "std_bbc_6music",
                title = "BBC 6 Music Finds - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "bbc_6music",
                mode = "any",
            ),
            CustomPreset(
                id = "std_friends_recs",
                title = "Friends' Recommendations - (Singles)",
                mediaType = MEDIA_SINGLES,
                source = "friends_recs",
                mode = "any",
            ),
        )

        fun suggestedTitle(
            mediaType: String,
            source: String,
            mode: String,
            decades: List<Int>,
            genres: List<String>,
            years: List<Int> = emptyList(),
        ): String {
            if (source == "daily") {
                return "Today's Daily Pick"
            }
            val parts = mutableListOf<String>()
            if (source == "rough_trade" && years.isNotEmpty()) {
                parts.add(years.sortedDescending().joinToString(" & "))
            } else if (decades.isNotEmpty()) {
                parts.add(decades.sorted().joinToString(" & ") { "${(it % 100).toString().padStart(2, '0')}s" })
            }
            if (genres.isNotEmpty()) {
                parts.add(genres.joinToString("/"))
            }
            if (mediaType == MEDIA_SINGLES) {
                if (parts.isEmpty() && mode == "any") {
                    return sourceLabel(source)
                }
                if (mode != "any") {
                    parts.add(modeLabel(mode))
                } else {
                    parts.add(
                        when (source) {
                            "forgotten" -> "Forgotten Singles"
                            "song", "history" -> "Singles"
                            else -> sourceLabel(source)
                        }
                    )
                }
            } else {
                if (mode != "any") {
                    parts.add(modeLabel(mode))
                }
                parts.add(if (source == "library") "Albums" else sourceLabel(source))
            }
            return parts.joinToString(" ")
        }

        private const val MAX_TITLE_LENGTH = 120
        private const val MAX_ID_LENGTH = 64

        fun fromJson(obj: JSONObject): CustomPreset? {
            val title = obj.optString("title", "").trim().take(MAX_TITLE_LENGTH)
            if (title.isEmpty()) return null
            val mediaType = if (obj.optString("mediaType") == MEDIA_SINGLES) MEDIA_SINGLES else MEDIA_ALBUMS
            val defaultSource = if (mediaType == MEDIA_SINGLES) "song" else "library"
            val rawSource = obj.optString("source", defaultSource)
            val allowedSources = if (mediaType == MEDIA_SINGLES) ALL_SINGLE_SOURCE_KEYS else ALL_ALBUM_SOURCE_KEYS
            val source = if (rawSource in allowedSources) rawSource else defaultSource
            val rawMode = obj.optString("mode", "any")
            val allowedModes = if (mediaType == MEDIA_SINGLES) ALL_SINGLE_MODE_KEYS else ALL_ALBUM_MODE_KEYS
            val mode = if (source != "daily" && rawMode in allowedModes) rawMode else "any"
            val rawOrder = obj.optString("queueOrder", ORDER_RANDOM)
            val queueOrder = if (mediaType == MEDIA_SINGLES && source != "daily" && rawOrder in ALL_QUEUE_ORDER_KEYS) {
                rawOrder
            } else {
                ORDER_RANDOM
            }

            val decadesArr = obj.optJSONArray("decades") ?: JSONArray()
            val decades = mutableListOf<Int>()
            if (source != "daily") {
                for (i in 0 until minOf(decadesArr.length(), AVAILABLE_DECADES.size)) {
                    val dec = decadesArr.optInt(i, -1)
                    if (dec in 1900..2099 && dec !in decades) {
                        decades.add(dec)
                    }
                }
            }

            val yearsArr = obj.optJSONArray("years") ?: JSONArray()
            val years = mutableListOf<Int>()
            if (source == "rough_trade") {
                for (i in 0 until yearsArr.length()) {
                    val yr = yearsArr.optInt(i, -1)
                    if (yr in 1900..2099 && yr !in years) {
                        years.add(yr)
                    }
                }
            }

            val genresArr = obj.optJSONArray("genres") ?: JSONArray()
            val genres = mutableListOf<String>()
            if (source != "daily") {
                for (i in 0 until minOf(genresArr.length(), AVAILABLE_GENRES.size)) {
                    val g = genresArr.optString(i, "").trim()
                    if (g in AVAILABLE_GENRES && g !in genres) {
                        genres.add(g)
                    }
                }
            }

            val rawId = obj.optString("id", "").trim().take(MAX_ID_LENGTH)
            return CustomPreset(
                id = rawId.ifBlank { UUID.randomUUID().toString() },
                title = title,
                mediaType = mediaType,
                source = source,
                mode = mode,
                queueOrder = queueOrder,
                decades = decades.sorted(),
                years = years.sorted(),
                genres = genres,
                hidden = obj.optBoolean("hidden", false),
            )
        }

        fun listToJson(presets: List<CustomPreset>): String {
            val arr = JSONArray()
            presets.forEach { arr.put(it.toJson()) }
            return arr.toString()
        }

        fun listFromJson(raw: String?): List<CustomPreset> {
            if (raw.isNullOrBlank()) return emptyList()
            return try {
                val arr = JSONArray(raw)
                parsePresetArray(arr)
            } catch (_: Exception) {
                emptyList()
            }
        }

        private fun parsePresetArray(arr: JSONArray): List<CustomPreset> {
            val out = mutableListOf<CustomPreset>()
            for (i in 0 until arr.length()) {
                val obj = arr.optJSONObject(i) ?: continue
                fromJson(obj)?.let { out.add(it) }
            }
            return out
        }

        fun mergePresets(existing: List<CustomPreset>, incoming: List<CustomPreset>): List<CustomPreset> {
            val merged = deduplicateById(existing).toMutableList()
            incoming.forEach { item ->
                val idx = merged.indexOfFirst { it.id == item.id }
                if (idx >= 0) {
                    merged[idx] = item
                } else {
                    merged.add(item)
                }
            }
            return merged
        }

        fun deduplicateById(presets: List<CustomPreset>): List<CustomPreset> {
            val seen = mutableSetOf<String>()
            return presets.filter { seen.add(it.id) }
        }

        fun signatureKey(preset: CustomPreset): String {
            val sortedDecades = preset.decades.sorted().joinToString(",")
            val sortedYears = if (preset.source == "rough_trade") preset.years.sorted().joinToString(",") else ""
            val sortedGenres = preset.genres.map { it.trim().lowercase() }.sorted().joinToString(",")
            val effectiveOrder = if (preset.mediaType == MEDIA_SINGLES && preset.source != "daily") {
                preset.queueOrder
            } else {
                ORDER_RANDOM
            }
            val effectiveMode = if (preset.source == "daily") "any" else preset.mode
            return listOf(
                preset.mediaType,
                preset.source,
                effectiveMode,
                effectiveOrder,
                sortedDecades,
                sortedYears,
                sortedGenres,
            ).joinToString("|")
        }

        fun reconcileStandardPresets(
            saved: List<CustomPreset>,
            customPresets: List<CustomPreset>,
            initialized: Boolean,
            knownDefaultIds: Set<String>?,
            deletedIds: Set<String>,
            defaults: List<CustomPreset> = defaultStandardPresets(),
        ): Pair<List<CustomPreset>, Set<String>> {
            val currentDefaultIds = defaults.map { it.id }.toSet()
            if (!initialized) {
                return deduplicateById(defaults) to currentDefaultIds
            }
            val dedupedSaved = deduplicateById(saved).map { item ->
                if (item.id == "std_gig_prep" && item.source == "gig_prep" && item.title == "Gig Prep - (Singles)") {
                    item.copy(title = "Gig Prep All - (Singles)")
                } else {
                    item
                }
            }
            if (knownDefaultIds == null) {
                return dedupedSaved to currentDefaultIds
            }
            val savedIds = dedupedSaved.map { it.id }.toSet()
            val existingSignatures = (dedupedSaved + deduplicateById(customPresets))
                .map { signatureKey(it) }
                .toSet()
            val missingNewDefaults = defaults.filter { item ->
                item.id !in knownDefaultIds &&
                    item.id !in savedIds &&
                    item.id !in deletedIds &&
                    signatureKey(item) !in existingSignatures
            }
            val updatedKnownIds = knownDefaultIds + currentDefaultIds
            return (if (missingNewDefaults.isEmpty()) dedupedSaved else dedupedSaved + missingNewDefaults) to updatedKnownIds
        }

        fun exportBackupJson(customPresets: List<CustomPreset>, standardPresets: List<CustomPreset>): String {
            val customArr = JSONArray().apply { customPresets.forEach { put(it.toJson()) } }
            val standardArr = JSONArray().apply { standardPresets.forEach { put(it.toJson()) } }
            return JSONObject().apply {
                put("version", 1)
                put("customPresets", customArr)
                put("standardPresets", standardArr)
            }.toString(2)
        }

        fun parseBackupJson(raw: String): ProfileBackup {
            val obj = try {
                JSONObject(raw)
            } catch (exc: Exception) {
                throw IllegalArgumentException("Invalid profile backup file.", exc)
            }
            val customArr = obj.optJSONArray("customPresets")
            val standardArr = obj.optJSONArray("standardPresets")
            if (customArr == null && standardArr == null) {
                throw IllegalArgumentException("Backup file does not contain any jukebox profiles.")
            }
            return ProfileBackup(
                customPresets = if (customArr != null) parsePresetArray(customArr) else emptyList(),
                standardPresets = if (standardArr != null) parsePresetArray(standardArr) else emptyList(),
                hasCustomSection = customArr != null,
                hasStandardSection = standardArr != null,
            )
        }
    }
}

data class ProfileBackup(
    val customPresets: List<CustomPreset>,
    val standardPresets: List<CustomPreset>,
    val hasCustomSection: Boolean,
    val hasStandardSection: Boolean,
)
