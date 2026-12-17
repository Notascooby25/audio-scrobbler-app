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

        assertEquals("Albums · My Library · Unplayed · 1980s, 1990s · Pop", preset.summaryLabel())
    }

    @Test
    fun toRollRequestForcesAnyModeForSingles() {
        val preset = CustomPreset(
            id = "p2",
            title = "90s Rock Singles",
            mediaType = CustomPreset.MEDIA_SINGLES,
            source = "song",
            mode = "unplayed",
            decades = listOf(1990),
            genres = listOf("Rock"),
        )

        val req = preset.toRollRequest()
        assertEquals("song", req.source)
        assertEquals("any", req.mode)
        assertEquals(listOf(1990), req.decades)
        assertEquals(listOf("Rock"), req.genres)
    }

    @Test
    fun jsonRoundTripPreservesAllFields() {
        val original = listOf(
            CustomPreset(
                id = "abc",
                title = "80s & 90s Pop",
                mediaType = CustomPreset.MEDIA_ALBUMS,
                source = "1001",
                mode = "unplayed",
                decades = listOf(1980, 1990),
                genres = listOf("Pop", "Electronic"),
            ),
            CustomPreset(
                id = "def",
                title = "70s Soul Singles",
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "forgotten",
                mode = "any",
                decades = listOf(1970),
                genres = listOf("Soul"),
            ),
        )

        val raw = CustomPreset.listToJson(original)
        val decoded = CustomPreset.listFromJson(raw)
        assertEquals(original, decoded)
        assertTrue(CustomPreset.listFromJson("not-json").isEmpty())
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
    }
}
