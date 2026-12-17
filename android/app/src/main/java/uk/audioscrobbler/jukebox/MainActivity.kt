package uk.audioscrobbler.jukebox

import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.ArrayAdapter
import android.widget.TextView
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.google.android.material.button.MaterialButton
import com.google.android.material.chip.Chip
import com.google.android.material.chip.ChipGroup
import com.google.android.material.dialog.MaterialAlertDialogBuilder
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import uk.audioscrobbler.jukebox.databinding.ActivityMainBinding
import uk.audioscrobbler.jukebox.databinding.DialogJukeboxCustomizerBinding
import java.io.File
import java.util.UUID

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var prefs: SecurePreferences
    private val apiClient = JukeboxApiClient()
    private val updateChecker = AppUpdateChecker()
    private val uiScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    private var setupExpanded = false
    private var customPresets: MutableList<CustomPreset> = mutableListOf()
    private var pendingUpdate: AppUpdateInfo? = null
    private var pendingInstallApkFile: File? = null
    private var downloadingApk = false

    private val installPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult()
    ) {
        val apkFile = pendingInstallApkFile
        pendingInstallApkFile = null
        if (apkFile != null && apkFile.exists() && packageManager.canRequestPackageInstalls()) {
            launchSystemApkInstaller(apkFile)
        } else if (apkFile != null) {
            showStatus("Allow \"Install unknown apps\" for Scrobbler Jukebox, or tap GitHub Release to install manually.")
        }
    }

    private val spinOptions = listOf(
        "Spin Library (Any)" to RollRequest(source = "library", mode = "any"),
        "Library: Unplayed" to RollRequest(source = "library", mode = "unplayed"),
        "Library: Least Played" to RollRequest(source = "library", mode = "least"),
        "1001 Albums (Any)" to RollRequest(source = "1001", mode = "any"),
        "1001 Albums (Unplayed)" to RollRequest(source = "1001", mode = "unplayed"),
        "Rough Trade Top 100" to RollRequest(source = "rough_trade", mode = "any"),
        "Random Liked Song" to RollRequest(source = "song", mode = "any"),
        "Forgotten Favourite" to RollRequest(source = "forgotten", mode = "any"),
        "Today's Daily Pick" to RollRequest(source = "daily", mode = "any"),
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.light(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        applySystemWindowInsets()

        prefs = SecurePreferences(applicationContext)
        loadSavedSettings()
        customPresets = prefs.loadCustomPresets().toMutableList()

        val initialConfig = prefs.loadConfig()
        setSetupExpanded(!initialConfig.isConfigured())
        updateConnectionSummary(initialConfig)
        renderCustomPresets()

        binding.txtAppVersion.text = getString(
            R.string.footer_app_version,
            BuildConfig.VERSION_NAME,
            BuildConfig.VERSION_CODE,
        )

        val labels = spinOptions.map { it.first }
        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, labels)
        binding.spinnerSpinSource.adapter = adapter

        binding.btnToggleSetup.setOnClickListener {
            setSetupExpanded(!setupExpanded)
        }

        binding.btnDownloadApk.setOnClickListener {
            startInAppApkUpdate()
        }

        binding.btnViewRelease.setOnClickListener {
            val url = pendingUpdate?.releaseUrl ?: AppUpdateChecker.DEFAULT_RELEASE_URL
            openBrowserUrl(url)
        }

        binding.btnDismissUpdate.setOnClickListener {
            pendingUpdate?.let { prefs.setDismissedUpdateVersionCode(it.versionCode) }
            binding.cardUpdateBanner.visibility = View.GONE
        }

        binding.btnCheckUpdates.setOnClickListener {
            runUpdateCheck(manual = true)
        }

        binding.btnSave.setOnClickListener {
            val saved = saveFromInputs(showStatus = true)
            if (saved != null) {
                setSetupExpanded(false)
            }
        }

        binding.btnTestConnection.setOnClickListener {
            val config = saveFromInputs(showStatus = false) ?: return@setOnClickListener
            runTestConnection(config)
        }

        binding.btnNewPreset.setOnClickListener {
            openCustomizerDialog(existing = null)
        }

        binding.btnTestSpin.setOnClickListener {
            val config = requireConfiguredOrOpenSetup() ?: return@setOnClickListener
            val index = binding.spinnerSpinSource.selectedItemPosition.coerceIn(0, spinOptions.lastIndex)
            runSpin(config, spinOptions[index].second, spinOptions[index].first)
        }

        runUpdateCheck(manual = false)
    }

    override fun onDestroy() {
        uiScope.cancel()
        super.onDestroy()
    }

    private fun applySystemWindowInsets() {
        val scrollView = binding.scrollMain
        val basePadding = EdgeInsets(
            left = scrollView.paddingLeft,
            top = scrollView.paddingTop,
            right = scrollView.paddingRight,
            bottom = scrollView.paddingBottom,
        )
        ViewCompat.setOnApplyWindowInsetsListener(scrollView) { view, windowInsets ->
            val sys = windowInsets.getInsets(WindowInsetsCompat.Type.systemBars())
            val cutout = windowInsets.getInsets(WindowInsetsCompat.Type.displayCutout())
            val ime = windowInsets.getInsets(WindowInsetsCompat.Type.ime())
            val target = WindowInsetsHelper.combinePadding(
                basePadding = basePadding,
                systemBars = EdgeInsets(sys.left, sys.top, sys.right, sys.bottom),
                displayCutout = EdgeInsets(cutout.left, cutout.top, cutout.right, cutout.bottom),
                ime = EdgeInsets(ime.left, ime.top, ime.right, ime.bottom),
            )
            view.setPadding(target.left, target.top, target.right, target.bottom)
            windowInsets
        }
        ViewCompat.requestApplyInsets(scrollView)
    }

    private fun setSetupExpanded(expanded: Boolean) {
        setupExpanded = expanded
        binding.layoutSetupContainer.visibility = if (expanded) View.VISIBLE else View.GONE
        binding.btnToggleSetup.text = getString(if (expanded) R.string.btn_hide_setup else R.string.btn_setup)
    }

    private fun updateConnectionSummary(config: JukeboxConfig) {
        binding.txtConnectionSummary.text = if (config.isConfigured()) {
            getString(R.string.status_connected_short)
        } else {
            getString(R.string.status_setup_needed_short)
        }
    }

    private fun showStatus(message: String) {
        binding.cardStatus.visibility = View.VISIBLE
        binding.txtStatus.text = message
    }

    private fun loadSavedSettings() {
        val saved = prefs.loadConfig()
        binding.inputServerUrl.setText(saved.serverUrl)
        binding.inputJukeboxToken.setText(saved.jukeboxToken)
        binding.inputCfClientId.setText(saved.cfClientId)
        binding.inputCfClientSecret.setText(saved.cfClientSecret)
    }

    private fun requireConfiguredOrOpenSetup(): JukeboxConfig? {
        val config = prefs.loadConfig()
        if (config.isConfigured()) return config
        setSetupExpanded(true)
        showStatus("Enter your server URL and jbx_ token in Setup first.")
        return null
    }

    private fun saveFromInputs(showStatus: Boolean): JukeboxConfig? {
        val rawUrl = binding.inputServerUrl.text?.toString().orEmpty()
        val token = binding.inputJukeboxToken.text?.toString().orEmpty().trim()
        val cfId = binding.inputCfClientId.text?.toString().orEmpty().trim()
        val cfSecret = binding.inputCfClientSecret.text?.toString().orEmpty().trim()

        val normalizedUrl = try {
            JukeboxConfig.normalizeBaseUrl(rawUrl)
        } catch (exc: IllegalArgumentException) {
            showStatus(exc.message ?: "Invalid server URL.")
            return null
        }

        if (token.isEmpty()) {
            showStatus("Enter your jbx_ shortcut token from Settings → General → Album Jukebox.")
            return null
        }

        val config = JukeboxConfig(
            serverUrl = normalizedUrl,
            jukeboxToken = token,
            cfClientId = cfId,
            cfClientSecret = cfSecret,
        )
        prefs.saveConfig(config)
        binding.inputServerUrl.setText(normalizedUrl)
        updateConnectionSummary(config)
        if (showStatus) {
            showStatus("Setup saved securely on this device.")
        }
        return config
    }

    private fun renderCustomPresets() {
        val container = binding.containerCustomPresets
        container.removeAllViews()
        binding.txtCustomEmpty.visibility = if (customPresets.isEmpty()) View.VISIBLE else View.GONE

        customPresets.forEach { preset ->
            val card = layoutInflater.inflate(R.layout.item_custom_preset, container, false)
            card.findViewById<TextView>(R.id.txtPresetTitle).text = preset.title
            card.findViewById<TextView>(R.id.txtPresetSummary).text = preset.summaryLabel()

            val triggerPlay = {
                val config = requireConfiguredOrOpenSetup()
                if (config != null) {
                    runSpin(config, preset.toRollRequest(), preset.title)
                }
            }

            card.setOnClickListener { triggerPlay() }
            card.findViewById<MaterialButton>(R.id.btnPresetPlay).setOnClickListener { triggerPlay() }
            card.findViewById<MaterialButton>(R.id.btnPresetEdit).setOnClickListener {
                openCustomizerDialog(existing = preset)
            }
            card.findViewById<MaterialButton>(R.id.btnPresetDelete).setOnClickListener {
                confirmDeletePreset(preset)
            }
            container.addView(card)
        }
    }

    private fun confirmDeletePreset(preset: CustomPreset) {
        MaterialAlertDialogBuilder(this)
            .setTitle("Delete \"${preset.title}\"?")
            .setMessage("This removes the custom jukebox from your phone and Android Auto.")
            .setPositiveButton("Delete") { _, _ ->
                customPresets.removeAll { it.id == preset.id }
                prefs.saveCustomPresets(customPresets)
                renderCustomPresets()
                showStatus("Deleted \"${preset.title}\".")
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun createFilterChip(group: ChipGroup, label: String, tagValue: Any, checked: Boolean): Chip {
        val chip = layoutInflater.inflate(R.layout.item_filter_chip, group, false) as Chip
        chip.id = View.generateViewId()
        chip.text = label
        chip.tag = tagValue
        chip.isCheckable = true
        chip.isChecked = checked
        return chip
    }

    private fun openCustomizerDialog(existing: CustomPreset?) {
        val dialogBinding = DialogJukeboxCustomizerBinding.inflate(layoutInflater)
        dialogBinding.inputPresetTitle.setText(existing?.title.orEmpty())

        var selectedMediaType = existing?.mediaType ?: CustomPreset.MEDIA_ALBUMS
        var selectedSource = existing?.source ?: if (selectedMediaType == CustomPreset.MEDIA_SINGLES) "song" else "library"
        var selectedMode = existing?.mode ?: "any"

        fun populateSourceChips(mediaType: String, currentSource: String) {
            dialogBinding.chipGroupSource.removeAllViews()
            val options = if (mediaType == CustomPreset.MEDIA_SINGLES) {
                CustomPreset.SINGLE_SOURCES
            } else {
                CustomPreset.ALBUM_SOURCES
            }
            val effectiveSource = if (options.any { it.first == currentSource }) currentSource else options.first().first
            selectedSource = effectiveSource
            options.forEach { (key, label) ->
                val chip = createFilterChip(dialogBinding.chipGroupSource, label, key, key == effectiveSource)
                chip.setOnCheckedChangeListener { button, isChecked ->
                    if (isChecked) {
                        selectedSource = button.tag as String
                    }
                }
                dialogBinding.chipGroupSource.addView(chip)
            }
        }

        fun populateModeChips(currentMode: String) {
            dialogBinding.chipGroupMode.removeAllViews()
            CustomPreset.ALBUM_MODES.forEach { (key, label) ->
                val chip = createFilterChip(dialogBinding.chipGroupMode, label, key, key == currentMode)
                chip.setOnCheckedChangeListener { button, isChecked ->
                    if (isChecked) {
                        selectedMode = button.tag as String
                    }
                }
                dialogBinding.chipGroupMode.addView(chip)
            }
        }

        // Media type selection
        if (selectedMediaType == CustomPreset.MEDIA_SINGLES) {
            dialogBinding.chipMediaSingles.isChecked = true
            dialogBinding.layoutAlbumModeSection.visibility = View.GONE
        } else {
            dialogBinding.chipMediaAlbums.isChecked = true
            dialogBinding.layoutAlbumModeSection.visibility = View.VISIBLE
        }

        populateSourceChips(selectedMediaType, selectedSource)
        populateModeChips(selectedMode)

        dialogBinding.chipGroupMediaType.setOnCheckedStateChangeListener { _, checkedIds ->
            val nextType = if (checkedIds.contains(dialogBinding.chipMediaSingles.id)) {
                CustomPreset.MEDIA_SINGLES
            } else {
                CustomPreset.MEDIA_ALBUMS
            }
            if (nextType != selectedMediaType) {
                selectedMediaType = nextType
                dialogBinding.layoutAlbumModeSection.visibility =
                    if (nextType == CustomPreset.MEDIA_ALBUMS) View.VISIBLE else View.GONE
                populateSourceChips(nextType, selectedSource)
            }
        }

        // Decades multi-select chips
        val preselectedDecades = existing?.decades.orEmpty().toSet()
        CustomPreset.AVAILABLE_DECADES.forEach { decade ->
            val shortLabel = "${(decade % 100).toString().padStart(2, '0')}s"
            val chip = createFilterChip(dialogBinding.chipGroupDecades, shortLabel, decade, decade in preselectedDecades)
            dialogBinding.chipGroupDecades.addView(chip)
        }

        // Genres multi-select chips
        val preselectedGenres = existing?.genres.orEmpty().toSet()
        CustomPreset.AVAILABLE_GENRES.forEach { genre ->
            val chip = createFilterChip(dialogBinding.chipGroupGenres, genre, genre, genre in preselectedGenres)
            dialogBinding.chipGroupGenres.addView(chip)
        }

        MaterialAlertDialogBuilder(this)
            .setTitle(if (existing == null) R.string.customizer_title_new else R.string.customizer_title_edit)
            .setView(dialogBinding.root)
            .setPositiveButton("Save") { _, _ ->
                val chosenDecades = collectCheckedTags<Int>(dialogBinding.chipGroupDecades).sorted()
                val chosenGenres = collectCheckedTags<String>(dialogBinding.chipGroupGenres)
                val typedTitle = dialogBinding.inputPresetTitle.text?.toString().orEmpty().trim()
                val finalTitle = typedTitle.ifEmpty {
                    CustomPreset.suggestedTitle(
                        mediaType = selectedMediaType,
                        source = selectedSource,
                        mode = selectedMode,
                        decades = chosenDecades,
                        genres = chosenGenres,
                    )
                }

                val savedPreset = CustomPreset(
                    id = existing?.id ?: UUID.randomUUID().toString(),
                    title = finalTitle,
                    mediaType = selectedMediaType,
                    source = selectedSource,
                    mode = if (selectedMediaType == CustomPreset.MEDIA_ALBUMS) selectedMode else "any",
                    decades = chosenDecades,
                    genres = chosenGenres,
                )

                if (existing == null) {
                    customPresets.add(savedPreset)
                } else {
                    val idx = customPresets.indexOfFirst { it.id == existing.id }
                    if (idx >= 0) {
                        customPresets[idx] = savedPreset
                    } else {
                        customPresets.add(savedPreset)
                    }
                }
                prefs.saveCustomPresets(customPresets)
                renderCustomPresets()
                showStatus("Saved \"${savedPreset.title}\".")
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private inline fun <reified T> collectCheckedTags(group: ChipGroup): List<T> {
        val result = mutableListOf<T>()
        for (i in 0 until group.childCount) {
            val child = group.getChildAt(i)
            if (child is Chip && child.isChecked) {
                val tagVal = child.tag
                if (tagVal is T) {
                    result.add(tagVal)
                }
            }
        }
        return result
    }

    private fun runTestConnection(config: JukeboxConfig) {
        setBusy(true)
        showStatus("Checking connection…")
        uiScope.launch {
            try {
                val menu = withContext(Dispatchers.IO) { apiClient.fetchCarMenu(config) }
                val dailyText = menu.dailyPick?.let { "${it.title} — ${it.artist}" } ?: "No daily pick available"
                val count = menu.forgottenFavorites.size
                showStatus("Connected!\nDaily Pick: $dailyText\nForgotten Favourites loaded: $count")
            } catch (exc: Exception) {
                showStatus(exc.message ?: "Connection failed.")
            } finally {
                setBusy(false)
            }
        }
    }

    private fun runSpin(config: JukeboxConfig, rollRequest: RollRequest, label: String) {
        setBusy(true)
        showStatus("Spinning \"$label\"…")
        uiScope.launch {
            try {
                val result = withContext(Dispatchers.IO) { apiClient.rollAndPlay(config, rollRequest) }
                showStatus("Playing: ${result.title} — ${result.artist}")
            } catch (exc: Exception) {
                showStatus(exc.message ?: "Spin failed.")
            } finally {
                setBusy(false)
            }
        }
    }

    private fun runUpdateCheck(manual: Boolean) {
        if (manual) {
            binding.btnCheckUpdates.isEnabled = false
            binding.btnCheckUpdates.text = getString(R.string.btn_checking_updates)
            showStatus("Checking GitHub for APK updates…")
        }
        uiScope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    updateChecker.checkForUpdate(BuildConfig.VERSION_CODE)
                }
                when (result) {
                    is UpdateCheckResult.UpdateAvailable -> {
                        val info = result.info
                        pendingUpdate = info
                        if (manual || info.versionCode != prefs.getDismissedUpdateVersionCode()) {
                            showUpdateBanner(info)
                        }
                        if (manual) {
                            showStatus("Update available: v${info.versionName} (build #${info.versionCode}).")
                        }
                    }
                    is UpdateCheckResult.UpToDate -> {
                        pendingUpdate = null
                        binding.cardUpdateBanner.visibility = View.GONE
                        clearCachedUpdateApks()
                        if (manual) {
                            showStatus(
                                "You are on the latest version (v${BuildConfig.VERSION_NAME}, build #${BuildConfig.VERSION_CODE})."
                            )
                        }
                    }
                    is UpdateCheckResult.Failed -> {
                        if (manual) {
                            showStatus("Could not check for updates: ${result.reason}")
                        }
                    }
                }
            } finally {
                if (manual) {
                    binding.btnCheckUpdates.isEnabled = true
                    binding.btnCheckUpdates.text = getString(R.string.btn_check_updates)
                }
            }
        }
    }

    private fun startInAppApkUpdate() {
        if (downloadingApk) return
        val url = pendingUpdate?.apkUrl ?: AppUpdateChecker.DEFAULT_APK_URL
        val versionLabel = pendingUpdate?.versionName?.let { "v$it" } ?: "latest"
        val destFile = File(File(cacheDir, "updates"), "ScrobblerJukebox.apk")

        downloadingApk = true
        binding.btnDownloadApk.isEnabled = false
        binding.btnCheckUpdates.isEnabled = false
        binding.btnDownloadApk.text = getString(R.string.btn_downloading_apk)
        showStatus("Downloading Scrobbler Jukebox $versionLabel…")

        uiScope.launch {
            try {
                var lastReportedPercent = -1
                var lastReportedMbTenths = -1L
                val result = withContext(Dispatchers.IO) {
                    updateChecker.downloadApk(url, destFile) { downloaded, total ->
                        if (total > 0L) {
                            val pct = ((downloaded * 100L) / total).toInt().coerceIn(0, 100)
                            if (pct == 100 || pct - lastReportedPercent >= 5) {
                                lastReportedPercent = pct
                                uiScope.launch {
                                    binding.btnDownloadApk.text = getString(R.string.btn_downloading_apk) + " $pct%"
                                    showStatus("Downloading Scrobbler Jukebox $versionLabel… $pct%")
                                }
                            }
                        } else {
                            val tenths = downloaded / (100L * 1024L)
                            if (tenths != lastReportedMbTenths) {
                                lastReportedMbTenths = tenths
                                val mb = tenths / 10.0
                                uiScope.launch {
                                    showStatus("Downloading Scrobbler Jukebox $versionLabel… %.1f MB".format(mb))
                                }
                            }
                        }
                    }
                }
                when (result) {
                    is ApkDownloadResult.Success -> {
                        showStatus("Download complete. Opening Android installer…")
                        promptAndLaunchApkInstaller(result.apkFile)
                    }
                    is ApkDownloadResult.Failed -> {
                        showStatus("Update download failed: ${result.reason}\nYou can also tap GitHub Release.")
                    }
                }
            } finally {
                downloadingApk = false
                binding.btnDownloadApk.isEnabled = true
                binding.btnCheckUpdates.isEnabled = true
                binding.btnDownloadApk.text = getString(R.string.btn_download_apk)
            }
        }
    }

    private fun promptAndLaunchApkInstaller(apkFile: File) {
        if (!packageManager.canRequestPackageInstalls()) {
            pendingInstallApkFile = apkFile
            MaterialAlertDialogBuilder(this)
                .setTitle("Allow app installs")
                .setMessage(
                    "To install updates directly inside Scrobbler Jukebox, enable \"Allow from this source\" on the next screen, then press Back."
                )
                .setPositiveButton("Open Settings") { _, _ ->
                    val settingsIntent = Intent(
                        Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:$packageName"),
                    )
                    try {
                        installPermissionLauncher.launch(settingsIntent)
                    } catch (_: ActivityNotFoundException) {
                        pendingInstallApkFile = null
                        showStatus("Could not open install permissions screen. Tap GitHub Release instead.")
                    }
                }
                .setNegativeButton("Cancel") { _, _ ->
                    pendingInstallApkFile = null
                    showStatus("Update downloaded. Allow \"Install unknown apps\" or tap GitHub Release to install.")
                }
                .show()
            return
        }
        launchSystemApkInstaller(apkFile)
    }

    private fun launchSystemApkInstaller(apkFile: File) {
        val apkUri = FileProvider.getUriForFile(
            this,
            "${BuildConfig.APPLICATION_ID}.fileprovider",
            apkFile,
        )
        val installIntent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(apkUri, "application/vnd.android.package-archive")
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        try {
            startActivity(installIntent)
        } catch (_: ActivityNotFoundException) {
            showStatus("No Android package installer available. Tap GitHub Release instead.")
        }
    }

    private fun clearCachedUpdateApks() {
        val updatesDir = File(cacheDir, "updates")
        if (updatesDir.exists()) {
            updatesDir.listFiles()?.forEach { it.delete() }
        }
    }

    private fun showUpdateBanner(info: AppUpdateInfo) {
        binding.txtUpdateTitle.text = getString(
            R.string.update_banner_title,
            info.versionName,
            info.versionCode,
        )
        val baseBody = getString(R.string.update_banner_body)
        binding.txtUpdateBody.text = if (info.commit.isNotBlank()) {
            "Build ${info.commit} is ready on GitHub. $baseBody"
        } else {
            baseBody
        }
        binding.cardUpdateBanner.visibility = View.VISIBLE
    }

    private fun openBrowserUrl(rawUrl: String) {
        val safeUrl = AppUpdateChecker.sanitizeGithubReleaseUrl(
            rawUrl,
            AppUpdateChecker.DEFAULT_RELEASE_URL,
        )
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(safeUrl))
        try {
            startActivity(intent)
        } catch (_: ActivityNotFoundException) {
            showStatus("No web browser found to open $safeUrl")
        }
    }

    private fun setBusy(busy: Boolean) {
        binding.btnSave.isEnabled = !busy
        binding.btnTestConnection.isEnabled = !busy
        binding.btnTestSpin.isEnabled = !busy
        binding.btnNewPreset.isEnabled = !busy
    }
}
