package uk.audioscrobbler.jukebox

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CustomPresetTest {

    @Test
    fun toRollRequestAndSummaryForAlbums() {
        val preset = CustomPreset(
            id = "p1",
            title = "80s & 90s Pop",
            mediaType = CustomPreset.MEDIA_ALBUMS,
            source = "library",
            mode = "unplayed",
            decades = listOf(1990, 1980),
            genres = listOf("Pop"),
        )

        val req = preset.toRollRequest()
        assertEquals("library", req.source)
        assertEquals("unplayed", req.mode)
        assertEquals(listOf(1980, 1990), req.decades)
        assertEquals(listOf("Pop"), req.genres)

        assertEquals("Albums · My Library · Unplayed · 1990s, 1980s · Pop", preset.summaryLabel())
    }

    @Test
    fun toRollRequestPreservesModeAndQueueOrderForSingles() {
        val preset = CustomPreset(
            id = "p2",
            title = "90s Rock Heavy Rotation",
            mediaType = CustomPreset.MEDIA_SINGLES,
            source = "history",
            mode = "heavy",
            queueOrder = "most_played",
            decades = listOf(1990),
            genres = listOf("Rock"),
        )

        val req = preset.toRollRequest()
        assertEquals("history", req.source)
        assertEquals("heavy", req.mode)
        assertEquals("most_played", req.queueOrder)
        assertEquals(listOf(1990), req.decades)
        assertEquals(listOf("Rock"), req.genres)
        assertTrue(preset.summaryLabel().contains("Heavy Rotation"))
        assertTrue(preset.summaryLabel().contains("Most Played First"))
    }

    @Test
    fun jsonRoundTripPreservesAllFieldsIncludingHiddenAndQueueOrder() {
        val original = listOf(
            CustomPreset(
                id = "abc",
                title = "80s & 90s Pop",
                mediaType = CustomPreset.MEDIA_ALBUMS,
                source = "1001",
                mode = "unplayed",
                decades = listOf(1980, 1990),
                genres = listOf("Pop", "Electronic"),
                hidden = true,
            ),
            CustomPreset(
                id = "def",
                title = "70s Soul Singles",
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "forgotten",
                mode = "least",
                queueOrder = "newest",
                decades = listOf(1970),
                genres = listOf("Soul"),
                hidden = false,
            ),
        )

        val raw = CustomPreset.listToJson(original)
        val decoded = CustomPreset.listFromJson(raw)
        assertEquals(original, decoded)
        assertTrue(CustomPreset.listFromJson("not-json").isEmpty())

        // Legacy backup without queueOrder/hidden defaults safely
        val legacy = CustomPreset.listFromJson(
            """[{"id":"old","title":"Legacy Mix","mediaType":"singles","source":"song","mode":"any","decades":[],"genres":[]}]"""
        )
        assertEquals(1, legacy.size)
        assertEquals("random", legacy[0].queueOrder)
        assertEquals(false, legacy[0].hidden)
    }

    @Test
    fun suggestedTitleBuildsReadableDefaults() {
        assertEquals(
            "80s & 90s Pop Albums",
            CustomPreset.suggestedTitle(
                mediaType = CustomPreset.MEDIA_ALBUMS,
                source = "library",
                mode = "any",
                decades = listOf(1980, 1990),
                genres = listOf("Pop"),
            ),
        )
        assertEquals(
            "90s Rock Singles",
            CustomPreset.suggestedTitle(
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "song",
                mode = "any",
                decades = listOf(1990),
                genres = listOf("Rock"),
            ),
        )
        assertEquals(
            "Time Capsule",
            CustomPreset.suggestedTitle(
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "on_this_day",
                mode = "any",
                decades = emptyList(),
                genres = emptyList(),
            ),
        )
    }

    @Test
    fun defaultStandardPresetsUseTypeSuffixesAndIncludeNewSources() {
        val defaults = CustomPreset.defaultStandardPresets()
        assertEquals(16, defaults.size)

        val spinAny = defaults.first { it.id == "std_library_any" }
        assertEquals("Spin Library (Any) - (Singles)", spinAny.title)
        assertEquals(CustomPreset.MEDIA_SINGLES, spinAny.mediaType)
        assertEquals("history", spinAny.source)

        val unplayed = defaults.first { it.id == "std_library_unplayed" }
        assertEquals("Library: Unplayed - (Album)", unplayed.title)
        assertEquals(CustomPreset.MEDIA_ALBUMS, unplayed.mediaType)

        assertTrue(defaults.all { it.title.endsWith("- (Album)") || it.title.endsWith("- (Singles)") })
        assertTrue(defaults.any { it.id == "std_heavy_rotation" && it.mode == "heavy" })
        assertTrue(defaults.any { it.id == "std_one_hit_wonders" && it.mode == "hidden_gems" })
        assertTrue(defaults.any { it.id == "std_recent_obsessions" && it.mode == "recent" })
        assertTrue(defaults.any { it.id == "std_time_capsule" && it.source == "on_this_day" })
        assertTrue(defaults.any { it.id == "std_gig_prep" && it.source == "gig_prep" })
        assertTrue(defaults.any { it.id == "std_bbc_6music" && it.source == "bbc_6music" })
        assertTrue(defaults.any { it.id == "std_friends_recs" && it.source == "friends_recs" })
    }

    @Test
    fun backupExportImportAndMergeRoundTrip() {
        val custom = listOf(
            CustomPreset(
                id = "c1",
                title = "90s Rock Forgotten",
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "forgotten",
                queueOrder = "most_played",
                decades = listOf(1990),
                genres = listOf("Rock"),
                hidden = true,
            )
        )
        val standard = listOf(
            CustomPreset(
                id = "std_library_any",
                title = "Spin Library (Any) - (Singles)",
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "history",
            )
        )

        val json = CustomPreset.exportBackupJson(custom, standard)
        val parsed = CustomPreset.parseBackupJson(json)
        assertTrue(parsed.hasCustomSection)
        assertTrue(parsed.hasStandardSection)
        assertEquals(custom, parsed.customPresets)
        assertEquals(standard, parsed.standardPresets)

        val merged = CustomPreset.mergePresets(
            existing = listOf(
                CustomPreset(id = "c1", title = "Old Title", mediaType = CustomPreset.MEDIA_ALBUMS, source = "library"),
                CustomPreset(id = "c2", title = "Keep Me", mediaType = CustomPreset.MEDIA_ALBUMS, source = "1001"),
            ),
            incoming = custom,
        )
        assertEquals(2, merged.size)
        assertEquals("90s Rock Forgotten", merged.first { it.id == "c1" }.title)
        assertEquals(true, merged.first { it.id == "c1" }.hidden)
        assertEquals("Keep Me", merged.first { it.id == "c2" }.title)
    }

    @Test
    fun fromJson_boundsLengthAndFiltersUnknownGenres() {
        val longTitle = "A".repeat(200)
        val longId = "id_".repeat(40)
        val obj = org.json.JSONObject(
            """
            {
              "id": "$longId",
              "title": "$longTitle",
              "mediaType": "singles",
              "source": "song",
              "genres": ["Rock", "InvalidInjectedGenre", "Jazz"]
            }
            """.trimIndent()
        )
        val parsed = CustomPreset.fromJson(obj)!!
        assertEquals(120, parsed.title.length)
        assertEquals(64, parsed.id.length)
        assertEquals(listOf("Rock", "Jazz"), parsed.genres)
    }
}
