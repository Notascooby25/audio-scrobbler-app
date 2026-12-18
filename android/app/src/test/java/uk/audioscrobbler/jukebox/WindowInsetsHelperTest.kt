package uk.audioscrobbler.jukebox

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class WindowInsetsHelperTest {

    @Test
    fun combinePadding_addsStatusAndNavigationBarInsetsToBasePadding() {
        val result = WindowInsetsHelper.combinePadding(
            basePadding = EdgeInsets(left = 10, top = 0, right = 10, bottom = 0),
            systemBars = EdgeInsets(left = 0, top = 118, right = 0, bottom = 64),
            displayCutout = EdgeInsets(left = 0, top = 0, right = 0, bottom = 0),
        )

        assertEquals(EdgeInsets(left = 10, top = 118, right = 10, bottom = 64), result)
    }

    @Test
    fun combinePadding_prefersLargerDisplayCutoutOverStatusBar() {
        val result = WindowInsetsHelper.combinePadding(
            basePadding = EdgeInsets(left = 0, top = 0, right = 0, bottom = 0),
            systemBars = EdgeInsets(left = 0, top = 96, right = 0, bottom = 48),
            displayCutout = EdgeInsets(left = 88, top = 132, right = 0, bottom = 0),
        )

        assertEquals(EdgeInsets(left = 88, top = 132, right = 0, bottom = 48), result)
    }

    @Test
    fun combinePadding_expandsBottomForImeKeyboardWhenOpen() {
        val result = WindowInsetsHelper.combinePadding(
            basePadding = EdgeInsets(left = 0, top = 0, right = 0, bottom = 0),
            systemBars = EdgeInsets(left = 0, top = 100, right = 0, bottom = 60),
            displayCutout = EdgeInsets(left = 0, top = 0, right = 0, bottom = 0),
            ime = EdgeInsets(left = 0, top = 0, right = 0, bottom = 780),
        )

        assertEquals(EdgeInsets(left = 0, top = 100, right = 0, bottom = 780), result)
    }

    @Test
    fun activityMainLayout_configuresRootScrollViewForInsetPadding() {
        val candidates = listOf(
            File("src/main/res/layout/activity_main.xml"),
            File("android/app/src/main/res/layout/activity_main.xml"),
        )
        val layoutFile = candidates.firstOrNull { it.exists() }
            ?: error("Could not locate activity_main.xml from ${File(".").absolutePath}")
        val xml = layoutFile.readText()
        assertTrue(xml.contains("android:id=\"@+id/headerBar\""))
        assertTrue(xml.contains("android:id=\"@+id/scrollMain\""))
        assertTrue(xml.contains("android:clipToPadding=\"false\""))
    }
}
