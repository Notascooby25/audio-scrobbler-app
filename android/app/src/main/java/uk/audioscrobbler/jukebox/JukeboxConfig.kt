package uk.audioscrobbler.jukebox

import java.net.URI

data class JukeboxConfig(
    val serverUrl: String = "",
    val jukeboxToken: String = "",
    val cfClientId: String = "",
    val cfClientSecret: String = "",
) {
    fun isConfigured(): Boolean = serverUrl.isNotBlank() && jukeboxToken.isNotBlank()

    companion object {
        private val LOCAL_HTTP_HOSTS = setOf("127.0.0.1", "10.0.2.2", "localhost")

        fun normalizeBaseUrl(raw: String): String {
            val trimmed = raw.trim().trimEnd('/')
            if (trimmed.isEmpty()) {
                throw IllegalArgumentException("Enter your server URL first.")
            }
            val uri = try {
                URI(trimmed)
            } catch (_: Exception) {
                throw IllegalArgumentException("Server URL is not a valid web address.")
            }
            val scheme = uri.scheme?.lowercase() ?: ""
            val host = uri.host?.lowercase() ?: ""
            if (host.isEmpty()) {
                throw IllegalArgumentException("Server URL must include a host name.")
            }
            if (!uri.rawUserInfo.isNullOrEmpty()) {
                throw IllegalArgumentException("Server URL must not include a username or password.")
            }
            if (scheme != "https" && !(scheme == "http" && host in LOCAL_HTTP_HOSTS)) {
                throw IllegalArgumentException("Server URL must start with https://")
            }
            val cleanedPath = (uri.path ?: "")
                .trimEnd('/')
                .replace(JUKEBOX_PATH_SUFFIX_REGEX, "")
                .replace(WEB_ROUTE_PATH_REGEX, "")
                .trimEnd('/')
            return URI(
                scheme,
                null,
                host,
                uri.port,
                cleanedPath.ifEmpty { null },
                null,
                null,
            ).toString().trimEnd('/')
        }

        private val JUKEBOX_PATH_SUFFIX_REGEX = Regex("(?i)/jukebox(?:/.*)?$")
        private val WEB_ROUTE_PATH_REGEX = Regex(
            "(?i)^/(?:settings|play|connect|library|gigs|reports|profile|following|changelog|overview|setlists)(?:/.*)?$"
        )
    }
}
