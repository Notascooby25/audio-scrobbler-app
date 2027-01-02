package uk.audioscrobbler.jukebox

import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okio.Buffer
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.file.Files

class AppUpdateCheckerTest {

    private lateinit var server: MockWebServer
    private lateinit var checker: AppUpdateChecker

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        checker = AppUpdateChecker(versionJsonUrl = server.url("/version.json").toString())
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun checkForUpdate_returnsUpdateAvailableWhenRemoteVersionCodeIsHigher() {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody(
                    """
                    {
                      "versionCode": 9,
                      "versionName": "0.67.0",
                      "commit": "abc1234",
                      "apkUrl": "https://github.com/Notascooby25/audio-scrobbler-app/releases/download/android-latest/ScrobblerJukebox.apk",
                      "releaseUrl": "https://github.com/Notascooby25/audio-scrobbler-app/releases/tag/android-latest"
                    }
                    """.trimIndent()
                )
        )

        val result = checker.checkForUpdate(currentVersionCode = 5)
        val recorded = server.takeRequest()
        assertEquals("GET", recorded.method)
        assertNull(recorded.getHeader("X-Jukebox-Token"))
        assertNull(recorded.getHeader("CF-Access-Client-Id"))
        assertNull(recorded.getHeader("CF-Access-Client-Secret"))

        assertTrue(result is UpdateCheckResult.UpdateAvailable)
        val info = (result as UpdateCheckResult.UpdateAvailable).info
        assertEquals(9, info.versionCode)
        assertEquals("0.67.0", info.versionName)
        assertEquals("abc1234", info.commit)
        assertEquals(AppUpdateChecker.DEFAULT_APK_URL, info.apkUrl)
        assertEquals(AppUpdateChecker.DEFAULT_RELEASE_URL, info.releaseUrl)
    }

    @Test
    fun checkForUpdate_returnsUpToDateWhenVersionMatchesOrIsNewer() {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody("""{"versionCode": 5, "versionName": "0.66.0"}""")
        )

        val result = checker.checkForUpdate(currentVersionCode = 5)
        assertTrue(result is UpdateCheckResult.UpToDate)
        val upToDate = result as UpdateCheckResult.UpToDate
        assertEquals(5, upToDate.currentVersionCode)
        assertEquals(5, upToDate.latestVersionCode)
    }

    @Test
    fun checkForUpdate_followsRedirectsToAssetHost() {
        server.enqueue(
            MockResponse()
                .setResponseCode(302)
                .setHeader("Location", server.url("/redirected-version.json").toString())
        )
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/json")
                .setBody("""{"versionCode": 12, "versionName": "0.68.0"}""")
        )

        val result = checker.checkForUpdate(currentVersionCode = 4)
        assertTrue(result is UpdateCheckResult.UpdateAvailable)
        assertEquals(12, (result as UpdateCheckResult.UpdateAvailable).info.versionCode)
    }

    @Test
    fun checkForUpdate_handlesHttpErrorsAndMalformedJsonGracefully() {
        server.enqueue(MockResponse().setResponseCode(404))
        val notFound = checker.checkForUpdate(currentVersionCode = 4)
        assertTrue(notFound is UpdateCheckResult.Failed)

        server.enqueue(MockResponse().setResponseCode(200).setBody("not-json"))
        val badJson = checker.checkForUpdate(currentVersionCode = 4)
        assertTrue(badJson is UpdateCheckResult.Failed)
    }

    @Test
    fun sanitizeGithubReleaseUrl_rejectsNonGithubOrInsecureUrls() {
        val evil = AppUpdateChecker.sanitizeGithubReleaseUrl(
            "https://evil.example.com/malware.apk",
            AppUpdateChecker.DEFAULT_APK_URL,
        )
        assertEquals(AppUpdateChecker.DEFAULT_APK_URL, evil)

        val httpUrl = AppUpdateChecker.sanitizeGithubReleaseUrl(
            "http://github.com/Notascooby25/audio-scrobbler-app/releases/tag/android-latest",
            AppUpdateChecker.DEFAULT_RELEASE_URL,
        )
        assertEquals(AppUpdateChecker.DEFAULT_RELEASE_URL, httpUrl)

        val otherRepo = AppUpdateChecker.sanitizeGithubReleaseUrl(
            "https://github.com/someone-else/other-repo/releases/download/v1/app.apk",
            AppUpdateChecker.DEFAULT_APK_URL,
        )
        assertEquals(AppUpdateChecker.DEFAULT_APK_URL, otherRepo)

        val traversalUrl = AppUpdateChecker.sanitizeGithubReleaseUrl(
            "https://github.com/Notascooby25/audio-scrobbler-app/../../someone-else/evil/releases/download/v1/app.apk",
            AppUpdateChecker.DEFAULT_APK_URL,
        )
        assertEquals(AppUpdateChecker.DEFAULT_APK_URL, traversalUrl)

        val validAsset = "https://objects.githubusercontent.com/github-production-release-asset/12345"
        assertEquals(
            validAsset,
            AppUpdateChecker.sanitizeGithubReleaseUrl(validAsset, AppUpdateChecker.DEFAULT_APK_URL),
        )
    }

    @Test
    fun downloadApk_writesValidApkAndReportsProgress() {
        val apkBytes = byteArrayOf(0x50, 0x4B, 0x03, 0x04, 0x14, 0x00, 0x01, 0x02)
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/vnd.android.package-archive")
                .setBody(Buffer().write(apkBytes))
        )

        val tempDir = Files.createTempDirectory("apk-download-ok").toFile()
        try {
            val destFile = File(tempDir, "updates/ScrobblerJukebox.apk")
            val progressUpdates = mutableListOf<Pair<Long, Long>>()
            val result = checker.downloadApk(
                rawUrl = server.url("/ScrobblerJukebox.apk").toString(),
                destFile = destFile,
                enforceTrustedHost = false,
            ) { downloaded, total ->
                progressUpdates.add(downloaded to total)
            }

            assertTrue(result is ApkDownloadResult.Success)
            val success = result as ApkDownloadResult.Success
            assertEquals(apkBytes.size.toLong(), success.bytesDownloaded)
            assertTrue(destFile.exists())
            assertArrayEquals(apkBytes, destFile.readBytes())
            assertFalse(File(destFile.parentFile, "${destFile.name}.part").exists())
            assertTrue(progressUpdates.isNotEmpty())
            assertEquals(apkBytes.size.toLong(), progressUpdates.last().first)
        } finally {
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun downloadApk_rejectsNonApkHtmlPayload() {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "text/html")
                .setBody("<html><body>Not an APK</body></html>")
        )

        val tempDir = Files.createTempDirectory("apk-download-html").toFile()
        try {
            val destFile = File(tempDir, "updates/ScrobblerJukebox.apk")
            val result = checker.downloadApk(
                rawUrl = server.url("/ScrobblerJukebox.apk").toString(),
                destFile = destFile,
                enforceTrustedHost = false,
            )
            assertTrue(result is ApkDownloadResult.Failed)
            assertFalse(destFile.exists())
            assertFalse(File(destFile.parentFile, "${destFile.name}.part").exists())
        } finally {
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun downloadApk_rejectsHttpErrorsAndClearsTempFiles() {
        server.enqueue(MockResponse().setResponseCode(502))

        val tempDir = Files.createTempDirectory("apk-download-err").toFile()
        try {
            val destFile = File(tempDir, "updates/ScrobblerJukebox.apk")
            val result = checker.downloadApk(
                rawUrl = server.url("/ScrobblerJukebox.apk").toString(),
                destFile = destFile,
                enforceTrustedHost = false,
            )
            assertTrue(result is ApkDownloadResult.Failed)
            assertFalse(destFile.exists())
        } finally {
            tempDir.deleteRecursively()
        }
    }

    @Test
    fun isTrustedGithubReleaseUrl_acceptsReleaseAssetsAndRejectsOthers() {
        assertTrue(
            AppUpdateChecker.isTrustedGithubReleaseUrl(
                "https://release-assets.githubusercontent.com/github-production-release-asset/12345"
            )
        )
        assertTrue(
            AppUpdateChecker.isTrustedGithubReleaseUrl(
                "https://github.com/Notascooby25/audio-scrobbler-app/releases/download/android-latest/ScrobblerJukebox.apk"
            )
        )
        assertFalse(
            AppUpdateChecker.isTrustedGithubReleaseUrl(
                "https://attacker.example/ScrobblerJukebox.apk"
            )
        )
    }

    @Test
    fun sanitizeInitialGithubUrl_rejectsSharedAssetHostsAsInitialUrl() {
        val assetUrl = "https://objects.githubusercontent.com/github-production-release-asset/12345"
        assertFalse(AppUpdateChecker.isTrustedInitialGithubUrl(assetUrl))
        assertEquals(
            AppUpdateChecker.DEFAULT_APK_URL,
            AppUpdateChecker.sanitizeInitialGithubUrl(assetUrl, AppUpdateChecker.DEFAULT_APK_URL),
        )
    }

    @Test
    fun downloadApk_verifiesExpectedSha256() {
        val apkBytes = byteArrayOf(0x50, 0x4B, 0x03, 0x04, 0x14, 0x00, 0x01, 0x02)
        val expectedSha = java.security.MessageDigest.getInstance("SHA-256")
            .digest(apkBytes)
            .joinToString("") { "%02x".format(it) }

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/vnd.android.package-archive")
                .setBody(Buffer().write(apkBytes))
        )
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setHeader("Content-Type", "application/vnd.android.package-archive")
                .setBody(Buffer().write(apkBytes))
        )

        val tempDir = Files.createTempDirectory("apk-download-sha").toFile()
        try {
            val destFile = File(tempDir, "updates/ScrobblerJukebox.apk")
            val badResult = checker.downloadApk(
                rawUrl = server.url("/ScrobblerJukebox.apk").toString(),
                destFile = destFile,
                expectedSha256 = "0".repeat(64),
                enforceTrustedHost = false,
            )
            assertTrue(badResult is ApkDownloadResult.Failed)
            assertFalse(destFile.exists())

            val okResult = checker.downloadApk(
                rawUrl = server.url("/ScrobblerJukebox.apk").toString(),
                destFile = destFile,
                expectedSha256 = expectedSha,
                enforceTrustedHost = false,
            )
            assertTrue(okResult is ApkDownloadResult.Success)
            assertTrue(destFile.exists())
        } finally {
            tempDir.deleteRecursively()
        }
    }
}
