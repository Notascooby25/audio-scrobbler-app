package uk.audioscrobbler.jukebox

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class JukeboxMenuTreeTest {

    @Test
    fun unconfiguredRootPromptsPhoneSetup() {
        val items = JukeboxMenuTree.getChildren(JukeboxMenuTree.ROOT_ID, isConfigured = false, carMenu = null)
        assertEquals(1, items.size)
        assertEquals(JukeboxMenuTree.SETUP_REQUIRED_ID, items[0].mediaId)
        assertNull(JukeboxMenuTree.resolveMediaId(JukeboxMenuTree.SETUP_REQUIRED_ID, null))
    }

    @Test
    fun configuredRootHasFourTabsIncludingCustom() {
        val items = JukeboxMenuTree.getChildren(JukeboxMenuTree.ROOT_ID, isConfigured = true, carMenu = null)
        assertEquals(
            listOf(
                JukeboxMenuTree.TAB_CUSTOM_ID,
                JukeboxMenuTree.TAB_SPIN_ID,
                JukeboxMenuTree.TAB_DECADES_ID,
                JukeboxMenuTree.TAB_FORGOTTEN_ID,
            ),
            items.map { it.mediaId }
        )
        assertTrue(items.all { it.browsable })
    }

    @Test
    fun customTabResolvesPresetsAndVoiceMatchesPresetOrGenre() {
        val presets = listOf(
            CustomPreset(
                id = "mix1",
                title = "80s & 90s Pop",
                mediaType = CustomPreset.MEDIA_ALBUMS,
                source = "library",
                mode = "any",
                decades = listOf(1980, 1990),
                genres = listOf("Pop"),
            )
        )

        val emptyItems = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_CUSTOM_ID, true, null, emptyList())
        assertEquals(1, emptyItems.size)
        assertEquals(JukeboxMenuTree.CUSTOM_EMPTY_ID, emptyItems[0].mediaId)
        assertNull(JukeboxMenuTree.resolveMediaId(JukeboxMenuTree.CUSTOM_EMPTY_ID, null, emptyList()))

        val customItems = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_CUSTOM_ID, true, null, presets)
        assertEquals(1, customItems.size)
        assertEquals("custom:mix1", customItems[0].mediaId)
        assertEquals("80s & 90s Pop", customItems[0].title)

        val resolved = JukeboxMenuTree.resolveMediaId("custom:mix1", null, presets)
        assertEquals(
            RollRequest(source = "library", mode = "any", decades = listOf(1980, 1990), genres = listOf("Pop")),
            resolved,
        )

        assertEquals(resolved, JukeboxMenuTree.resolveVoiceQuery("play 80s & 90s pop", presets))
        assertEquals(
            RollRequest(source = "song", mode = "any", decades = listOf(1990), genres = listOf("Rock")),
            JukeboxMenuTree.resolveVoiceQuery("90s rock single", emptyList()),
        )
    }

    @Test
    fun spinTabAndForgottenTabPopulateFromCarMenu() {
        val menu = CarMenuResult(
            dailyPick = DailyPickItem("Dummy", "Portishead", null, "spotify:album:1"),
            forgottenFavorites = listOf(
                ForgottenTrackItem("Glory Box", "Portishead", "Dummy", null, 12, "12 plays · Last played Feb 2025", "spotify:track:abc")
            )
        )

        val spinItems = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_SPIN_ID, true, menu)
        val dailyItem = spinItems.first { it.mediaId == "std:std_daily_any" }
        assertEquals("Dummy — Portishead", dailyItem.subtitle)
        assertEquals(RollRequest(source = "daily", mode = "any"), JukeboxMenuTree.resolveMediaId("std:std_daily_any", menu))
        assertEquals(RollRequest(source = "history", mode = "any"), JukeboxMenuTree.resolveMediaId("std:std_library_any", menu))
        assertEquals(RollRequest(source = "song", mode = "any"), JukeboxMenuTree.resolveMediaId("spin:library:any", menu))

        val hiddenStandard = JukeboxMenuTree.getChildren(
            JukeboxMenuTree.TAB_SPIN_ID,
            true,
            menu,
            standardPresets = listOf(
                CustomPreset(id = "s1", title = "Hidden", mediaType = CustomPreset.MEDIA_ALBUMS, source = "library", hidden = true),
                CustomPreset(id = "s2", title = "Visible", mediaType = CustomPreset.MEDIA_ALBUMS, source = "1001", hidden = false),
            ),
        )
        assertEquals(listOf("Visible"), hiddenStandard.map { it.title })

        val emptyStandard = JukeboxMenuTree.getChildren(
            JukeboxMenuTree.TAB_SPIN_ID,
            true,
            menu,
            standardPresets = emptyList(),
        )
        assertEquals(1, emptyStandard.size)
        assertEquals(JukeboxMenuTree.STANDARD_EMPTY_ID, emptyStandard[0].mediaId)
        assertNull(JukeboxMenuTree.resolveMediaId(JukeboxMenuTree.STANDARD_EMPTY_ID, menu))

        val forgottenItems = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_FORGOTTEN_ID, true, menu)
        assertEquals(2, forgottenItems.size)
        assertEquals("Glory Box", forgottenItems[1].title)

        val resolvedTrack = JukeboxMenuTree.resolveMediaId("forgotten_track:0", menu)
        assertEquals("spotify:track:abc", resolvedTrack?.spotifyUri)
        assertEquals("forgotten", resolvedTrack?.source)
    }

    @Test
    fun decadeItemAndVoiceQueryResolution() {
        val decReq = JukeboxMenuTree.resolveMediaId("spin_decade:1001:unplayed:1990", null)
        assertEquals(RollRequest(source = "1001", mode = "unplayed", decades = listOf(1990)), decReq)

        assertEquals(RollRequest(source = "daily"), JukeboxMenuTree.resolveVoiceQuery("play today's daily pick"))
        assertEquals(RollRequest(source = "forgotten"), JukeboxMenuTree.resolveVoiceQuery("spin forgotten favourites"))
        assertEquals(RollRequest(source = "on_this_day"), JukeboxMenuTree.resolveVoiceQuery("play time capsule"))
        assertEquals(RollRequest(source = "gig_prep"), JukeboxMenuTree.resolveVoiceQuery("spin gig prep"))
        assertEquals(RollRequest(source = "gig_prep"), JukeboxMenuTree.resolveVoiceQuery("spin gig prep all"))
        assertEquals(RollRequest(source = "gig_prep_next"), JukeboxMenuTree.resolveVoiceQuery("spin gig prep next"))
        assertEquals(RollRequest(source = "gig_prep_next"), JukeboxMenuTree.resolveVoiceQuery("play my next gig"))
        assertEquals(RollRequest(source = "bbc_6music"), JukeboxMenuTree.resolveVoiceQuery("play bbc 6 music finds"))
        assertEquals(RollRequest(source = "friends_recs"), JukeboxMenuTree.resolveVoiceQuery("play friends recommendations"))
        assertEquals(
            RollRequest(source = "history", mode = "heavy"),
            JukeboxMenuTree.resolveVoiceQuery("spin heavy rotation"),
        )
        assertEquals(
            RollRequest(source = "1001", mode = "unplayed", decades = listOf(1990)),
            JukeboxMenuTree.resolveVoiceQuery("spin unplayed 90s 1001")
        )
        assertEquals(
            RollRequest(source = "library", mode = "any", decades = listOf(2000)),
            JukeboxMenuTree.resolveVoiceQuery("2000s library")
        )
    }

    @Test
    fun decadesAreLatestToOldestAnd1001Excludes2010And2020() {
        val root = JukeboxMenuTree.getChildren(JukeboxMenuTree.ROOT_ID, true, null)
        assertEquals("Jukeboxes", root.first { it.mediaId == JukeboxMenuTree.TAB_CUSTOM_ID }.title)

        val items1001 = JukeboxMenuTree.getChildren(JukeboxMenuTree.DECADES_1001_ID, true, null)
        assertEquals(
            listOf(
                "spin_decade:1001:unplayed:2000",
                "spin_decade:1001:unplayed:1990",
                "spin_decade:1001:unplayed:1980",
                "spin_decade:1001:unplayed:1970",
                "spin_decade:1001:unplayed:1960",
                "spin_decade:1001:unplayed:1950",
            ),
            items1001.map { it.mediaId }
        )

        val itemsLib = JukeboxMenuTree.getChildren(JukeboxMenuTree.DECADES_LIBRARY_ID, true, null)
        assertEquals(
            listOf(
                "spin_decade:library:any:2020",
                "spin_decade:library:any:2010",
                "spin_decade:library:any:2000",
                "spin_decade:library:any:1990",
                "spin_decade:library:any:1980",
                "spin_decade:library:any:1970",
                "spin_decade:library:any:1960",
            ),
            itemsLib.map { it.mediaId }
        )

        assertEquals(listOf(2000, 1990, 1980, 1970, 1960, 1950), CustomPreset.decadesForSource("1001"))
        assertEquals(listOf(2020, 2010, 2000, 1990, 1980, 1970, 1960, 1950), CustomPreset.decadesForSource("library"))

        val gigPreset = CustomPreset(id = "g1", title = "Gig Prep All", mediaType = CustomPreset.MEDIA_SINGLES, source = "gig_prep")
        val gigNextPreset = CustomPreset(id = "gn1", title = "Gig Prep Next", mediaType = CustomPreset.MEDIA_SINGLES, source = "gig_prep_next")
        val radioPreset = CustomPreset(id = "r1", title = "BBC 6", mediaType = CustomPreset.MEDIA_SINGLES, source = "bbc_6music")
        val friendsPreset = CustomPreset(id = "f1", title = "Friends", mediaType = CustomPreset.MEDIA_SINGLES, source = "friends_recs")
        val customEntries = JukeboxMenuTree.getChildren(
            JukeboxMenuTree.TAB_CUSTOM_ID,
            true,
            null,
            customPresets = listOf(gigPreset, gigNextPreset, radioPreset, friendsPreset),
        )
        assertEquals(
            listOf(MenuIconKind.ITEM_GIG, MenuIconKind.ITEM_GIG_NEXT, MenuIconKind.ITEM_RADIO, MenuIconKind.ITEM_FRIENDS),
            customEntries.map { it.icon }
        )
    }

    @Test
    fun decadesTabIncludesSinglesAndRoughTradeAndVoiceIgnoresHiddenAndSupportsMultiDecade() {
        val decadeFolders = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_DECADES_ID, true, null)
        assertTrue(decadeFolders.any { it.mediaId == JukeboxMenuTree.YEARS_ROUGH_TRADE_ID })
        assertTrue(decadeFolders.any { it.mediaId == JukeboxMenuTree.DECADES_SINGLES_HISTORY_ID })
        assertTrue(decadeFolders.any { it.mediaId == JukeboxMenuTree.DECADES_SINGLES_LIKED_ID })

        val rtReq = JukeboxMenuTree.resolveMediaId("spin_year:rough_trade:any:2024", null)
        assertEquals(RollRequest(source = "rough_trade", mode = "any", years = listOf(2024)), rtReq)

        val hiddenCustom = listOf(
            CustomPreset(
                id = "hid1",
                title = "Secret Mix",
                mediaType = CustomPreset.MEDIA_SINGLES,
                source = "song",
                hidden = true,
            )
        )
        val hiddenVoice = JukeboxMenuTree.resolveVoiceQuery("play secret mix", hiddenCustom, emptyList())
        assertEquals("library", hiddenVoice.source)

        val multiDecadeVoice = JukeboxMenuTree.resolveVoiceQuery("play unplayed 80s and 90s liked songs")
        assertEquals(
            RollRequest(source = "song", mode = "unplayed", decades = listOf(1980, 1990)),
            multiDecadeVoice,
        )
    }

    @Test
    fun gigPrepNextUsesNextGigSubtitleAndGridStylesKeepForgottenAsList() {
        val menuWithGig = CarMenuResult(
            dailyPick = null,
            forgottenFavorites = emptyList(),
            nextGig = NextGigItem(
                artistName = "Pulp",
                venueName = "O2 Arena",
                city = "London",
                eventDate = "2026-12-22",
            ),
        )
        val spinWithGig = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_SPIN_ID, true, menuWithGig)
        val nextEntry = spinWithGig.first { it.mediaId == "std:std_gig_prep_next" }
        assertEquals("Gig Prep Next", nextEntry.title)
        assertEquals("Pulp · 22 Dec", nextEntry.subtitle)
        assertEquals(MenuIconKind.ITEM_GIG_NEXT, nextEntry.icon)
        assertEquals(RollRequest(source = "gig_prep_next", mode = "any"), JukeboxMenuTree.resolveMediaId("std:std_gig_prep_next", menuWithGig))

        val allEntry = spinWithGig.first { it.mediaId == "std:std_gig_prep" }
        assertEquals("Gig Prep All", allEntry.title)
        assertEquals(MenuIconKind.ITEM_GIG, allEntry.icon)

        val menuWithoutGig = CarMenuResult(dailyPick = null, forgottenFavorites = emptyList(), nextGig = null)
        val spinWithoutGig = JukeboxMenuTree.getChildren(JukeboxMenuTree.TAB_SPIN_ID, true, menuWithoutGig)
        assertEquals("No upcoming Going gig", spinWithoutGig.first { it.mediaId == "std:std_gig_prep_next" }.subtitle)

        assertEquals(MenuContentStyle.LIST, JukeboxMenuTree.browsableStyleForParent(JukeboxMenuTree.ROOT_ID))
        assertEquals(MenuContentStyle.GRID, JukeboxMenuTree.browsableStyleForParent(JukeboxMenuTree.TAB_DECADES_ID))
        assertEquals(MenuContentStyle.GRID, JukeboxMenuTree.playableStyleForParent(JukeboxMenuTree.TAB_CUSTOM_ID))
        assertEquals(MenuContentStyle.GRID, JukeboxMenuTree.playableStyleForParent(JukeboxMenuTree.TAB_SPIN_ID))
        assertEquals(MenuContentStyle.GRID, JukeboxMenuTree.playableStyleForParent(JukeboxMenuTree.DECADES_1001_ID))
        assertEquals(MenuContentStyle.LIST, JukeboxMenuTree.playableStyleForParent(JukeboxMenuTree.TAB_FORGOTTEN_ID))

        assertEquals("Library: Unplayed", JukeboxMenuTree.carDisplayTitle("Library: Unplayed - (Album)"))
        assertEquals("Friends' Recommendations", JukeboxMenuTree.carDisplayTitle("Friends' Recommendations - (Singles)"))
        assertEquals("80s & 90s Pop", JukeboxMenuTree.carDisplayTitle("80s & 90s Pop"))
    }
}
