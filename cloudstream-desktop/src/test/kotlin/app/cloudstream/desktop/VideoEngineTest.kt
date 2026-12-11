package app.cloudstream.desktop

import app.cloudstream.desktop.ui.VideoEngine
import org.junit.jupiter.api.condition.DisabledOnOs
import org.junit.jupiter.api.condition.OS
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse

/**
 * The embedded player has to degrade to the external player when VLC is missing, so engine
 * discovery must answer instead of throwing. This machine may or may not have VLC installed.
 */
@DisabledOnOs(OS.LINUX, disabledReason = "VLC discovery can hang on the Linux CI runner")
class VideoEngineTest {
    @Test
    fun `discovery answers without throwing and reports a status`() {
        val path = VideoEngine.nativePath

        assertEquals(path != null, VideoEngine.available)
        assertFalse(VideoEngine.description().isBlank())
    }
}
