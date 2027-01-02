package uk.audioscrobbler.jukebox

import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Process
import java.security.MessageDigest

object MediaCallerValidator {

    /**
     * Release signing-certificate SHA-256 digests (lowercase hex, no colons)
     * for trusted Android Auto / Google Assistant media browser clients.
     */
    private val TRUSTED_PACKAGE_CERTS: Map<String, Set<String>> = mapOf(
        // Android Auto
        "com.google.android.projection.gearhead" to setOf(
            "fdb00c43dbde8b51cb312aa81d3b5fa17713adb94b28f598d77f8eb89daceedf",
        ),
        // Google App / Assistant
        "com.google.android.googlequicksearchbox" to setOf(
            "f0fd6c5b410f25cb25c3b53346c8972fae30f8ee7411df910480ad6b2d60db83",
        ),
        // Wear OS
        "com.google.android.wearable.app" to setOf(
            "85cd5973541be6f477d847a0bcc6aa2527684b819cd5968529664cb07157b6fe",
        ),
    )

    fun isAllowedCaller(context: Context, clientPackageName: String, clientUid: Int): Boolean {
        val ownUid = Process.myUid()
        if (clientUid == ownUid && clientPackageName == context.packageName) {
            return true
        }
        if (clientUid == Process.SYSTEM_UID) {
            return true
        }

        val pm = context.packageManager
        val uidPackages = pm.getPackagesForUid(clientUid)?.toSet().orEmpty()
        if (clientPackageName !in uidPackages) {
            return false
        }

        val callerCerts = getPackageCertSha256s(pm, clientPackageName)
        if (callerCerts.isEmpty()) {
            return false
        }
        val platformCerts = getPackageCertSha256s(pm, "android")

        return isAllowedCaller(
            clientPackageName = clientPackageName,
            clientUid = clientUid,
            ownPackageName = context.packageName,
            ownUid = ownUid,
            callerCertSha256s = callerCerts,
            platformCertSha256s = platformCerts,
        )
    }

    internal fun isAllowedCaller(
        clientPackageName: String,
        clientUid: Int,
        ownPackageName: String,
        ownUid: Int,
        callerCertSha256s: Set<String>,
        platformCertSha256s: Set<String>,
    ): Boolean {
        if (clientUid == ownUid && clientPackageName == ownPackageName) {
            return true
        }
        if (clientUid == Process.SYSTEM_UID) {
            return true
        }
        if (callerCertSha256s.isEmpty()) {
            return false
        }
        val normalizedCaller = callerCertSha256s.map { normalizeHex(it) }.toSet()
        val normalizedPlatform = platformCertSha256s.map { normalizeHex(it) }.toSet()
        if (normalizedPlatform.isNotEmpty() && normalizedCaller.any { it in normalizedPlatform }) {
            return true
        }
        val allowedForPkg = TRUSTED_PACKAGE_CERTS[clientPackageName] ?: return false
        return normalizedCaller.any { it in allowedForPkg }
    }

    private fun getPackageCertSha256s(pm: PackageManager, packageName: String): Set<String> {
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val info = pm.getPackageInfo(packageName, PackageManager.GET_SIGNING_CERTIFICATES)
                val signingInfo = info.signingInfo ?: return emptySet()
                val signers = if (signingInfo.hasMultipleSigners()) {
                    signingInfo.apkContentsSigners
                } else {
                    signingInfo.signingCertificateHistory
                }
                signers.map { sha256Hex(it.toByteArray()) }.toSet()
            } else {
                @Suppress("DEPRECATION")
                val info = pm.getPackageInfo(packageName, PackageManager.GET_SIGNATURES)
                @Suppress("DEPRECATION")
                info.signatures?.map { sha256Hex(it.toByteArray()) }?.toSet().orEmpty()
            }
        } catch (_: Exception) {
            emptySet()
        }
    }

    internal fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return digest.joinToString("") { "%02x".format(it) }
    }

    private fun normalizeHex(hex: String): String =
        hex.replace(":", "").trim().lowercase()
}
