package app.cloudstream.desktop

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import androidx.compose.ui.window.rememberWindowState
import app.cloudstream.desktop.ui.App
import java.awt.Dimension
import java.awt.Toolkit
import java.awt.datatransfer.StringSelection

fun main() {
    var fatal: Throwable? = null
    val previousHandler = Thread.getDefaultUncaughtExceptionHandler()
    // Composition runs on the main/UI thread; capture anything that escapes the try below so a
    // failure in App() still reaches the error screen instead of a blank window.
    Thread.setDefaultUncaughtExceptionHandler { thread, throwable ->
        fatal = throwable
        previousHandler?.uncaughtException(thread, throwable)
    }
    try {
        // exitProcessOnException = false keeps a composition failure from killing the JVM before
        // it can be reported here.
        application(false) {
            Window(
                onCloseRequest = ::exitApplication,
                title = "CineVault",
                state = rememberWindowState(size = DpSize(1180.dp, 760.dp)),
            ) {
                window.minimumSize = Dimension(960, 640)
                // App() applies CloudStreamTheme itself so Layout -> App theme can switch it live.
                App()
            }
        }
    } catch (t: Throwable) {
        fatal = t
    }
    val error = fatal ?: return
    application {
        Window(
            onCloseRequest = ::exitApplication,
            title = "CineVault",
            state = rememberWindowState(size = DpSize(1180.dp, 760.dp)),
        ) {
            window.minimumSize = Dimension(960, 640)
            Surface(Modifier.fillMaxSize()) {
                Column(
                    modifier = Modifier.fillMaxSize().padding(24.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.Center,
                ) {
                    Text("CineVault could not start", style = MaterialTheme.typography.headlineSmall)
                    Spacer(Modifier.height(12.dp))
                    Text(error.stackTraceToString(), style = MaterialTheme.typography.bodySmall)
                    Spacer(Modifier.height(16.dp))
                    Button(onClick = {
                        Toolkit.getDefaultToolkit().systemClipboard.setContents(StringSelection(error.stackTraceToString()), null)
                    }) {
                        Text("Copy details")
                    }
                }
            }
        }
    }
}