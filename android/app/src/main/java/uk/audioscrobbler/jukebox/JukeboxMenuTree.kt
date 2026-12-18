package uk.audioscrobbler.jukebox

enum class MenuIconKind {
    DISC,
    DECADE,
    FORGOTTEN,
    DAILY,
    SONG,
    ITEM_DISC,
    ITEM_DECADE,
    ITEM_FORGOTTEN,
    ITEM_DAILY,
    ITEM_SONG,
    ITEM_GIG,
    ITEM_RADIO,
    ITEM_FRIENDS,
}

data class MenuEntry(
    val mediaId: String,
    val title: String,
    val subtitle: String,
    val browsable: Boolean,
    val icon: MenuIconKind,
)

object JukeboxMenuTree {
    const val ROOT_ID = "__ROOT__"
    const val TAB_CUSTOM_ID = "__TAB_CUSTOM__"
    const val TAB_SPIN_ID = "__TAB_SPIN__"
    const val TAB_DECADES_ID = "__TAB_DECADES__"
    const val TAB_FORGOTTEN_ID = "__TAB_FORGOTTEN__"
    const val DECADES_1001_ID = "__DECADES_1001__"
    const val DECADES_LIBRARY_ID = "__DECADES_LIBRARY__"
    const val SETUP_REQUIRED_ID = "__SETUP_REQUIRED__"
    const val CUSTOM_EMPTY_ID = "__CUSTOM_EMPTY__"
    const val STANDARD_EMPTY_ID = "__STANDARD_EMPTY__"

    val DECADES_1001 = CustomPreset.AVAILABLE_DECADES_1001
    val DECADES_LIBRARY = listOf(2020, 2010, 2000, 1990, 1980, 1970, 1960)

    private fun presetIconKind(preset: CustomPreset): MenuIconKind = when {
        preset.source == "daily" -> MenuIconKind.ITEM_DAILY
        preset.source == "forgotten" -> MenuIconKind.ITEM_FORGOTTEN
        preset.source == "gig_prep" -> MenuIconKind.ITEM_GIG
        preset.source == "bbc_6music" -> MenuIconKind.ITEM_RADIO
        preset.source == "friends_recs" -> MenuIconKind.ITEM_FRIENDS
        preset.mediaType == CustomPreset.MEDIA_SINGLES -> MenuIconKind.ITEM_SONG
        else -> MenuIconKind.ITEM_DISC
    }

    fun getChildren(
        parentId: String,
        isConfigured: Boolean,
        carMenu: CarMenuResult?,
        customPresets: List<CustomPreset> = emptyList(),
        standardPresets: List<CustomPreset> = CustomPreset.defaultStandardPresets(),
    ): List<MenuEntry> {
        if (!isConfigured && parentId == ROOT_ID) {
            return listOf(
                MenuEntry(
                    mediaId = SETUP_REQUIRED_ID,
                    title = "Open Scrobbler Jukebox on phone",
                    subtitle = "Tap Setup on your phone to unlock Android Auto spins",
                    browsable = false,
                    icon = MenuIconKind.ITEM_DISC,
                )
            )
        }

        return when (parentId) {
            ROOT_ID -> {
                val visibleCustom = customPresets.filter { !it.hidden }
                listOf(
                    MenuEntry(
                        mediaId = TAB_CUSTOM_ID,
                        title = "Jukeboxes",
                        subtitle = if (visibleCustom.isNotEmpty()) {
                            "${visibleCustom.size} custom mix${if (visibleCustom.size == 1) "" else "es"}"
                        } else {
                            "Create custom mixes in phone app"
                        },
                        browsable = true,
                        icon = MenuIconKind.DISC,
                    ),
                    MenuEntry(
                        mediaId = TAB_SPIN_ID,
                        title = "Spin",
                        subtitle = "Library, 1001, Rough Trade & mixes",
                        browsable = true,
                        icon = MenuIconKind.DAILY,
                    ),
                    MenuEntry(
                        mediaId = TAB_DECADES_ID,
                        title = "Decades",
                        subtitle = "Spin by release era",
                        browsable = true,
                        icon = MenuIconKind.DECADE,
                    ),
                    MenuEntry(
                        mediaId = TAB_FORGOTTEN_ID,
                        title = "Forgotten",
                        subtitle = "Tracks you haven't played lately",
                        browsable = true,
                        icon = MenuIconKind.FORGOTTEN,
                    ),
                )
            }

            TAB_CUSTOM_ID -> {
                val visibleCustom = customPresets.filter { !it.hidden }
                if (visibleCustom.isEmpty()) {
                    listOf(
                        MenuEntry(
                            mediaId = CUSTOM_EMPTY_ID,
                            title = if (customPresets.isEmpty()) "No custom jukeboxes yet" else "All custom jukeboxes are hidden",
                            subtitle = "Open Scrobbler Jukebox on your phone to create or unhide",
                            browsable = false,
                            icon = MenuIconKind.ITEM_DISC,
                        )
                    )
                } else {
                    visibleCustom.map { preset ->
                        MenuEntry(
                            mediaId = "custom:${preset.id}",
                            title = preset.title,
                            subtitle = preset.summaryLabel(),
                            browsable = false,
                            icon = presetIconKind(preset),
                        )
                    }
                }
            }

            TAB_SPIN_ID -> {
                val visibleStandard = standardPresets.filter { !it.hidden }
                if (visibleStandard.isEmpty()) {
                    listOf(
                        MenuEntry(
                            mediaId = STANDARD_EMPTY_ID,
                            title = if (standardPresets.isEmpty()) "No standard jukeboxes" else "All standard jukeboxes are hidden",
                            subtitle = "Open Scrobbler Jukebox on your phone to unhide or restore defaults",
                            browsable = false,
                            icon = MenuIconKind.ITEM_DISC,
                        )
                    )
                } else {
                    visibleStandard.map { preset ->
                        val subtitle = if (preset.source == "daily") {
                            carMenu?.dailyPick?.let {
                                if (it.artist.isNotBlank()) "${it.title} — ${it.artist}" else it.title
                            } ?: "Play today's album pick"
                        } else {
                            preset.summaryLabel()
                        }
                        MenuEntry(
                            mediaId = "std:${preset.id}",
                            title = preset.title,
                            subtitle = subtitle,
                            browsable = false,
                            icon = presetIconKind(preset),
                        )
                    }
                }
            }

            TAB_DECADES_ID -> listOf(
                MenuEntry(
                    mediaId = DECADES_1001_ID,
                    title = "1001 Albums by Decade",
                    subtitle = "Unplayed picks from 2000s back to 1950s",
                    browsable = true,
                    icon = MenuIconKind.ITEM_DECADE,
                ),
                MenuEntry(
                    mediaId = DECADES_LIBRARY_ID,
                    title = "Library by Decade",
                    subtitle = "Saved albums from 2020s back to 1960s",
                    browsable = true,
                    icon = MenuIconKind.ITEM_DECADE,
                ),
            )

            DECADES_1001_ID -> DECADES_1001.map { dec ->
                MenuEntry(
                    mediaId = "spin_decade:1001:unplayed:$dec",
                    title = "${dec}s (1001 Unplayed)",
                    subtitle = "Spin an unplayed ${dec}s album from 1001",
                    browsable = false,
                    icon = MenuIconKind.ITEM_DECADE,
                )
            }

            DECADES_LIBRARY_ID -> DECADES_LIBRARY.map { dec ->
                MenuEntry(
                    mediaId = "spin_decade:library:any:$dec",
                    title = "${dec}s (Library)",
                    subtitle = "Spin a ${dec}s album from your library",
                    browsable = false,
                    icon = MenuIconKind.ITEM_DECADE,
                )
            }

            TAB_FORGOTTEN_ID -> {
                val items = mutableListOf(
                    MenuEntry(
                        mediaId = "spin:forgotten:any",
                        title = "Shuffle Forgotten Favourites",
                        subtitle = "Pick a random forgotten favourite",
                        browsable = false,
                        icon = MenuIconKind.ITEM_FORGOTTEN,
                    )
                )
                val tracks = carMenu?.forgottenFavorites.orEmpty()
                tracks.forEachIndexed { index, track ->
                    val subtitle = buildString {
                        append(track.artistName)
                        if (track.contextBadge.isNotBlank()) {
                            append(" · ")
                            append(track.contextBadge)
                        }
                    }
                    items.add(
                        MenuEntry(
                            mediaId = "forgotten_track:$index",
                            title = track.trackName,
                            subtitle = subtitle,
                            browsable = false,
                            icon = MenuIconKind.ITEM_SONG,
                        )
                    )
                }
                items
            }

            else -> emptyList()
        }
    }

    fun resolveMediaId(
        mediaId: String,
        carMenu: CarMenuResult?,
        customPresets: List<CustomPreset> = emptyList(),
        standardPresets: List<CustomPreset> = CustomPreset.defaultStandardPresets(),
    ): RollRequest? {
        if (mediaId == SETUP_REQUIRED_ID || mediaId == CUSTOM_EMPTY_ID || mediaId == STANDARD_EMPTY_ID) return null
        if (mediaId.startsWith("custom:")) {
            val id = mediaId.removePrefix("custom:")
            return customPresets.firstOrNull { it.id == id }?.toRollRequest()
        }
        if (mediaId.startsWith("std:")) {
            val id = mediaId.removePrefix("std:")
            return standardPresets.firstOrNull { it.id == id }?.toRollRequest()
        }
        val parts = mediaId.split(":")
        return when (parts.firstOrNull()) {
            "spin" -> {
                val source = parts.getOrNull(1) ?: "library"
                val mode = parts.getOrNull(2) ?: "any"
                if (source == "library" && mode == "any") {
                    RollRequest(source = "song", mode = "any")
                } else {
                    RollRequest(source = source, mode = mode)
                }
            }
            "spin_decade" -> {
                val source = parts.getOrNull(1) ?: "library"
                val mode = parts.getOrNull(2) ?: "any"
                val decade = parts.getOrNull(3)?.toIntOrNull()
                RollRequest(
                    source = source,
                    mode = mode,
                    decades = if (decade != null) listOf(decade) else emptyList(),
                )
            }
            "forgotten_track" -> {
                val index = parts.getOrNull(1)?.toIntOrNull() ?: return null
                val track = carMenu?.forgottenFavorites?.getOrNull(index) ?: return null
                RollRequest(
                    source = "forgotten",
                    spotifyUri = track.spotifyUri,
                    title = track.trackName,
                    artist = track.artistName,
                    artworkUrl = track.artworkUrl,
                )
            }
            else -> null
        }
    }

    fun resolveVoiceQuery(
        query: String?,
        customPresets: List<CustomPreset> = emptyList(),
    ): RollRequest {
        val text = query.orEmpty().trim().lowercase()
        if (text.isEmpty()) return RollRequest(source = "library", mode = "any")

        val matchedPreset = customPresets.firstOrNull { preset ->
            val name = preset.title.trim().lowercase()
            name.length >= 3 && (text.contains(name) || (text.length >= 3 && name.contains(text)))
        }
        if (matchedPreset != null) {
            return matchedPreset.toRollRequest()
        }

        val decadeMatch = Regex("""\b(19[5-9]0|20[0-2]0|50|60|70|80|90|00|10|20)s?\b""").find(text)
        val parsedDecade = decadeMatch?.groupValues?.getOrNull(1)?.let { digits ->
            when (digits.length) {
                4 -> digits.toIntOrNull()
                2 -> {
                    val num = digits.toIntOrNull()
                    if (num != null) {
                        if (num <= 29) 2000 + num else 1900 + num
                    } else null
                }
                else -> null
            }
        }
        val parsedGenres = CustomPreset.AVAILABLE_GENRES.filter { g ->
            text.contains(g.lowercase())
        }

        return when {
            text.contains("daily") || text.contains("today") -> RollRequest(source = "daily")
            text.contains("time capsule") || text.contains("on this day") -> RollRequest(
                source = "on_this_day",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("gig prep") || text.contains("upcoming gig") -> RollRequest(
                source = "gig_prep",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("bbc") || text.contains("6 music") -> RollRequest(
                source = "bbc_6music",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("friend") || text.contains("recommend") -> RollRequest(
                source = "friends_recs",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("heavy") || text.contains("most played") -> RollRequest(
                source = "history",
                mode = "heavy",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("one-hit") || text.contains("one hit") || text.contains("hidden gem") -> RollRequest(
                source = "history",
                mode = "hidden_gems",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("recent obsession") -> RollRequest(
                source = "history",
                mode = "recent",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("forgotten") || text.contains("rediscover") -> RollRequest(
                source = "forgotten",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("rough trade") -> RollRequest(
                source = "rough_trade",
                mode = if (text.contains("unplayed")) "unplayed" else "any",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("1001") -> RollRequest(
                source = "1001",
                mode = if (text.contains("unplayed")) "unplayed" else "any",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("song") || text.contains("track") || text.contains("single") -> RollRequest(
                source = "song",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("unplayed") -> RollRequest(
                source = "library",
                mode = "unplayed",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            text.contains("least") -> RollRequest(
                source = "library",
                mode = "least",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
            else -> RollRequest(
                source = "library",
                mode = "any",
                decades = listOfNotNull(parsedDecade),
                genres = parsedGenres,
            )
        }
    }
}
