package uk.audioscrobbler.jukebox

import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class JukeboxApiClientTest {

    private lateinit var server: MockWebServer
    private lateinit var client: JukeboxApiClient

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        client = JukeboxApiClient()
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    private fun testConfig(withCf: Boolean = true): JukeboxConfig {
        val baseUrl = server.url("").toString().trimEnd('/')
        return JukeboxConfig(
            serverUrl = baseUrl,
            jukeboxToken = "jbx_test_secret",
            cfClientId = if (withCf) "cf-id-123" else "",
            cfClientSecret = if (withCf) "cf-sec-456" else "",
        )
    }

    @Test
    fun fetchCarMenu_sendsHeadersAndParsesPayload() {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(
                    """
                    {
                      "daily_pick": {
                        "title": "Blue Lines",
                        "artist": "Massive Attack",
                        "spotify_uri": "spotify:album:alb1"
                      },
                      "forgotten_favorites": [
                        {
                          "track_name": "Glory Box",
                          "artist_name": "Portishead",
                          "play_count": 10,
                          "context_badge": "10 plays · Last played Feb 2025",
                          "spotify_uri": "spotify:track:trk1"
                        }
                      ],
                      "next_gig": {
                        "artist_name": "Pulp",
                        "venue_name": "O2 Arena",
                        "city": "London",
                        "event_date": "2026-12-22"
                      }
                    }
                    """.trimIndent()
                )
        )

        val menu = client.fetchCarMenu(testConfig())
        val recorded = server.takeRequest()
        assertEquals("GET", recorded.method)
        assertEquals("/jukebox/car-menu", recorded.path)
        assertEquals("jbx_test_secret", recorded.getHeader("X-Jukebox-Token"))
        assertEquals("cf-id-123", recorded.getHeader("CF-Access-Client-Id"))
        assertEquals("cf-sec-456", recorded.getHeader("CF-Access-Client-Secret"))

        assertEquals("Blue Lines", menu.dailyPick?.title)
        assertEquals(1, menu.forgottenFavorites.size)
        assertEquals("Glory Box", menu.forgottenFavorites[0].trackName)
        assertEquals("Pulp", menu.nextGig?.artistName)
        assertEquals("2026-12-22", menu.nextGig?.eventDate)
    }

    @Test
    fun rollAndPlay_detectsCloudflareAccessRedirect() {
        server.enqueue(
            MockResponse()
                .setResponseCode(302)
                .setHeader("Location", "https://team.cloudflareaccess.com/cdn-cgi/access/login")
        )

        val exc = assertThrows(JukeboxApiException::class.java) {
            client.rollAndPlay(testConfig(withCf = false), RollRequest(source = "library"))
        }
        assertTrue(exc.message.contains("Cloudflare Access"))
    }

    @Test
    fun rollAndPlay_extractsFastApiDetailOn404() {
        server.enqueue(
            MockResponse()
                .setResponseCode(404)
                .setHeader("Content-Type", "application/json")
                .setBody("""{"detail":"No active Spotify device found. Open Spotify on your phone or car and try again."}""")
        )

        val exc = assertThrows(JukeboxApiException::class.java) {
            client.rollAndPlay(testConfig(), RollRequest(source = "daily"))
        }
        assertEquals(404, exc.statusCode)
        assertTrue(exc.message.contains("No active Spotify device"))
    }

    @Test
    fun rollAndPlay_sendsGenresAndDecadesInJsonBody() {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(
                    """
                    {
                      "status": "playing",
                      "source": "library",
                      "kind": "album",
                      "title": "True",
                      "artist": "Spandau Ballet",
                      "spotify_uri": "spotify:album:abc"
                    }
                    """.trimIndent()
                )
        )

        val result = client.rollAndPlay(
            testConfig(),
            RollRequest(
                source = "history",
                mode = "heavy",
                queueOrder = "most_played",
                decades = listOf(1980, 1990),
                genres = listOf("Pop"),
            ),
        )
        val recorded = server.takeRequest()
        val body = org.json.JSONObject(recorded.body.readUtf8())
        assertEquals("history", body.getString("source"))
        assertEquals("heavy", body.getString("mode"))
        assertEquals("most_played", body.getString("queue_order"))
        assertEquals(listOf(1980, 1990), listOf(body.getJSONArray("decades").getInt(0), body.getJSONArray("decades").getInt(1)))
        assertEquals("Pop", body.getJSONArray("genres").getString(0))
        assertEquals("True", result.title)
    }

    @Test
    fun fetchCarMenu_explainsGeneric404NotFound() {
        server.enqueue(
            MockResponse()
                .setResponseCode(404)
                .setHeader("Content-Type", "application/json")
                .setBody("""{"detail":"Not Found"}""")
        )

        val exc = assertThrows(JukeboxApiException::class.java) {
            client.fetchCarMenu(testConfig())
        }
        assertEquals(404, exc.statusCode)
        assertTrue(exc.message.contains("site root"))
        assertTrue(exc.message.contains("/jukebox/roll-and-play"))
    }

    @Test
    fun previewSelection_postsYearsAndParsesMatchCountAndSample() {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(
                    """
                    {
                      "source": "rough_trade",
                      "kind": "album",
                      "match_count": 12,
                      "sample": [
                        {"title": "Romance", "artist": "Fontaines D.C.", "year": 2024}
                      ]
                    }
                    """.trimIndent()
                )
        )

        val preview = client.previewSelection(
            testConfig(),
            RollRequest(source = "rough_trade", mode = "any", years = listOf(2024)),
        )
        val recorded = server.takeRequest()
        assertEquals("POST", recorded.method)
        assertEquals("/jukebox/preview", recorded.path)
        val body = org.json.JSONObject(recorded.body.readUtf8())
        assertEquals(2024, body.getJSONArray("years").getInt(0))
        assertEquals(12, preview.matchCount)
        assertEquals("Romance", preview.sample.first().title)
        assertEquals(2024, preview.sample.first().year)
    }
}
