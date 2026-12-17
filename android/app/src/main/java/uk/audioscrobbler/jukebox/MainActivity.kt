package uk.audioscrobbler.jukebox

import android.os.Bundle
import android.widget.ArrayAdapter
import androidx.appcompat.app.AppCompatActivity
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import uk.audioscrobbler.jukebox.databinding.ActivityMainBinding

class MainActivity : AppCompatActivity() {

    private lateinit var binding: ActivityMainBinding
    private lateinit var prefs: SecurePreferences
    private val apiClient = JukeboxApiClient()
    private val uiScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)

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
        super.onCreate(savedInstanceState)
        binding = ActivityMainBinding.inflate(layoutInflater)
        setContentView(binding.root)

        prefs = SecurePreferences(applicationContext)
        loadSavedSettings()

        val labels = spinOptions.map { it.first }
        val adapter = ArrayAdapter(this, android.R.layout.simple_spinner_dropdown_item, labels)
        binding.spinnerSpinSource.adapter = adapter

        binding.btnSave.setOnClickListener {
            saveFromInputs(showStatus = true)
        }

        binding.btnTestConnection.setOnClickListener {
            val config = saveFromInputs(showStatus = false) ?: return@setOnClickListener
            runTestConnection(config)
        }

        binding.btnTestSpin.setOnClickListener {
            val config = saveFromInputs(showStatus = false) ?: return@setOnClickListener
            val index = binding.spinnerSpinSource.selectedItemPosition.coerceIn(0, spinOptions.lastIndex)
            runTestSpin(config, spinOptions[index].second)
        }
    }

    override fun onDestroy() {
        uiScope.cancel()
        super.onDestroy()
    }

    private fun loadSavedSettings() {
        val saved = prefs.loadConfig()
        binding.inputServerUrl.setText(saved.serverUrl)
        binding.inputJukeboxToken.setText(saved.jukeboxToken)
        binding.inputCfClientId.setText(saved.cfClientId)
        binding.inputCfClientSecret.setText(saved.cfClientSecret)
    }

    private fun saveFromInputs(showStatus: Boolean): JukeboxConfig? {
        val rawUrl = binding.inputServerUrl.text?.toString().orEmpty()
        val token = binding.inputJukeboxToken.text?.toString().orEmpty().trim()
        val cfId = binding.inputCfClientId.text?.toString().orEmpty().trim()
        val cfSecret = binding.inputCfClientSecret.text?.toString().orEmpty().trim()

        val normalizedUrl = try {
            JukeboxConfig.normalizeBaseUrl(rawUrl)
        } catch (exc: IllegalArgumentException) {
            binding.txtStatus.text = exc.message
            return null
        }

        if (token.isEmpty()) {
            binding.txtStatus.text = "Enter your jbx_ shortcut token from Settings → General → Album Jukebox."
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
        if (showStatus) {
            binding.txtStatus.text = "Settings saved securely on this device."
        }
        return config
    }

    private fun runTestConnection(config: JukeboxConfig) {
        setBusy(true)
        binding.txtStatus.text = "Checking connection…"
        uiScope.launch {
            try {
                val menu = withContext(Dispatchers.IO) { apiClient.fetchCarMenu(config) }
                val dailyText = menu.dailyPick?.let { "${it.title} — ${it.artist}" } ?: "No daily pick available"
                val count = menu.forgottenFavorites.size
                binding.txtStatus.text = "Connected!\nDaily Pick: $dailyText\nForgotten Favourites loaded: $count"
            } catch (exc: Exception) {
                binding.txtStatus.text = exc.message ?: "Connection failed."
            } finally {
                setBusy(false)
            }
        }
    }

    private fun runTestSpin(config: JukeboxConfig, rollRequest: RollRequest) {
        setBusy(true)
        binding.txtStatus.text = "Spinning Jukebox…"
        uiScope.launch {
            try {
                val result = withContext(Dispatchers.IO) { apiClient.rollAndPlay(config, rollRequest) }
                binding.txtStatus.text = "Playing: ${result.title} — ${result.artist}"
            } catch (exc: Exception) {
                binding.txtStatus.text = exc.message ?: "Spin failed."
            } finally {
                setBusy(false)
            }
        }
    }

    private fun setBusy(busy: Boolean) {
        binding.btnSave.isEnabled = !busy
        binding.btnTestConnection.isEnabled = !busy
        binding.btnTestSpin.isEnabled = !busy
    }
}
