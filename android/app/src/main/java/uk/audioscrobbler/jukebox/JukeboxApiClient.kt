package uk.audioscrobbler.jukebox

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

data class RollRequest(
    val source: String = "library",
    val mode: String = "any",
    val queueOrder: String = "random",
    val decades: List<Int> = emptyList(),
    val years: List<Int> = emptyList(),
    val genres: List<String> = emptyList(),
    val spotifyUri: String? = null,
    val title: String? = null,
    val artist: String? = null,
    val artworkUrl: String? = null,
)

data class PreviewSampleItem(
    val title: String,
    val artist: String,
    val year: Int?,
)

data class PreviewResult(
    val source: String,
    val kind: String,
    val matchCount: Int,
    val sample: List<PreviewSampleItem>,
)

data class RollResult(
    val status: String,
    val source: String,
    val kind: String,
    val title: String,
    val artist: String,
    val album: String?,
    val artworkUrl: String?,
    val spotifyUri: String,
)

data class DailyPickItem(
    val title: String,
    val artist: String,
    val artworkUrl: String?,
    val spotifyUri: String?,
)

data class ForgottenTrackItem(
    val trackName: String,
    val artistName: String,
    val albumName: String?,
    val artworkUrl: String?,
    val playCount: Int,
    val contextBadge: String,
    val spotifyUri: String?,
)

data class NextGigItem(
    val artistName: String,
    val venueName: String,
    val city: String,
    val eventDate: String,
)

data class CarMenuResult(
    val dailyPick: DailyPickItem?,
    val forgottenFavorites: List<ForgottenTrackItem>,
    val nextGig: NextGigItem? = null,
)

class JukeboxApiException(
    val statusCode: Int,
    override val message: String,
) : IOException(message)

class JukeboxApiClient(
    private val httpClient: OkHttpClient = defaultClient(),
) {

    fun fetchCarMenu(config: JukeboxConfig): CarMenuResult {
        val baseUrl = requireBaseUrl(config)
        val token = requireToken(config)

        val request = buildBaseRequest("$baseUrl/jukebox/car-menu", token, config)
            .get()
            .build()

        val bodyText = executeRequest(request)
        val json = parseJsonObject(bodyText)

        val dailyObj = json.optJSONObject("daily_pick")
        val dailyPick = if (dailyObj != null) {
            DailyPickItem(
                title = dailyObj.optString("title", ""),
                artist = dailyObj.optString("artist", ""),
                artworkUrl = dailyObj.optString("artwork_url", "").ifBlank { null },
                spotifyUri = dailyObj.optString("spotify_uri", "").ifBlank { null },
            )
        } else {
            null
        }

        val forgottenArray = json.optJSONArray("forgotten_favorites") ?: JSONArray()
        val forgotten = mutableListOf<ForgottenTrackItem>()
        for (i in 0 until forgottenArray.length()) {
            val item = forgottenArray.optJSONObject(i) ?: continue
            forgotten.add(
                ForgottenTrackItem(
                    trackName = item.optString("track_name", ""),
                    artistName = item.optString("artist_name", ""),
                    albumName = item.optString("album_name", "").ifBlank { null },
                    artworkUrl = item.optString("artwork_url", "").ifBlank { null },
                    playCount = item.optInt("play_count", 0),
                    contextBadge = item.optString("context_badge", ""),
                    spotifyUri = item.optString("spotify_uri", "").ifBlank { null },
                )
            )
        }

        val nextGigObj = json.optJSONObject("next_gig")
        val nextGig = if (nextGigObj != null && nextGigObj.optString("artist_name", "").isNotBlank()) {
            NextGigItem(
                artistName = nextGigObj.optString("artist_name", ""),
                venueName = nextGigObj.optString("venue_name", ""),
                city = nextGigObj.optString("city", ""),
                eventDate = nextGigObj.optString("event_date", ""),
            )
        } else {
            null
        }

        return CarMenuResult(dailyPick = dailyPick, forgottenFavorites = forgotten, nextGig = nextGig)
    }

    fun previewSelection(config: JukeboxConfig, rollRequest: RollRequest): PreviewResult {
        val baseUrl = requireBaseUrl(config)
        val token = requireToken(config)
        val payload = buildRollPayload(rollRequest)
        val requestBody = payload.toString().toRequestBody(JSON_MEDIA_TYPE)
        val request = buildBaseRequest("$baseUrl/jukebox/preview", token, config)
            .post(requestBody)
            .build()

        val bodyText = executeRequest(request)
        val json = parseJsonObject(bodyText)
        val sampleArray = json.optJSONArray("sample") ?: JSONArray()
        val sample = mutableListOf<PreviewSampleItem>()
        for (i in 0 until sampleArray.length()) {
            val item = sampleArray.optJSONObject(i) ?: continue
            val yr = if (item.has("year") && !item.isNull("year")) item.optInt("year", 0) else 0
            sample.add(
                PreviewSampleItem(
                    title = item.optString("title", ""),
                    artist = item.optString("artist", ""),
                    year = if (yr > 0) yr else null,
                )
            )
        }
        return PreviewResult(
            source = json.optString("source", rollRequest.source),
            kind = json.optString("kind", "album"),
            matchCount = json.optInt("match_count", 0),
            sample = sample,
        )
    }

    fun rollAndPlay(config: JukeboxConfig, rollRequest: RollRequest): RollResult {
        val baseUrl = requireBaseUrl(config)
        val token = requireToken(config)

        val payload = buildRollPayload(rollRequest)

        val requestBody = payload.toString().toRequestBody(JSON_MEDIA_TYPE)
        val request = buildBaseRequest("$baseUrl/jukebox/roll-and-play", token, config)
            .post(requestBody)
            .build()

        val bodyText = executeRequest(request)
        val json = parseJsonObject(bodyText)

        return RollResult(
            status = json.optString("status", "playing"),
            source = json.optString("source", rollRequest.source),
            kind = json.optString("kind", "album"),
            title = json.optString("title", "Unknown title"),
            artist = json.optString("artist", ""),
            album = json.optString("album", "").ifBlank { null },
            artworkUrl = json.optString("artwork_url", "").ifBlank { null },
            spotifyUri = json.optString("spotify_uri", ""),
        )
    }

    private fun buildRollPayload(rollRequest: RollRequest): JSONObject {
        return JSONObject().apply {
            put("source", rollRequest.source)
            put("mode", rollRequest.mode)
            if (rollRequest.queueOrder.isNotBlank() && rollRequest.queueOrder != "random") {
                put("queue_order", rollRequest.queueOrder)
            }
            if (rollRequest.decades.isNotEmpty()) {
                put("decades", JSONArray(rollRequest.decades))
            }
            if (rollRequest.years.isNotEmpty()) {
                put("years", JSONArray(rollRequest.years))
            }
            if (rollRequest.genres.isNotEmpty()) {
                put("genres", JSONArray(rollRequest.genres))
            }
            if (!rollRequest.spotifyUri.isNullOrBlank()) {
                put("spotify_uri", rollRequest.spotifyUri)
            }
            if (!rollRequest.title.isNullOrBlank()) {
                put("title", rollRequest.title)
            }
            if (!rollRequest.artist.isNullOrBlank()) {
                put("artist", rollRequest.artist)
            }
            if (!rollRequest.artworkUrl.isNullOrBlank()) {
                put("artwork_url", rollRequest.artworkUrl)
            }
        }
    }

    private fun requireBaseUrl(config: JukeboxConfig): String {
        return try {
            JukeboxConfig.normalizeBaseUrl(config.serverUrl)
        } catch (exc: IllegalArgumentException) {
            throw JukeboxApiException(0, exc.message ?: "Invalid server URL.")
        }
    }

    private fun requireToken(config: JukeboxConfig): String {
        val token = config.jukeboxToken.trim()
        if (token.isEmpty()) {
            throw JukeboxApiException(401, "Add your jbx_ shortcut token in the phone app first.")
        }
        return token
    }

    private fun buildBaseRequest(url: String, token: String, config: JukeboxConfig): Request.Builder {
        val builder = Request.Builder()
            .url(url)
            .header("X-Jukebox-Token", token)
            .header("Accept", "application/json")
        if (config.cfClientId.isNotBlank() && config.cfClientSecret.isNotBlank()) {
            builder.header("CF-Access-Client-Id", config.cfClientId.trim())
            builder.header("CF-Access-Client-Secret", config.cfClientSecret.trim())
        }
        return builder
    }

    private fun executeRequest(request: Request): String {
        val response = try {
            httpClient.newCall(request).execute()
        } catch (exc: IOException) {
            throw JukeboxApiException(0, "Network error: ${exc.message ?: "could not reach server"}")
        }

        response.use { res ->
            val contentType = res.header("Content-Type").orEmpty().lowercase()
            val location = res.header("Location").orEmpty().lowercase()
            val body = res.body?.string().orEmpty()

            if (res.code in 300..399 && location.contains("cloudflareaccess")) {
                throw JukeboxApiException(
                    403,
                    "Cloudflare Access blocked this request. Add your Service Token ID and Secret in the phone app."
                )
            }

            if (contentType.contains("text/html") || body.trimStart().startsWith("<!DOCTYPE html", ignoreCase = true) || body.trimStart().startsWith("<html", ignoreCase = true)) {
                throw JukeboxApiException(
                    res.code,
                    "Received a login/HTML page instead of JSON. Check your Server URL and Cloudflare Access headers."
                )
            }

            if (!res.isSuccessful) {
                val rawDetail = extractDetail(body)
                val detail = if (res.code == 404 && (rawDetail == null || rawDetail.equals("Not Found", ignoreCase = true))) {
                    "Endpoint not found (HTTP 404). Make sure Server URL is your site root (without /jukebox/roll-and-play) and your backend is up to date."
                } else {
                    rawDetail ?: "Server returned HTTP ${res.code}"
                }
                throw JukeboxApiException(res.code, detail)
            }
            return body
        }
    }

    private fun parseJsonObject(raw: String): JSONObject {
        return try {
            JSONObject(raw)
        } catch (_: Exception) {
            throw JukeboxApiException(502, "Unexpected response from server.")
        }
    }

    private fun extractDetail(raw: String): String? {
        return try {
            val obj = JSONObject(raw)
            obj.optString("detail", "").ifBlank { null }
        } catch (_: Exception) {
            null
        }
    }

    companion object {
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(25, TimeUnit.SECONDS)
            .writeTimeout(15, TimeUnit.SECONDS)
            .followRedirects(false)
            .followSslRedirects(false)
            .build()
    }
}
