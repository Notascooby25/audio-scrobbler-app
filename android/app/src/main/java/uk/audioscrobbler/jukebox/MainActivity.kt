package uk.audioscrobbler.jukebox

import android.content.ActivityNotFoundException
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.OnBackPressedCallback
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
import com.google.android.material.snackbar.Snackbar
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import uk.audioscrobbler.jukebox.databinding.ActivityMainBinding
import uk.audioscrobbler.jukebox.databinding.DialogJukeboxCustomizerBinding
import uk.audioscrobbler.jukebox.databinding.DialogJukeboxHelpBinding
import java.io.File
import java.util.UUID

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var prefs: SecurePreferences
    private val apiClient = JukeboxApiClient()
    private val updateChecker = AppUpdateChecker()
    private val uiScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

    private var setupExpanded = false
    private var hiddenExpanded = false
    private var isBusy = false
    private var customPresets: MutableList<CustomPreset> = mutableListOf()
    private var standardPresets: MutableList<CustomPreset> = mutableListOf()
    private var pendingUpdate: AppUpdateInfo? = null
    private var pendingInstallApkFile: File? = null
    private var downloadingApk = false

    private val setupBackCallback = object : OnBackPressedCallback(false) {
        override fun handleOnBackPressed() {
            setSetupExpanded(false)
        }
    }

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

    private val exportProfilesLauncher = registerForActivityResult(
        ActivityResultContracts.CreateDocument("application/json")
    ) { uri ->
        if (uri != null) {
            handleExportUri(uri)
        }
    }

    private val importProfilesLauncher = registerForActivityResult(
        ActivityResultContracts.OpenDocument()
    ) { uri ->
        if (uri != null) {
            handleImportUri(uri)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)
        applySystemWindowInsets()
        onBackPressedDispatcher.addCallback(this, setupBackCallback)

        prefs = SecurePreferences(applicationContext)
        loadSavedSettings()
        customPresets = prefs.loadCustomPresets().toMutableList()
        standardPresets = prefs.loadStandardPresets().toMutableList()

        val initialConfig = prefs.loadConfig()
        val restoredSetup = savedInstanceState?.getBoolean(STATE_SETUP_EXPANDED, !initialConfig.isConfigured())
            ?: !initialConfig.isConfigured()
        hiddenExpanded = savedInstanceState?.getBoolean(STATE_HIDDEN_EXPANDED, false) ?: false

        setSetupExpanded(restoredSetup)
        updateConnectionSummary(initialConfig)
        renderAllPresets()

        binding.txtAppVersion.text = getString(
            R.string.footer_app_version,
            BuildConfig.VERSION_NAME,
            BuildConfig.VERSION_CODE,
        )

        binding.btnHelp.setOnClickListener {
            openHelpDialog()
        }

        binding.btnToggleSetup.setOnClickListener {
            setSetupExpanded(!setupExpanded)
        }

        binding.btnToggleHidden.setOnClickListener {
            setHiddenExpanded(!hiddenExpanded)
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
            openCustomizerDialog(existing = null, isStandard = false)
        }

        binding.btnResetStandard.setOnClickListener {
            confirmResetStandardPresets()
        }

        binding.btnExportProfiles.setOnClickListener {
            exportProfilesLauncher.launch("scrobbler-jukebox-profiles.json")
        }

        binding.btnImportProfiles.setOnClickListener {
            importProfilesLauncher.launch(arrayOf("application/json", "text/plain", "*/*"))
        }

        runUpdateCheck(manual = false)
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_SETUP_EXPANDED, setupExpanded)
        outState.putBoolean(STATE_HIDDEN_EXPANDED, hiddenExpanded)
    }

    override fun onDestroy() {
        uiScope.cancel()
        super.onDestroy()
    }

    private fun applySystemWindowInsets() {
        val header = binding.headerBar
        val headerBase = EdgeInsets(
            left = header.paddingLeft,
            top = header.paddingTop,
            right = header.paddingRight,
            bottom = header.paddingBottom,
        )
        val scrollView = binding.scrollMain
        val scrollBase = EdgeInsets(
            left = scrollView.paddingLeft,
            top = scrollView.paddingTop,
            right = scrollView.paddingRight,
            bottom = scrollView.paddingBottom,
        )
        ViewCompat.setOnApplyWindowInsetsListener(binding.rootContainer) { _, windowInsets ->
            val sys = windowInsets.getInsets(WindowInsetsCompat.Type.systemBars())
            val cutout = windowInsets.getInsets(WindowInsetsCompat.Type.displayCutout())
            val ime = windowInsets.getInsets(WindowInsetsCompat.Type.ime())

            val headerPadding = WindowInsetsHelper.combinePadding(
                basePadding = headerBase,
                systemBars = EdgeInsets(sys.left, sys.top, sys.right, 0),
                displayCutout = EdgeInsets(cutout.left, cutout.top, cutout.right, 0),
            )
            header.setPadding(headerPadding.left, headerPadding.top, headerPadding.right, headerPadding.bottom)

            val scrollPadding = WindowInsetsHelper.combinePadding(
                basePadding = scrollBase,
                systemBars = EdgeInsets(sys.left, 0, sys.right, sys.bottom),
                displayCutout = EdgeInsets(cutout.left, 0, cutout.right, cutout.bottom),
                ime = EdgeInsets(ime.left, 0, ime.right, ime.bottom),
            )
            scrollView.setPadding(scrollPadding.left, scrollPadding.top, scrollPadding.right, scrollPadding.bottom)
            windowInsets
        }
        ViewCompat.requestApplyInsets(binding.rootContainer)
    }

    private fun setSetupExpanded(expanded: Boolean) {
        setupExpanded = expanded
        setupBackCallback.isEnabled = expanded
        binding.layoutSetupContainer.visibility = if (expanded) View.VISIBLE else View.GONE
        binding.btnToggleSetup.text = getString(if (expanded) R.string.btn_hide_setup else R.string.btn_setup)
    }

    private fun openHelpDialog() {
        val helpBinding = DialogJukeboxHelpBinding.inflate(layoutInflater)
        MaterialAlertDialogBuilder(this)
            .setTitle(R.string.help_dialog_title)
            .setView(helpBinding.root)
            .setPositiveButton(R.string.help_dialog_close, null)
            .show()
    }

    private fun updateConnectionSummary(config: JukeboxConfig) {
        binding.txtConnectionSummary.text = if (config.isConfigured()) {
            getString(R.string.status_connected_short)
        } else {
            getString(R.string.status_setup_needed_short)
        }
    }

    private fun showStatus(message: String, showSnackbar: Boolean = false) {
        binding.cardStatus.visibility = View.VISIBLE
        binding.txtStatus.text = message
        if (showSnackbar) {
            Snackbar.make(binding.root, message, Snackbar.LENGTH_SHORT).show()
        }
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
        showStatus("Enter your server URL and jbx_ token in Setup first.", showSnackbar = true)
        return null
    }

    private fun saveFromInputs(showStatus: Boolean): JukeboxConfig? {
        val rawUrl = binding.inputServerUrl.text?.toString().orEmpty()
        val token = binding.inputJukeboxToken.text?.toString().orEmpty().trim()
        val cfId = binding.inputCfClientId.text?.toString().orEmpty().trim()
        val cfSecret = binding.inputCfClientSecret.text?.toString().orEmpty().trim()

        binding.tilServerUrl.error = null
        binding.tilJukeboxToken.error = null

        val normalizedUrl = try {
            JukeboxConfig.normalizeBaseUrl(rawUrl)
        } catch (exc: IllegalArgumentException) {
            val msg = exc.message ?: "Invalid server URL."
            binding.tilServerUrl.error = msg
            showStatus(msg)
            return null
        }

        if (token.isEmpty()) {
            val msg = "Enter your jbx_ shortcut token from Settings → General → Album Jukebox."
            binding.tilJukeboxToken.error = msg
            showStatus(msg)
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
            showStatus("Setup saved securely on this device.", showSnackbar = true)
        }
        return config
    }

    private fun setHiddenExpanded(expanded: Boolean) {
        hiddenExpanded = expanded
        binding.containerHiddenPresets.visibility = if (expanded) View.VISIBLE else View.GONE
        binding.btnToggleHidden.text = getString(if (expanded) R.string.btn_hide_hidden else R.string.btn_show_hidden)
    }

    private fun renderAllPresets() {
        renderCustomPresets()
        renderStandardPresets()
        renderHiddenPresets()
    }

    private fun renderCustomPresets() {
        val visible = customPresets.filter { !it.hidden }
        binding.txtCustomEmpty.text = getString(
            if (customPresets.isNotEmpty() && visible.isEmpty()) R.string.custom_all_hidden_hint else R.string.custom_empty_hint
        )
        renderPresetList(
            container = binding.containerCustomPresets,
            emptyView = binding.txtCustomEmpty,
            presets = visible,
            isStandard = false,
            inHiddenSection = false,
        )
    }

    private fun renderStandardPresets() {
        val visible = standardPresets.filter { !it.hidden }
        renderPresetList(
            container = binding.containerStandardPresets,
            emptyView = binding.txtStandardEmpty,
            presets = visible,
            isStandard = true,
            inHiddenSection = false,
        )
    }

    private fun renderHiddenPresets() {
        val hiddenItems = customPresets.filter { it.hidden }.map { it to false } +
            standardPresets.filter { it.hidden }.map { it to true }
        binding.containerHiddenPresets.removeAllViews()
        if (hiddenItems.isEmpty()) {
            binding.cardHiddenPresets.visibility = View.GONE
            hiddenExpanded = false
            return
        }
        binding.cardHiddenPresets.visibility = View.VISIBLE
        binding.txtHiddenSectionTitle.text = getString(R.string.hidden_section_title, hiddenItems.size)
        setHiddenExpanded(hiddenExpanded)

        hiddenItems.forEachIndexed { idx, (preset, isStandard) ->
            binding.containerHiddenPresets.addView(
                inflatePresetCard(
                    preset = preset,
                    isStandard = isStandard,
                    parentContainer = binding.containerHiddenPresets,
                    visibleIndex = idx,
                    visibleCount = hiddenItems.size,
                    inHiddenSection = true,
                )
            )
        }
    }

    private fun renderPresetList(
        container: LinearLayout,
        emptyView: TextView,
        presets: List<CustomPreset>,
        isStandard: Boolean,
        inHiddenSection: Boolean,
    ) {
        container.removeAllViews()
        emptyView.visibility = if (presets.isEmpty()) View.VISIBLE else View.GONE

        presets.forEachIndexed { idx, preset ->
            container.addView(
                inflatePresetCard(
                    preset = preset,
                    isStandard = isStandard,
                    parentContainer = container,
                    visibleIndex = idx,
                    visibleCount = presets.size,
                    inHiddenSection = inHiddenSection,
                )
            )
        }
    }

    private fun inflatePresetCard(
        preset: CustomPreset,
        isStandard: Boolean,
        parentContainer: LinearLayout,
        visibleIndex: Int,
        visibleCount: Int,
        inHiddenSection: Boolean,
    ): View {
        val card = layoutInflater.inflate(R.layout.item_custom_preset, parentContainer, false)
        card.findViewById<TextView>(R.id.txtPresetTitle).text = preset.title
        card.findViewById<TextView>(R.id.txtPresetSummary).text = preset.summaryLabel()

        val btnPlay = card.findViewById<MaterialButton>(R.id.btnPresetPlay)
        btnPlay.isEnabled = !isBusy
        btnPlay.contentDescription = getString(R.string.cd_play_preset, preset.title)
        btnPlay.setOnClickListener {
            if (isBusy) return@setOnClickListener
            val config = requireConfiguredOrOpenSetup()
            if (config != null) {
                runSpin(config, preset.toRollRequest(), preset.title)
            }
        }

        val btnMoveUp = card.findViewById<MaterialButton>(R.id.btnPresetMoveUp)
        val btnMoveDown = card.findViewById<MaterialButton>(R.id.btnPresetMoveDown)
        if (inHiddenSection || visibleCount <= 1) {
            btnMoveUp.visibility = View.GONE
            btnMoveDown.visibility = View.GONE
        } else {
            btnMoveUp.visibility = View.VISIBLE
            btnMoveDown.visibility = View.VISIBLE
            btnMoveUp.isEnabled = !isBusy && visibleIndex > 0
            btnMoveDown.isEnabled = !isBusy && visibleIndex < visibleCount - 1
            btnMoveUp.contentDescription = getString(R.string.cd_move_up_preset, preset.title)
            btnMoveDown.contentDescription = getString(R.string.cd_move_down_preset, preset.title)
            btnMoveUp.setOnClickListener {
                moveVisiblePreset(preset, isStandard = isStandard, direction = -1)
            }
            btnMoveDown.setOnClickListener {
                moveVisiblePreset(preset, isStandard = isStandard, direction = 1)
            }
        }

        val btnDuplicate = card.findViewById<MaterialButton>(R.id.btnPresetDuplicate)
        btnDuplicate.isEnabled = !isBusy
        btnDuplicate.contentDescription = getString(R.string.cd_duplicate_preset, preset.title)
        btnDuplicate.setOnClickListener {
            duplicatePreset(preset)
        }

        val btnHide = card.findViewById<MaterialButton>(R.id.btnPresetToggleHide)
        btnHide.isEnabled = !isBusy
        btnHide.text = getString(if (preset.hidden) R.string.btn_unhide_preset else R.string.btn_hide_preset)
        btnHide.contentDescription = getString(
            if (preset.hidden) R.string.cd_unhide_preset else R.string.cd_hide_preset,
            preset.title,
        )
        btnHide.setOnClickListener {
            togglePresetHidden(preset, isStandard = isStandard)
        }

        val btnEdit = card.findViewById<MaterialButton>(R.id.btnPresetEdit)
        btnEdit.isEnabled = !isBusy
        btnEdit.contentDescription = getString(R.string.cd_edit_preset, preset.title)
        btnEdit.setOnClickListener {
            openCustomizerDialog(existing = preset, isStandard = isStandard)
        }

        val btnDelete = card.findViewById<MaterialButton>(R.id.btnPresetDelete)
        btnDelete.isEnabled = !isBusy
        btnDelete.contentDescription = getString(R.string.cd_delete_preset, preset.title)
        btnDelete.setOnClickListener {
            confirmDeletePreset(preset, isStandard = isStandard)
        }
        return card
    }

    private fun moveVisiblePreset(preset: CustomPreset, isStandard: Boolean, direction: Int) {
        val targetList = if (isStandard) standardPresets else customPresets
        val visibleIndices = targetList.indices.filter { !targetList[it].hidden }
        val posInVisible = visibleIndices.indexOfFirst { targetList[it].id == preset.id }
        if (posInVisible < 0) return
        val nextPosInVisible = posInVisible + direction
        if (nextPosInVisible !in visibleIndices.indices) return
        val idxA = visibleIndices[posInVisible]
        val idxB = visibleIndices[nextPosInVisible]
        val tmp = targetList[idxA]
        targetList[idxA] = targetList[idxB]
        targetList[idxB] = tmp
        if (isStandard) {
            prefs.saveStandardPresets(standardPresets)
        } else {
            prefs.saveCustomPresets(customPresets)
        }
        renderAllPresets()
    }

    private fun duplicatePreset(sourcePreset: CustomPreset) {
        val copy = sourcePreset.copy(
            id = UUID.randomUUID().toString(),
            title = "${sourcePreset.title} (Copy)",
            hidden = false,
        )
        customPresets.add(copy)
        prefs.saveCustomPresets(customPresets)
        renderAllPresets()
        showStatus("Copied \"${sourcePreset.title}\" to My Custom Jukeboxes.", showSnackbar = true)
    }

    private fun togglePresetHidden(preset: CustomPreset, isStandard: Boolean) {
        val targetList = if (isStandard) standardPresets else customPresets
        val idx = targetList.indexOfFirst { it.id == preset.id }
        if (idx < 0) return
        val nextHidden = !preset.hidden
        targetList[idx] = preset.copy(hidden = nextHidden)
        if (isStandard) {
            prefs.saveStandardPresets(standardPresets)
        } else {
            prefs.saveCustomPresets(customPresets)
        }
        renderAllPresets()
        val verb = if (nextHidden) "Hidden" else "Restored"
        showStatus("$verb \"${preset.title}\".", showSnackbar = true)
    }

    private fun confirmDeletePreset(preset: CustomPreset, isStandard: Boolean) {
        val kindLabel = if (isStandard) "standard jukebox" else "custom jukebox"
        val extraHint = if (isStandard) " You can restore it anytime with Reset defaults." else ""
        MaterialAlertDialogBuilder(this)
            .setTitle("Delete \"${preset.title}\"?")
            .setMessage("This removes the $kindLabel from your phone and Android Auto.$extraHint")
            .setPositiveButton("Delete") { _, _ ->
                if (isStandard) {
                    standardPresets.removeAll { it.id == preset.id }
                    prefs.markStandardPresetDeleted(preset.id)
                    prefs.saveStandardPresets(standardPresets)
                } else {
                    customPresets.removeAll { it.id == preset.id }
                    prefs.saveCustomPresets(customPresets)
                }
                renderAllPresets()
                showStatus("Deleted \"${preset.title}\".", showSnackbar = true)
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun confirmResetStandardPresets() {
        MaterialAlertDialogBuilder(this)
            .setTitle("Reset standard jukeboxes?")
            .setMessage("This restores the default standard jukeboxes on your phone and Android Auto.")
            .setPositiveButton("Reset") { _, _ ->
                standardPresets = prefs.resetStandardPresets().toMutableList()
                renderAllPresets()
                showStatus("Restored default standard jukeboxes.", showSnackbar = true)
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun handleExportUri(uri: Uri) {
        try {
            val json = CustomPreset.exportBackupJson(customPresets, standardPresets)
            contentResolver.openOutputStream(uri)?.use { out ->
                out.write(json.toByteArray(Charsets.UTF_8))
            } ?: throw IllegalStateException("Could not open file for writing.")
            showStatus("Exported ${customPresets.size} custom and ${standardPresets.size} standard profile(s).")
        } catch (exc: Exception) {
            showStatus(exc.message ?: "Failed to export profiles.")
        }
    }

    private fun handleImportUri(uri: Uri) {
        try {
            val raw = contentResolver.openInputStream(uri)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }
                ?: throw IllegalStateException("Could not read selected file.")
            val backup = CustomPreset.parseBackupJson(raw)
            val totalCount = backup.customPresets.size + backup.standardPresets.size
            if (totalCount == 0) {
                showStatus("The selected backup file had no valid profiles.")
                return
            }

            MaterialAlertDialogBuilder(this)
                .setTitle("Import profiles?")
                .setMessage(
                    "Found ${backup.customPresets.size} custom and ${backup.standardPresets.size} standard profile(s). " +
                        "Merge with your current profiles or replace them?"
                )
                .setPositiveButton("Merge") { _, _ ->
                    if (backup.hasCustomSection) {
                        customPresets = CustomPreset.mergePresets(customPresets, backup.customPresets).toMutableList()
                        prefs.saveCustomPresets(customPresets)
                    }
                    if (backup.hasStandardSection) {
                        standardPresets = CustomPreset.mergePresets(standardPresets, backup.standardPresets).toMutableList()
                        prefs.saveStandardPresets(standardPresets)
                    }
                    renderAllPresets()
                    showStatus("Merged ${backup.customPresets.size} custom and ${backup.standardPresets.size} standard profile(s).")
                }
                .setNeutralButton("Replace") { _, _ ->
                    if (backup.hasCustomSection) {
                        customPresets = backup.customPresets.toMutableList()
                        prefs.saveCustomPresets(customPresets)
                    }
                    if (backup.hasStandardSection) {
                        standardPresets = backup.standardPresets.toMutableList()
                        prefs.saveStandardPresets(standardPresets)
                    }
                    renderAllPresets()
                    showStatus("Restored ${backup.customPresets.size} custom and ${backup.standardPresets.size} standard profile(s).")
                }
                .setNegativeButton("Cancel", null)
                .show()
        } catch (exc: Exception) {
            showStatus(exc.message ?: "Failed to import profiles.")
        }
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

    private fun openCustomizerDialog(existing: CustomPreset?, isStandard: Boolean = false) {
        val dialogBinding = DialogJukeboxCustomizerBinding.inflate(layoutInflater)
        dialogBinding.inputPresetTitle.setText(existing?.title.orEmpty())

        var selectedMediaType = existing?.mediaType ?: CustomPreset.MEDIA_ALBUMS
        var selectedSource = existing?.source ?: if (selectedMediaType == CustomPreset.MEDIA_SINGLES) "song" else "library"
        var selectedMode = existing?.mode ?: "any"
        var selectedQueueOrder = existing?.queueOrder ?: CustomPreset.ORDER_RANDOM

        fun updateSectionVisibility() {
            val isDaily = selectedSource == "daily"
            val isRoughTrade = selectedSource == "rough_trade"
            val isSingles = selectedMediaType == CustomPreset.MEDIA_SINGLES
            dialogBinding.layoutModeSection.visibility = if (isDaily) View.GONE else View.VISIBLE
            dialogBinding.layoutQueueOrderSection.visibility = if (!isDaily && isSingles) View.VISIBLE else View.GONE
            dialogBinding.layoutFiltersSection.visibility = if (isDaily) View.GONE else View.VISIBLE
            dialogBinding.layoutDecadesSection.visibility = if (!isDaily && !isRoughTrade) View.VISIBLE else View.GONE
            dialogBinding.layoutYearsSection.visibility = if (!isDaily && isRoughTrade) View.VISIBLE else View.GONE
        }

        fun clearPreviewResult() {
            dialogBinding.txtPreviewResult.visibility = View.GONE
            dialogBinding.txtPreviewResult.text = ""
        }

        fun populateModeChips(mediaType: String, source: String, currentMode: String) {
            dialogBinding.chipGroupMode.removeAllViews()
            val modeOptions = CustomPreset.modesFor(mediaType, source)
            val effectiveMode = if (modeOptions.any { it.first == currentMode }) currentMode else "any"
            selectedMode = effectiveMode
            modeOptions.forEach { (key, label) ->
                val chip = createFilterChip(dialogBinding.chipGroupMode, label, key, key == effectiveMode)
                chip.setOnCheckedChangeListener { button, isChecked ->
                    if (isChecked) {
                        selectedMode = button.tag as String
                        clearPreviewResult()
                    }
                }
                dialogBinding.chipGroupMode.addView(chip)
            }
        }

        fun populateQueueOrderChips(currentOrder: String) {
            dialogBinding.chipGroupQueueOrder.removeAllViews()
            val effectiveOrder = if (CustomPreset.QUEUE_ORDERS.any { it.first == currentOrder }) {
                currentOrder
            } else {
                CustomPreset.ORDER_RANDOM
            }
            selectedQueueOrder = effectiveOrder
            CustomPreset.QUEUE_ORDERS.forEach { (key, label) ->
                val chip = createFilterChip(dialogBinding.chipGroupQueueOrder, label, key, key == effectiveOrder)
                chip.setOnCheckedChangeListener { button, isChecked ->
                    if (isChecked) {
                        selectedQueueOrder = button.tag as String
                    }
                }
                dialogBinding.chipGroupQueueOrder.addView(chip)
            }
        }

        fun populateDecadeChips(source: String, preselected: Set<Int>) {
            dialogBinding.chipGroupDecades.removeAllViews()
            CustomPreset.decadesForSource(source).forEach { decade ->
                val shortLabel = "${(decade % 100).toString().padStart(2, '0')}s"
                val chip = createFilterChip(dialogBinding.chipGroupDecades, shortLabel, decade, decade in preselected)
                chip.setOnCheckedChangeListener { _, _ -> clearPreviewResult() }
                dialogBinding.chipGroupDecades.addView(chip)
            }
        }

        fun populateYearChips(source: String, preselected: Set<Int>) {
            dialogBinding.chipGroupYears.removeAllViews()
            CustomPreset.yearsForSource(source).forEach { yr ->
                val chip = createFilterChip(dialogBinding.chipGroupYears, yr.toString(), yr, yr in preselected)
                chip.setOnCheckedChangeListener { _, _ -> clearPreviewResult() }
                dialogBinding.chipGroupYears.addView(chip)
            }
        }

        fun selectedDecadeSet(): Set<Int> {
            val result = mutableSetOf<Int>()
            for (i in 0 until dialogBinding.chipGroupDecades.childCount) {
                val chip = dialogBinding.chipGroupDecades.getChildAt(i) as? com.google.android.material.chip.Chip
                if (chip?.isChecked == true) {
                    (chip.tag as? Int)?.let { result.add(it) }
                }
            }
            return result
        }

        fun selectedYearSet(): Set<Int> {
            val result = mutableSetOf<Int>()
            for (i in 0 until dialogBinding.chipGroupYears.childCount) {
                val chip = dialogBinding.chipGroupYears.getChildAt(i) as? com.google.android.material.chip.Chip
                if (chip?.isChecked == true) {
                    (chip.tag as? Int)?.let { result.add(it) }
                }
            }
            return result
        }

        fun populateSourceChips(mediaType: String, currentSource: String) {
            dialogBinding.chipGroupSource.removeAllViews()
            val options = if (mediaType == CustomPreset.MEDIA_SINGLES) {
                CustomPreset.SINGLE_SOURCES
            } else if (existing?.source == "daily" || isStandard) {
                CustomPreset.ALBUM_SOURCES + ("daily" to "Today's Daily Pick")
            } else {
                CustomPreset.ALBUM_SOURCES
            }
            val effectiveSource = if (options.any { it.first == currentSource }) currentSource else options.first().first
            selectedSource = effectiveSource
            options.forEach { (key, label) ->
                val chip = createFilterChip(dialogBinding.chipGroupSource, label, key, key == effectiveSource)
                chip.setOnCheckedChangeListener { button, isChecked ->
                    if (isChecked) {
                        val nextSource = button.tag as String
                        selectedSource = nextSource
                        populateModeChips(selectedMediaType, nextSource, selectedMode)
                        populateDecadeChips(nextSource, selectedDecadeSet())
                        populateYearChips(nextSource, selectedYearSet())
                        updateSectionVisibility()
                        clearPreviewResult()
                    }
                }
                dialogBinding.chipGroupSource.addView(chip)
            }
            updateSectionVisibility()
        }

        // Media type selection
        if (selectedMediaType == CustomPreset.MEDIA_SINGLES) {
            dialogBinding.chipMediaSingles.isChecked = true
        } else {
            dialogBinding.chipMediaAlbums.isChecked = true
        }

        populateSourceChips(selectedMediaType, selectedSource)
        populateModeChips(selectedMediaType, selectedSource, selectedMode)
        populateQueueOrderChips(selectedQueueOrder)
        populateDecadeChips(selectedSource, existing?.decades.orEmpty().toSet())
        populateYearChips(selectedSource, existing?.years.orEmpty().toSet())
        updateSectionVisibility()

        dialogBinding.chipGroupMediaType.setOnCheckedStateChangeListener { _, checkedIds ->
            val nextType = if (checkedIds.contains(dialogBinding.chipMediaSingles.id)) {
                CustomPreset.MEDIA_SINGLES
            } else {
                CustomPreset.MEDIA_ALBUMS
            }
            if (nextType != selectedMediaType) {
                selectedMediaType = nextType
                populateSourceChips(nextType, selectedSource)
                populateModeChips(nextType, selectedSource, selectedMode)
                populateDecadeChips(selectedSource, selectedDecadeSet())
                populateYearChips(selectedSource, selectedYearSet())
                updateSectionVisibility()
                clearPreviewResult()
            }
        }

        // Genres multi-select chips
        val preselectedGenres = existing?.genres.orEmpty().toSet()
        CustomPreset.AVAILABLE_GENRES.forEach { genre ->
            val chip = createFilterChip(dialogBinding.chipGroupGenres, genre, genre, genre in preselectedGenres)
            chip.setOnCheckedChangeListener { _, _ -> clearPreviewResult() }
            dialogBinding.chipGroupGenres.addView(chip)
        }

        fun buildCurrentRollRequest(): RollRequest {
            val isDaily = selectedSource == "daily"
            val isRoughTrade = selectedSource == "rough_trade"
            val chosenDecades = if (isDaily || isRoughTrade) emptyList() else collectCheckedTags<Int>(dialogBinding.chipGroupDecades).sorted()
            val chosenYears = if (isRoughTrade) collectCheckedTags<Int>(dialogBinding.chipGroupYears).sorted() else emptyList()
            val chosenGenres = if (isDaily) emptyList() else collectCheckedTags<String>(dialogBinding.chipGroupGenres)
            val effectiveMode = if (isDaily) "any" else selectedMode
            val effectiveOrder = if (!isDaily && selectedMediaType == CustomPreset.MEDIA_SINGLES) {
                selectedQueueOrder
            } else {
                CustomPreset.ORDER_RANDOM
            }
            return RollRequest(
                source = selectedSource,
                mode = effectiveMode,
                queueOrder = effectiveOrder,
                decades = chosenDecades,
                years = chosenYears,
                genres = chosenGenres,
            )
        }

        dialogBinding.btnCheckMatches.setOnClickListener {
            val config = prefs.loadConfig()
            if (!config.isConfigured()) {
                dialogBinding.txtPreviewResult.visibility = View.VISIBLE
                dialogBinding.txtPreviewResult.text = "Save your Server URL and jbx_ token in Setup first."
                return@setOnClickListener
            }
            val req = buildCurrentRollRequest()
            dialogBinding.btnCheckMatches.isEnabled = false
            dialogBinding.btnCheckMatches.text = getString(R.string.btn_checking_matches)
            dialogBinding.txtPreviewResult.visibility = View.VISIBLE
            dialogBinding.txtPreviewResult.text = "Checking your library…"
            uiScope.launch {
                try {
                    val res = withContext(Dispatchers.IO) { apiClient.previewSelection(config, req) }
                    val noun = if (res.kind == "album") {
                        if (res.matchCount == 1) "album" else "albums"
                    } else {
                        if (res.matchCount == 1) "track" else "tracks"
                    }
                    if (res.matchCount == 0) {
                        dialogBinding.txtPreviewResult.text = "0 matching $noun — try removing a filter."
                    } else {
                        val examples = res.sample.take(3).joinToString(", ") {
                            if (it.artist.isNotBlank()) "${it.title} (${it.artist})" else it.title
                        }
                        dialogBinding.txtPreviewResult.text = if (examples.isNotBlank()) {
                            "Matches ${res.matchCount} $noun (e.g. $examples)"
                        } else {
                            "Matches ${res.matchCount} $noun"
                        }
                    }
                } catch (exc: Exception) {
                    dialogBinding.txtPreviewResult.text = exc.message ?: "Could not check matches."
                } finally {
                    dialogBinding.btnCheckMatches.isEnabled = true
                    dialogBinding.btnCheckMatches.text = getString(R.string.btn_check_matches)
                }
            }
        }

        val dialogTitleRes = when {
            existing == null -> R.string.customizer_title_new
            isStandard -> R.string.customizer_title_edit_standard
            else -> R.string.customizer_title_edit
        }

        MaterialAlertDialogBuilder(this)
            .setTitle(dialogTitleRes)
            .setView(dialogBinding.root)
            .setPositiveButton("Save") { _, _ ->
                val isDaily = selectedSource == "daily"
                val isRoughTrade = selectedSource == "rough_trade"
                val chosenDecades = if (isDaily || isRoughTrade) emptyList() else collectCheckedTags<Int>(dialogBinding.chipGroupDecades).sorted()
                val chosenYears = if (isRoughTrade) collectCheckedTags<Int>(dialogBinding.chipGroupYears).sorted() else emptyList()
                val chosenGenres = if (isDaily) emptyList() else collectCheckedTags<String>(dialogBinding.chipGroupGenres)
                val effectiveMode = if (isDaily) "any" else selectedMode
                val effectiveOrder = if (!isDaily && selectedMediaType == CustomPreset.MEDIA_SINGLES) {
                    selectedQueueOrder
                } else {
                    CustomPreset.ORDER_RANDOM
                }
                val typedTitle = dialogBinding.inputPresetTitle.text?.toString().orEmpty().trim()
                val finalTitle = typedTitle.ifEmpty {
                    CustomPreset.suggestedTitle(
                        mediaType = selectedMediaType,
                        source = selectedSource,
                        mode = effectiveMode,
                        decades = chosenDecades,
                        genres = chosenGenres,
                        years = chosenYears,
                    )
                }

                val savedPreset = CustomPreset(
                    id = existing?.id ?: UUID.randomUUID().toString(),
                    title = finalTitle,
                    mediaType = if (isDaily) CustomPreset.MEDIA_ALBUMS else selectedMediaType,
                    source = selectedSource,
                    mode = effectiveMode,
                    queueOrder = effectiveOrder,
                    decades = chosenDecades,
                    years = chosenYears,
                    genres = chosenGenres,
                    hidden = existing?.hidden ?: false,
                )

                val targetList = if (isStandard) standardPresets else customPresets
                if (existing == null) {
                    targetList.add(savedPreset)
                } else {
                    val idx = targetList.indexOfFirst { it.id == existing.id }
                    if (idx >= 0) {
                        targetList[idx] = savedPreset
                    } else {
                        targetList.add(savedPreset)
                    }
                }
                if (isStandard) {
                    prefs.saveStandardPresets(standardPresets)
                } else {
                    prefs.saveCustomPresets(customPresets)
                }
                renderAllPresets()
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
        if (isBusy) return
        setBusy(true)
        showStatus("Spinning \"$label\"…")
        uiScope.launch {
            try {
                val result = withContext(Dispatchers.IO) { apiClient.rollAndPlay(config, rollRequest) }
                showStatus("Playing: ${result.title} — ${result.artist}", showSnackbar = true)
            } catch (exc: Exception) {
                showStatus(exc.message ?: "Spin failed.", showSnackbar = true)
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
                            showStatus("Update available: v${info.versionName} (build #${info.versionCode}).", showSnackbar = true)
                        }
                    }
                    is UpdateCheckResult.UpToDate -> {
                        pendingUpdate = null
                        binding.cardUpdateBanner.visibility = View.GONE
                        clearCachedUpdateApks()
                        if (manual) {
                            showStatus(
                                "You are on the latest version (v${BuildConfig.VERSION_NAME}, build #${BuildConfig.VERSION_CODE}).",
                                showSnackbar = true,
                            )
                        }
                    }
                    is UpdateCheckResult.Failed -> {
                        if (manual) {
                            showStatus("Could not check for updates: ${result.reason}", showSnackbar = true)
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
        isBusy = busy
        binding.progressBusy.visibility = if (busy) View.VISIBLE else View.GONE
        binding.btnSave.isEnabled = !busy
        binding.btnTestConnection.isEnabled = !busy
        binding.btnNewPreset.isEnabled = !busy
        binding.btnResetStandard.isEnabled = !busy
        binding.btnExportProfiles.isEnabled = !busy
        binding.btnImportProfiles.isEnabled = !busy

        listOf(
            binding.containerCustomPresets,
            binding.containerStandardPresets,
            binding.containerHiddenPresets,
        ).forEach { container ->
            for (i in 0 until container.childCount) {
                val card = container.getChildAt(i)
                card.findViewById<MaterialButton?>(R.id.btnPresetPlay)?.isEnabled = !busy
                card.findViewById<MaterialButton?>(R.id.btnPresetMoveUp)?.isEnabled = !busy
                card.findViewById<MaterialButton?>(R.id.btnPresetMoveDown)?.isEnabled = !busy
                card.findViewById<MaterialButton?>(R.id.btnPresetDuplicate)?.isEnabled = !busy
                card.findViewById<MaterialButton?>(R.id.btnPresetToggleHide)?.isEnabled = !busy
                card.findViewById<MaterialButton?>(R.id.btnPresetEdit)?.isEnabled = !busy
                card.findViewById<MaterialButton?>(R.id.btnPresetDelete)?.isEnabled = !busy
            }
        }
        if (!busy) {
            renderAllPresets()
        }
    }

    companion object {
        private const val STATE_SETUP_EXPANDED = "state_setup_expanded"
        private const val STATE_HIDDEN_EXPANDED = "state_hidden_expanded"
    }
}
