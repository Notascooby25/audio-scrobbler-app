package uk.audioscrobbler.jukebox

import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.TextView
import androidx.recyclerview.widget.DiffUtil
import androidx.recyclerview.widget.ListAdapter
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton

data class PresetListItem(
    val preset: CustomPreset,
    val isStandard: Boolean,
    val inHiddenSection: Boolean,
    val showReorderButtons: Boolean,
    val canMoveUp: Boolean,
    val canMoveDown: Boolean,
    val isBusy: Boolean,
)

class PresetListAdapter(
    private val onPlay: (CustomPreset) -> Unit,
    private val onMoveUp: (CustomPreset, Boolean) -> Unit,
    private val onMoveDown: (CustomPreset, Boolean) -> Unit,
    private val onDuplicate: (CustomPreset) -> Unit,
    private val onToggleHide: (CustomPreset, Boolean) -> Unit,
    private val onEdit: (CustomPreset, Boolean) -> Unit,
    private val onDelete: (CustomPreset, Boolean) -> Unit,
) : ListAdapter<PresetListItem, PresetListAdapter.ViewHolder>(DIFF_CALLBACK) {

    class ViewHolder(view: View) : RecyclerView.ViewHolder(view) {
        val txtTitle: TextView = view.findViewById(R.id.txtPresetTitle)
        val txtSummary: TextView = view.findViewById(R.id.txtPresetSummary)
        val btnPlay: MaterialButton = view.findViewById(R.id.btnPresetPlay)
        val btnMoveUp: MaterialButton = view.findViewById(R.id.btnPresetMoveUp)
        val btnMoveDown: MaterialButton = view.findViewById(R.id.btnPresetMoveDown)
        val btnDuplicate: MaterialButton = view.findViewById(R.id.btnPresetDuplicate)
        val btnToggleHide: MaterialButton = view.findViewById(R.id.btnPresetToggleHide)
        val btnEdit: MaterialButton = view.findViewById(R.id.btnPresetEdit)
        val btnDelete: MaterialButton = view.findViewById(R.id.btnPresetDelete)
    }

    override fun onCreateViewHolder(parent: ViewGroup, viewType: Int): ViewHolder {
        val card = LayoutInflater.from(parent.context).inflate(R.layout.item_custom_preset, parent, false)
        return ViewHolder(card)
    }

    override fun onBindViewHolder(holder: ViewHolder, position: Int) {
        bindHolder(holder, getItem(position))
    }

    fun renderInto(container: ViewGroup, items: List<PresetListItem>) {
        val inflater = LayoutInflater.from(container.context)
        for (i in items.indices) {
            val child = if (i < container.childCount) {
                container.getChildAt(i)
            } else {
                inflater.inflate(R.layout.item_custom_preset, container, false).also {
                    container.addView(it)
                }
            }
            val holder = (child.tag as? ViewHolder) ?: ViewHolder(child).also { child.tag = it }
            bindHolder(holder, items[i])
        }
        while (container.childCount > items.size) {
            container.removeViewAt(container.childCount - 1)
        }
    }

    private fun bindHolder(holder: ViewHolder, item: PresetListItem) {
        val preset = item.preset
        val ctx = holder.itemView.context

        holder.txtTitle.text = preset.title
        holder.txtSummary.text = preset.summaryLabel()

        holder.btnPlay.isEnabled = !item.isBusy
        holder.btnPlay.contentDescription = ctx.getString(R.string.cd_play_preset, preset.title)
        holder.btnPlay.setOnClickListener {
            if (!item.isBusy) {
                onPlay(preset)
            }
        }

        if (!item.showReorderButtons) {
            holder.btnMoveUp.visibility = View.GONE
            holder.btnMoveDown.visibility = View.GONE
            holder.btnMoveUp.setOnClickListener(null)
            holder.btnMoveDown.setOnClickListener(null)
        } else {
            holder.btnMoveUp.visibility = View.VISIBLE
            holder.btnMoveDown.visibility = View.VISIBLE
            holder.btnMoveUp.isEnabled = !item.isBusy && item.canMoveUp
            holder.btnMoveDown.isEnabled = !item.isBusy && item.canMoveDown
            holder.btnMoveUp.contentDescription = ctx.getString(R.string.cd_move_up_preset, preset.title)
            holder.btnMoveDown.contentDescription = ctx.getString(R.string.cd_move_down_preset, preset.title)
            holder.btnMoveUp.setOnClickListener { onMoveUp(preset, item.isStandard) }
            holder.btnMoveDown.setOnClickListener { onMoveDown(preset, item.isStandard) }
        }

        holder.btnDuplicate.isEnabled = !item.isBusy
        holder.btnDuplicate.contentDescription = ctx.getString(R.string.cd_duplicate_preset, preset.title)
        holder.btnDuplicate.setOnClickListener { onDuplicate(preset) }

        holder.btnToggleHide.isEnabled = !item.isBusy
        holder.btnToggleHide.text = ctx.getString(if (preset.hidden) R.string.btn_unhide_preset else R.string.btn_hide_preset)
        holder.btnToggleHide.contentDescription = ctx.getString(
            if (preset.hidden) R.string.cd_unhide_preset else R.string.cd_hide_preset,
            preset.title,
        )
        holder.btnToggleHide.setOnClickListener { onToggleHide(preset, item.isStandard) }

        holder.btnEdit.isEnabled = !item.isBusy
        holder.btnEdit.contentDescription = ctx.getString(R.string.cd_edit_preset, preset.title)
        holder.btnEdit.setOnClickListener { onEdit(preset, item.isStandard) }

        holder.btnDelete.isEnabled = !item.isBusy
        holder.btnDelete.contentDescription = ctx.getString(R.string.cd_delete_preset, preset.title)
        holder.btnDelete.setOnClickListener { onDelete(preset, item.isStandard) }
    }

    companion object {
        private val DIFF_CALLBACK = object : DiffUtil.ItemCallback<PresetListItem>() {
            override fun areItemsTheSame(oldItem: PresetListItem, newItem: PresetListItem): Boolean {
                return oldItem.preset.id == newItem.preset.id && oldItem.isStandard == newItem.isStandard
            }

            override fun areContentsTheSame(oldItem: PresetListItem, newItem: PresetListItem): Boolean {
                return oldItem == newItem
            }
        }
    }
}
