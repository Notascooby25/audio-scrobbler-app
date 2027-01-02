package uk.audioscrobbler.jukebox

import android.os.Process
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MediaCallerValidatorTest {

    @Test
    fun allowsOwnAppWithMatchingUidAndPackage() {
        assertTrue(
            MediaCallerValidator.isAllowedCaller(
                clientPackageName = "uk.audioscrobbler.jukebox",
                clientUid = 10123,
                ownPackageName = "uk.audioscrobbler.jukebox",
                ownUid = 10123,
                callerCertSha256s = emptySet(),
                platformCertSha256s = emptySet(),
            )
        )
    }

    @Test
    fun allowsSystemUid() {
        assertTrue(
            MediaCallerValidator.isAllowedCaller(
                clientPackageName = "android",
                clientUid = Process.SYSTEM_UID,
                ownPackageName = "uk.audioscrobbler.jukebox",
                ownUid = 10123,
                callerCertSha256s = emptySet(),
                platformCertSha256s = emptySet(),
            )
        )
    }

    @Test
    fun allowsTrustedAndroidAutoPackageWithOfficialCert() {
        assertTrue(
            MediaCallerValidator.isAllowedCaller(
                clientPackageName = "com.google.android.projection.gearhead",
                clientUid = 10200,
                ownPackageName = "uk.audioscrobbler.jukebox",
                ownUid = 10123,
                callerCertSha256s = setOf("fdb00c43dbde8b51cb312aa81d3b5fa17713adb94b28f598d77f8eb89daceedf"),
                platformCertSha256s = setOf("aaaa"),
            )
        )
    }

    @Test
    fun allowsPlatformSignedSystemCaller() {
        assertTrue(
            MediaCallerValidator.isAllowedCaller(
                clientPackageName = "com.android.bluetooth",
                clientUid = 1002,
                ownPackageName = "uk.audioscrobbler.jukebox",
                ownUid = 10123,
                callerCertSha256s = setOf("deadbeef"),
                platformCertSha256s = setOf("deadbeef"),
            )
        )
    }

    @Test
    fun rejectsSpoofedAndroidAutoPackageWithWrongCert() {
        assertFalse(
            MediaCallerValidator.isAllowedCaller(
                clientPackageName = "com.google.android.projection.gearhead",
                clientUid = 10555,
                ownPackageName = "uk.audioscrobbler.jukebox",
                ownUid = 10123,
                callerCertSha256s = setOf("0000000000000000000000000000000000000000000000000000000000000000"),
                platformCertSha256s = setOf("aaaa"),
            )
        )
    }

    @Test
    fun rejectsUnknownThirdPartyApp() {
        assertFalse(
            MediaCallerValidator.isAllowedCaller(
                clientPackageName = "com.evil.rogueapp",
                clientUid = 10999,
                ownPackageName = "uk.audioscrobbler.jukebox",
                ownUid = 10123,
                callerCertSha256s = setOf("123456"),
                platformCertSha256s = setOf("aaaa"),
            )
        )
    }
}
