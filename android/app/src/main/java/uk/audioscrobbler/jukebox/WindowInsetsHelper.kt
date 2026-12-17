package uk.audioscrobbler.jukebox

data class EdgeInsets(
    val left: Int,
    val top: Int,
    val right: Int,
    val bottom: Int,
)

object WindowInsetsHelper {
    fun combinePadding(
        basePadding: EdgeInsets,
        systemBars: EdgeInsets,
        displayCutout: EdgeInsets,
        ime: EdgeInsets = EdgeInsets(0, 0, 0, 0),
    ): EdgeInsets {
        return EdgeInsets(
            left = basePadding.left + maxOf(systemBars.left, displayCutout.left, ime.left),
            top = basePadding.top + maxOf(systemBars.top, displayCutout.top, ime.top),
            right = basePadding.right + maxOf(systemBars.right, displayCutout.right, ime.right),
            bottom = basePadding.bottom + maxOf(systemBars.bottom, displayCutout.bottom, ime.bottom),
        )
    }
}
