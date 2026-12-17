package uk.audioscrobbler.jukebox

import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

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
}
