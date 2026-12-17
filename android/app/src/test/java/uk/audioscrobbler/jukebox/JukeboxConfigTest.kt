package uk.audioscrobbler.jukebox

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class JukeboxConfigTest {

    @Test
    fun normalizeBaseUrl_acceptsHttpsAndStripsTrailingSlashes() {
        assertEquals(
            "https://audio-scrobbler.example",
            JukeboxConfig.normalizeBaseUrl("  https://audio-scrobbler.example/  ")
        )
    }

    @Test
    fun normalizeBaseUrl_allowsLocalhostHttpForDev() {
        assertEquals(
            "http://127.0.0.1:8000",
            JukeboxConfig.normalizeBaseUrl("http://127.0.0.1:8000/")
        )
        assertEquals(
            "http://10.0.2.2:8000",
            JukeboxConfig.normalizeBaseUrl("http://10.0.2.2:8000")
        )
    }

    @Test
    fun normalizeBaseUrl_rejectsRemoteHttpAndEmpty() {
        assertThrows(IllegalArgumentException::class.java) {
            JukeboxConfig.normalizeBaseUrl("http://example.com")
        }
        assertThrows(IllegalArgumentException::class.java) {
            JukeboxConfig.normalizeBaseUrl("   ")
        }
    }
}
