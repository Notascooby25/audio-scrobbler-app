package uk.audioscrobbler.jukebox

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.net.URI
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

data class AppUpdateInfo(
    val versionCode: Int,
    val versionName: String,
    val commit: String,
    val apkUrl: String,
    val releaseUrl: String,
    val sha256: String = "",
)

sealed class UpdateCheckResult {
    data class UpdateAvailable(val info: AppUpdateInfo) : UpdateCheckResult()
    data class UpToDate(val currentVersionCode: Int, val latestVersionCode: Int) : UpdateCheckResult()
    data class Failed(val reason: String) : UpdateCheckResult()
}

sealed class ApkDownloadResult {
    data class Success(val apkFile: File, val bytesDownloaded: Long) : ApkDownloadResult()
    data class Failed(val reason: String) : ApkDownloadResult()
}

class AppUpdateChecker(
    private val httpClient: OkHttpClient = defaultClient(),
    private val downloadHttpClient: OkHttpClient = defaultDownloadClient(),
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

    fun downloadApk(
        rawUrl: String,
        destFile: File,
        expectedSha256: String = "",
        enforceTrustedHost: Boolean = true,
        onProgress: (bytesDownloaded: Long, totalBytes: Long) -> Unit = { _, _ -> },
    ): ApkDownloadResult {
        val targetUrl = if (enforceTrustedHost) {
            sanitizeInitialGithubUrl(rawUrl, DEFAULT_APK_URL)
        } else {
            rawUrl.trim()
        }
        if (targetUrl.isEmpty()) {
            return ApkDownloadResult.Failed("Missing APK download URL.")
        }

        val request = Request.Builder()
            .url(targetUrl)
            .header("Accept", "application/vnd.android.package-archive, application/octet-stream")
            .header("Cache-Control", "no-cache")
            .get()
            .build()

        val response = try {
            downloadHttpClient.newCall(request).execute()
        } catch (exc: IOException) {
            return ApkDownloadResult.Failed(exc.message ?: "Download failed.")
        }

        return response.use { res ->
            if (!res.isSuccessful) {
                return@use ApkDownloadResult.Failed("GitHub returned HTTP ${res.code}.")
            }
            val finalUrl = res.request.url.toString()
            if (enforceTrustedHost && !isTrustedGithubReleaseUrl(finalUrl)) {
                return@use ApkDownloadResult.Failed("Blocked redirect to untrusted host.")
            }

            val body = res.body ?: return@use ApkDownloadResult.Failed("Empty APK response.")
            val totalBytes = body.contentLength()
            destFile.parentFile?.mkdirs()
            val partFile = File(destFile.parentFile, "${destFile.name}.part")
            partFile.delete()

            var downloaded = 0L
            val digest = MessageDigest.getInstance("SHA-256")
            try {
                body.byteStream().use { input ->
                    FileOutputStream(partFile).use { output ->
                        val buffer = ByteArray(16 * 1024)
                        while (true) {
                            val read = input.read(buffer)
                            if (read < 0) break
                            output.write(buffer, 0, read)
                            digest.update(buffer, 0, read)
                            downloaded += read
                            onProgress(downloaded, totalBytes)
                        }
                        output.flush()
                    }
                }
            } catch (exc: IOException) {
                partFile.delete()
                return@use ApkDownloadResult.Failed(exc.message ?: "Download interrupted.")
            }

            if (downloaded <= 0L) {
                partFile.delete()
                return@use ApkDownloadResult.Failed("Downloaded APK was empty.")
            }
            if (totalBytes > 0L && downloaded != totalBytes) {
                partFile.delete()
                return@use ApkDownloadResult.Failed(
                    "Download incomplete ($downloaded of $totalBytes bytes)."
                )
            }
            if (!hasZipMagicHeader(partFile)) {
                partFile.delete()
                return@use ApkDownloadResult.Failed("Downloaded file is not a valid APK package.")
            }

            val normalizedExpectedSha = expectedSha256.trim().lowercase()
            if (normalizedExpectedSha.isNotEmpty()) {
                val actualSha = digest.digest().joinToString("") { "%02x".format(it) }
                if (actualSha != normalizedExpectedSha) {
                    partFile.delete()
                    return@use ApkDownloadResult.Failed("Downloaded APK checksum did not match release metadata.")
                }
            }

            if (destFile.exists()) {
                destFile.delete()
            }
            if (!partFile.renameTo(destFile)) {
                partFile.copyTo(destFile, overwrite = true)
                partFile.delete()
            }
            ApkDownloadResult.Success(apkFile = destFile, bytesDownloaded = downloaded)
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

        private val SHA256_HEX_REGEX = Regex("^[0-9a-f]{64}$")

        fun defaultClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .followRedirects(true)
            .followSslRedirects(true)
            .build()

        fun defaultDownloadClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .callTimeout(180, TimeUnit.SECONDS)
            .followRedirects(true)
            .followSslRedirects(true)
            .build()

        fun hasZipMagicHeader(file: File): Boolean {
            if (!file.exists() || file.length() < 4L) return false
            return file.inputStream().use { stream ->
                val header = ByteArray(2)
                stream.read(header) == 2 && header[0] == 0x50.toByte() && header[1] == 0x4B.toByte()
            }
        }

        fun matchesInstalledAppSignature(context: Context, apkFile: File): Boolean {
            return try {
                val pm = context.packageManager
                val installedCerts = getInstalledPackageCertSha256s(pm, context.packageName)
                val archiveCerts = getArchiveCertSha256s(pm, apkFile.absolutePath)
                installedCerts.isNotEmpty() && archiveCerts.any { it in installedCerts }
            } catch (_: Exception) {
                false
            }
        }

        private fun getInstalledPackageCertSha256s(pm: PackageManager, packageName: String): Set<String> {
            return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val info = pm.getPackageInfo(packageName, PackageManager.GET_SIGNING_CERTIFICATES)
                val signingInfo = info.signingInfo ?: return emptySet()
                val signers = if (signingInfo.hasMultipleSigners()) {
                    signingInfo.apkContentsSigners
                } else {
                    signingInfo.signingCertificateHistory
                }
                signers.map { MediaCallerValidator.sha256Hex(it.toByteArray()) }.toSet()
            } else {
                @Suppress("DEPRECATION")
                val info = pm.getPackageInfo(packageName, PackageManager.GET_SIGNATURES)
                @Suppress("DEPRECATION")
                info.signatures?.map { MediaCallerValidator.sha256Hex(it.toByteArray()) }?.toSet().orEmpty()
            }
        }

        private fun getArchiveCertSha256s(pm: PackageManager, apkPath: String): Set<String> {
            return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val info = pm.getPackageArchiveInfo(apkPath, PackageManager.GET_SIGNING_CERTIFICATES)
                    ?: return emptySet()
                val signingInfo = info.signingInfo ?: return emptySet()
                val signers = if (signingInfo.hasMultipleSigners()) {
                    signingInfo.apkContentsSigners
                } else {
                    signingInfo.signingCertificateHistory
                }
                signers.map { MediaCallerValidator.sha256Hex(it.toByteArray()) }.toSet()
            } else {
                @Suppress("DEPRECATION")
                val info = pm.getPackageArchiveInfo(apkPath, PackageManager.GET_SIGNATURES)
                    ?: return emptySet()
                @Suppress("DEPRECATION")
                info.signatures?.map { MediaCallerValidator.sha256Hex(it.toByteArray()) }?.toSet().orEmpty()
            }
        }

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
            val rawSha = json.optString("sha256", "").trim().lowercase()
            val sha256 = if (SHA256_HEX_REGEX.matches(rawSha)) rawSha else ""
            val apkUrl = sanitizeInitialGithubUrl(json.optString("apkUrl", ""), DEFAULT_APK_URL)
            val releaseUrl = sanitizeInitialGithubUrl(json.optString("releaseUrl", ""), DEFAULT_RELEASE_URL)

            return if (remoteCode > currentVersionCode) {
                UpdateCheckResult.UpdateAvailable(
                    AppUpdateInfo(
                        versionCode = remoteCode,
                        versionName = versionName,
                        commit = commit,
                        apkUrl = apkUrl,
                        releaseUrl = releaseUrl,
                        sha256 = sha256,
                    )
                )
            } else {
                UpdateCheckResult.UpToDate(
                    currentVersionCode = currentVersionCode,
                    latestVersionCode = remoteCode,
                )
            }
        }

        fun isTrustedInitialGithubUrl(rawUrl: String?): Boolean {
            val trimmed = rawUrl?.trim().orEmpty()
            if (trimmed.isEmpty()) return false
            val uri = try {
                URI(trimmed).normalize()
            } catch (_: Exception) {
                return false
            }
            val scheme = uri.scheme?.lowercase() ?: ""
            val host = uri.host?.lowercase() ?: ""
            val path = uri.path.orEmpty()
            if (scheme != "https" || !uri.rawUserInfo.isNullOrEmpty()) {
                return false
            }
            return host == "github.com" && path.startsWith("/$REPO_OWNER/$REPO_NAME/")
        }

        fun isTrustedGithubReleaseUrl(rawUrl: String?): Boolean {
            if (isTrustedInitialGithubUrl(rawUrl)) return true
            val trimmed = rawUrl?.trim().orEmpty()
            if (trimmed.isEmpty()) return false
            val uri = try {
                URI(trimmed).normalize()
            } catch (_: Exception) {
                return false
            }
            val scheme = uri.scheme?.lowercase() ?: ""
            val host = uri.host?.lowercase() ?: ""
            if (scheme != "https" || !uri.rawUserInfo.isNullOrEmpty()) {
                return false
            }
            return host == "objects.githubusercontent.com" ||
                host == "release-assets.githubusercontent.com"
        }

        fun sanitizeInitialGithubUrl(rawUrl: String?, fallback: String): String {
            val trimmed = rawUrl?.trim().orEmpty()
            return if (isTrustedInitialGithubUrl(trimmed)) trimmed else fallback
        }

        fun sanitizeGithubReleaseUrl(rawUrl: String?, fallback: String): String {
            val trimmed = rawUrl?.trim().orEmpty()
            return if (isTrustedGithubReleaseUrl(trimmed)) trimmed else fallback
        }
    }
}
