package uk.audioscrobbler.jukebox

import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.io.IOException
import java.net.URI
import java.util.concurrent.TimeUnit

data class AppUpdateInfo(
    val versionCode: Int,
    val versionName: String,
    val commit: String,
    val apkUrl: String,
    val releaseUrl: String,
)

sealed class UpdateCheckResult {
    data class UpdateAvailable(val info: AppUpdateInfo) : UpdateCheckResult()
    data class UpToDate(val currentVersionCode: Int, val latestVersionCode: Int) : UpdateCheckResult()
    data class Failed(val reason: String) : UpdateCheckResult()
}

class AppUpdateChecker(
    private val httpClient: OkHttpClient = defaultClient(),
    private val versionJsonUrl: String = DEFAULT_VERSION_JSON_URL,
) {

    fun checkForUpdate(currentVersionCode: Int): UpdateCheckResult {
        val request = Request.Builder()
            .url(versionJsonUrl)
            .header("Accept", "application/json")
            .header("Cache-Control", "no-cache")
            .get()
            .build()

        val response = try {
            httpClient.newCall(request).execute()
        } catch (exc: IOException) {
            return UpdateCheckResult.Failed(exc.message ?: "Could not reach GitHub.")
        }

        return response.use { res ->
            if (!res.isSuccessful) {
                return@use UpdateCheckResult.Failed("GitHub returned HTTP ${res.code}.")
            }
            val rawBody = res.body?.string().orEmpty()
            parseVersionPayload(rawBody, currentVersionCode)
        }
    }

    companion object {
        const val REPO_OWNER = "Notascooby25"
        const val REPO_NAME = "audio-scrobbler-app"
        const val RELEASE_TAG = "android-latest"
        const val DEFAULT_RELEASE_URL =
            "https://github.com/$REPO_OWNER/$REPO_NAME/releases/tag/$RELEASE_TAG"
        const val DEFAULT_APK_URL =
            "https://github.com/$REPO_OWNER/$REPO_NAME/releases/download/$RELEASE_TAG/ScrobblerJukebox.apk"
        const val DEFAULT_VERSION_JSON_URL =
            "https://github.com/$REPO_OWNER/$REPO_NAME/releases/download/$RELEASE_TAG/version.json"

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .followRedirects(true)
            .followSslRedirects(true)
            .build()

        fun parseVersionPayload(rawBody: String, currentVersionCode: Int): UpdateCheckResult {
            val json = try {
                JSONObject(rawBody)
            } catch (_: Exception) {
                return UpdateCheckResult.Failed("Invalid update metadata.")
            }

            val remoteCode = json.optInt("versionCode", 0)
            if (remoteCode <= 0) {
                return UpdateCheckResult.Failed("Update metadata missing versionCode.")
            }

            val versionName = json.optString("versionName", "").trim().ifEmpty { "latest" }
            val commit = json.optString("commit", "").trim()
            val apkUrl = sanitizeGithubReleaseUrl(json.optString("apkUrl", ""), DEFAULT_APK_URL)
            val releaseUrl = sanitizeGithubReleaseUrl(json.optString("releaseUrl", ""), DEFAULT_RELEASE_URL)

            return if (remoteCode > currentVersionCode) {
                UpdateCheckResult.UpdateAvailable(
                    AppUpdateInfo(
                        versionCode = remoteCode,
                        versionName = versionName,
                        commit = commit,
                        apkUrl = apkUrl,
                        releaseUrl = releaseUrl,
                    )
                )
            } else {
                UpdateCheckResult.UpToDate(
                    currentVersionCode = currentVersionCode,
                    latestVersionCode = remoteCode,
                )
            }
        }

        fun sanitizeGithubReleaseUrl(rawUrl: String?, fallback: String): String {
            val trimmed = rawUrl?.trim().orEmpty()
            if (trimmed.isEmpty()) return fallback
            val uri = try {
                URI(trimmed).normalize()
            } catch (_: Exception) {
                return fallback
            }
            val scheme = uri.scheme?.lowercase() ?: ""
            val host = uri.host?.lowercase() ?: ""
            val path = uri.path.orEmpty()
            if (scheme != "https" || !uri.rawUserInfo.isNullOrEmpty()) {
                return fallback
            }
            val isRepoGithubUrl = host == "github.com" &&
                path.startsWith("/$REPO_OWNER/$REPO_NAME/")
            val isGithubAssetHost = host == "objects.githubusercontent.com" ||
                host == "release-assets.githubusercontent.com"
            return if (isRepoGithubUrl || isGithubAssetHost) trimmed else fallback
        }
    }
}
