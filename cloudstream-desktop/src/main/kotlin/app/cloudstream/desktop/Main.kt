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
    try {
        application {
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
        val details = t.stackTraceToString()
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
                        Text(details, style = MaterialTheme.typography.bodySmall)
                        Spacer(Modifier.height(16.dp))
                        Button(onClick = {
                            Toolkit.getDefaultToolkit().systemClipboard.setContents(StringSelection(details), null)
                        }) {
                            Text("Copy details")
                        }
                    }
                }
            }
        }
    }
}