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
    val decades: List<Int> = emptyList(),
    val genres: List<String> = emptyList(),
) {
    fun toRollRequest(): RollRequest {
        val effectiveMode = if (mediaType == MEDIA_SINGLES) "any" else mode
        return RollRequest(
            source = source,
            mode = effectiveMode,
            decades = decades.sorted(),
            genres = genres,
        )
    }

    fun summaryLabel(): String {
        val parts = mutableListOf<String>()
        parts.add(if (mediaType == MEDIA_SINGLES) "Singles" else "Albums")
        parts.add(sourceLabel(source))
        if (mediaType == MEDIA_ALBUMS && mode != "any") {
            parts.add(modeLabel(mode))
        }
        if (decades.isNotEmpty()) {
            parts.add(decades.sorted().joinToString(", ") { "${it}s" })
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
            put("decades", JSONArray(decades.sorted()))
            put("genres", JSONArray(genres))
        }
    }

    companion object {
        const val MEDIA_ALBUMS = "albums"
        const val MEDIA_SINGLES = "singles"

        val AVAILABLE_DECADES = listOf(1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020)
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
            "forgotten" to "Forgotten Favourites",
        )

        val ALBUM_MODES = listOf(
            "any" to "Any",
            "unplayed" to "Unplayed",
            "least" to "Least Played",
            "most" to "Most Played",
        )

        fun sourceLabel(source: String): String = when (source) {
            "library" -> "My Library"
            "1001" -> "1001 Albums"
            "rough_trade" -> "Rough Trade"
            "song" -> "Liked Songs"
            "forgotten" -> "Forgotten Favourites"
            else -> source
        }

        fun modeLabel(mode: String): String = when (mode) {
            "unplayed" -> "Unplayed"
            "least" -> "Least Played"
            "most" -> "Most Played"
            else -> "Any"
        }

        fun suggestedTitle(
            mediaType: String,
            source: String,
            mode: String,
            decades: List<Int>,
            genres: List<String>,
        ): String {
            val parts = mutableListOf<String>()
            if (decades.isNotEmpty()) {
                parts.add(decades.sorted().joinToString(" & ") { "${(it % 100).toString().padStart(2, '0')}s" })
            }
            if (genres.isNotEmpty()) {
                parts.add(genres.joinToString("/"))
            }
            if (mediaType == MEDIA_SINGLES) {
                if (parts.isEmpty()) {
                    return sourceLabel(source)
                }
                parts.add(if (source == "forgotten") "Forgotten Singles" else "Singles")
            } else {
                if (mode != "any" && parts.isEmpty()) {
                    parts.add(modeLabel(mode))
                }
                parts.add(if (source == "library") "Albums" else sourceLabel(source))
            }
            return parts.joinToString(" ")
        }

        fun fromJson(obj: JSONObject): CustomPreset? {
            val title = obj.optString("title", "").trim()
            if (title.isEmpty()) return null
            val mediaType = if (obj.optString("mediaType") == MEDIA_SINGLES) MEDIA_SINGLES else MEDIA_ALBUMS
            val defaultSource = if (mediaType == MEDIA_SINGLES) "song" else "library"
            val rawSource = obj.optString("source", defaultSource)
            val allowedSources = if (mediaType == MEDIA_SINGLES) {
                setOf("song", "forgotten")
            } else {
                setOf("library", "1001", "rough_trade")
            }
            val source = if (rawSource in allowedSources) rawSource else defaultSource
            val rawMode = obj.optString("mode", "any")
            val mode = if (mediaType == MEDIA_ALBUMS && rawMode in setOf("any", "unplayed", "least", "most")) {
                rawMode
            } else {
                "any"
            }

            val decadesArr = obj.optJSONArray("decades") ?: JSONArray()
            val decades = mutableListOf<Int>()
            for (i in 0 until decadesArr.length()) {
                val dec = decadesArr.optInt(i, -1)
                if (dec in 1900..2099 && dec !in decades) {
                    decades.add(dec)
                }
            }

            val genresArr = obj.optJSONArray("genres") ?: JSONArray()
            val genres = mutableListOf<String>()
            for (i in 0 until genresArr.length()) {
                val g = genresArr.optString(i, "").trim()
                if (g.isNotEmpty() && g !in genres) {
                    genres.add(g)
                }
            }

            return CustomPreset(
                id = obj.optString("id", "").ifBlank { UUID.randomUUID().toString() },
                title = title,
                mediaType = mediaType,
                source = source,
                mode = mode,
                decades = decades.sorted(),
                genres = genres,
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
                val out = mutableListOf<CustomPreset>()
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    fromJson(obj)?.let { out.add(it) }
                }
                out
            } catch (_: Exception) {
                emptyList()
            }
        }
    }
}
