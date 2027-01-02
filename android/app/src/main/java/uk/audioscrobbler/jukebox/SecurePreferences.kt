package uk.audioscrobbler.jukebox

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

class SecurePreferences(context: Context) {

    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun saveConfig(config: JukeboxConfig) {
        prefs.edit()
            .putString(KEY_SERVER_URL, config.serverUrl.trim().trimEnd('/'))
            .putString(KEY_JUKEBOX_TOKEN_ENC, encrypt(config.jukeboxToken.trim()))
            .putString(KEY_CF_CLIENT_ID, config.cfClientId.trim())
            .putString(KEY_CF_CLIENT_SECRET_ENC, encrypt(config.cfClientSecret.trim()))
            .apply()
    }

    fun loadConfig(): JukeboxConfig {
        return JukeboxConfig(
            serverUrl = prefs.getString(KEY_SERVER_URL, "") ?: "",
            jukeboxToken = decrypt(prefs.getString(KEY_JUKEBOX_TOKEN_ENC, null)),
            cfClientId = prefs.getString(KEY_CF_CLIENT_ID, "") ?: "",
            cfClientSecret = decrypt(prefs.getString(KEY_CF_CLIENT_SECRET_ENC, null)),
        )
    }

    fun saveCustomPresets(presets: List<CustomPreset>) {
        prefs.edit()
            .putString(KEY_CUSTOM_PRESETS, CustomPreset.listToJson(CustomPreset.deduplicateById(presets)))
            .apply()
    }

    fun loadCustomPresets(): List<CustomPreset> {
        return CustomPreset.deduplicateById(CustomPreset.listFromJson(prefs.getString(KEY_CUSTOM_PRESETS, null)))
    }

    fun saveStandardPresets(presets: List<CustomPreset>) {
        val deduped = CustomPreset.deduplicateById(presets)
        val editor = prefs.edit()
            .putString(KEY_STANDARD_PRESETS, CustomPreset.listToJson(deduped))
            .putBoolean(KEY_STANDARD_PRESETS_INITIALIZED, true)
        if (!prefs.contains(KEY_KNOWN_DEFAULT_STANDARD_IDS)) {
            val knownIds = CustomPreset.defaultStandardPresets().map { it.id }.toHashSet()
            editor.putStringSet(KEY_KNOWN_DEFAULT_STANDARD_IDS, knownIds)
        }
        editor.apply()
    }

    fun markStandardPresetDeleted(presetId: String) {
        val current = prefs.getStringSet(KEY_DELETED_STANDARD_IDS, null)?.toMutableSet() ?: mutableSetOf()
        current.add(presetId)
        prefs.edit()
            .putStringSet(KEY_DELETED_STANDARD_IDS, HashSet(current))
            .apply()
    }

    fun loadStandardPresets(): List<CustomPreset> {
        val initialized = prefs.getBoolean(KEY_STANDARD_PRESETS_INITIALIZED, false)
        val saved = CustomPreset.listFromJson(prefs.getString(KEY_STANDARD_PRESETS, null))
        val customPresets = loadCustomPresets()
        val deletedIds = prefs.getStringSet(KEY_DELETED_STANDARD_IDS, null)?.toSet() ?: emptySet()
        val knownDefaultIds = if (prefs.contains(KEY_KNOWN_DEFAULT_STANDARD_IDS)) {
            prefs.getStringSet(KEY_KNOWN_DEFAULT_STANDARD_IDS, null)?.toSet() ?: emptySet()
        } else {
            null
        }
        val (reconciled, updatedKnownIds) = CustomPreset.reconcileStandardPresets(
            saved = saved,
            customPresets = customPresets,
            initialized = initialized,
            knownDefaultIds = knownDefaultIds,
            deletedIds = deletedIds,
        )
        if (initialized && (knownDefaultIds == null || updatedKnownIds != knownDefaultIds)) {
            prefs.edit()
                .putStringSet(KEY_KNOWN_DEFAULT_STANDARD_IDS, HashSet(updatedKnownIds))
                .apply()
        }
        return reconciled
    }

    fun resetStandardPresets(): List<CustomPreset> {
        val defaults = CustomPreset.defaultStandardPresets()
        val knownIds = defaults.map { it.id }.toHashSet()
        prefs.edit()
            .remove(KEY_DELETED_STANDARD_IDS)
            .putString(KEY_STANDARD_PRESETS, CustomPreset.listToJson(defaults))
            .putBoolean(KEY_STANDARD_PRESETS_INITIALIZED, true)
            .putStringSet(KEY_KNOWN_DEFAULT_STANDARD_IDS, knownIds)
            .apply()
        return defaults
    }

    fun getDismissedUpdateVersionCode(): Int {
        return prefs.getInt(KEY_DISMISSED_UPDATE_VERSION_CODE, 0)
    }

    fun setDismissedUpdateVersionCode(versionCode: Int) {
        prefs.edit()
            .putInt(KEY_DISMISSED_UPDATE_VERSION_CODE, versionCode)
            .apply()
    }

    private fun getOrCreateKey(): SecretKey {
        val keyStore = KeyStore.getInstance(KEYSTORE_PROVIDER).apply { load(null) }
        val existing = keyStore.getKey(KEY_ALIAS, null) as? SecretKey
        if (existing != null) return existing

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER)
        val spec = KeyGenParameterSpec.Builder(
            KEY_ALIAS,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(256)
            .build()
        generator.init(spec)
        return generator.generateKey()
    }

    private fun encrypt(plainText: String): String {
        if (plainText.isEmpty()) return ""
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        val iv = cipher.iv
        val cipherBytes = cipher.doFinal(plainText.toByteArray(Charsets.UTF_8))
        val combined = ByteArray(1 + iv.size + cipherBytes.size)
        combined[0] = iv.size.toByte()
        System.arraycopy(iv, 0, combined, 1, iv.size)
        System.arraycopy(cipherBytes, 0, combined, 1 + iv.size, cipherBytes.size)
        return Base64.encodeToString(combined, Base64.NO_WRAP)
    }

    private fun decrypt(encoded: String?): String {
        if (encoded.isNullOrBlank()) return ""
        return try {
            val combined = Base64.decode(encoded, Base64.NO_WRAP)
            val ivLength = combined[0].toInt() and 0xFF
            val iv = combined.copyOfRange(1, 1 + ivLength)
            val cipherBytes = combined.copyOfRange(1 + ivLength, combined.size)
            val cipher = Cipher.getInstance(TRANSFORMATION)
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(cipherBytes), Charsets.UTF_8)
        } catch (_: Exception) {
            ""
        }
    }

    companion object {
        private const val PREFS_NAME = "scrobbler_jukebox_prefs"
        private const val KEYSTORE_PROVIDER = "AndroidKeyStore"
        private const val KEY_ALIAS = "scrobbler_jukebox_token_key"
        private const val TRANSFORMATION = "AES/GCM/NoPadding"

        private const val KEY_SERVER_URL = "server_url"
        private const val KEY_JUKEBOX_TOKEN_ENC = "jukebox_token_enc"
        private const val KEY_CF_CLIENT_ID = "cf_client_id"
        private const val KEY_CF_CLIENT_SECRET_ENC = "cf_client_secret_enc"
        private const val KEY_CUSTOM_PRESETS = "custom_jukebox_presets"
        private const val KEY_STANDARD_PRESETS = "standard_jukebox_presets"
        private const val KEY_STANDARD_PRESETS_INITIALIZED = "standard_jukebox_presets_initialized"
        private const val KEY_DELETED_STANDARD_IDS = "deleted_standard_preset_ids"
        private const val KEY_KNOWN_DEFAULT_STANDARD_IDS = "known_default_standard_preset_ids"
        private const val KEY_DISMISSED_UPDATE_VERSION_CODE = "dismissed_update_version_code"
    }
}
