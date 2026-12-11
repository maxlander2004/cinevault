package app.cloudstream.desktop.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.AccountCircle
import androidx.compose.material.icons.outlined.ArrowBack
import androidx.compose.material.icons.outlined.Backup
import androidx.compose.material.icons.outlined.Extension
import androidx.compose.material.icons.outlined.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Language
import androidx.compose.material.icons.outlined.Layers
import androidx.compose.material.icons.outlined.Palette
import androidx.compose.material.icons.outlined.PlayCircle
import androidx.compose.material.icons.outlined.Security
import androidx.compose.material.icons.outlined.Slideshow
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.cloudstream.desktop.api.Catalog
import app.cloudstream.desktop.api.ItemType
import app.cloudstream.desktop.core.Accounts
import app.cloudstream.desktop.core.AppUpdates
import app.cloudstream.desktop.core.Backup
import app.cloudstream.desktop.core.Doh
import app.cloudstream.desktop.core.ExtensionHost
import app.cloudstream.desktop.core.Settings
import app.cloudstream.desktop.core.SubtitleSearch
import app.cloudstream.desktop.core.TorrentEngine
import app.cloudstream.desktop.core.TrackingProvider
import app.cloudstream.desktop.core.UpdateCheck
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.awt.Desktop

/** Which settings section is open, mirroring the original app's settings pages. */
enum class SettingsPage(val label: String, val icon: ImageVector, val summary: String) {
    Root("Settings", Icons.Outlined.Palette, ""),
    General("General", Icons.Outlined.Language, "Downloads, player command, network"),
    Player("Player", Icons.Outlined.PlayCircle, "Playback and subtitle options"),
    Providers("Providers", Icons.Outlined.Extension, "Languages, media types, NSFW"),
    Ui("UI", Icons.Outlined.Slideshow, "App theme, accent color, poster UI"),
    Layout("Layout", Icons.Outlined.Layers, "Poster size and title placement"),
    UpdatesBackup("Updates and Backup", Icons.Outlined.Backup, "App updates, plugins, backup"),
    Extensions("Extensions", Icons.Outlined.Extension, "Install and manage extensions"),
    Accounts("Accounts and Security", Icons.Outlined.Security, "Account and security settings"),
}

// ------------------------------------------------------------------ shared pieces

@Composable
internal fun SectionLabel(text: String) {
    Text(
        text.uppercase(),
        color = MaterialTheme.colorScheme.onSurfaceVariant,
        fontSize = 11.sp,
        fontWeight = FontWeight.Medium,
        modifier = Modifier.padding(top = 18.dp, bottom = 6.dp),
    )
}

@Composable
internal fun SettingsGroup(content: @Composable ColumnScope.() -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(MaterialTheme.colorScheme.surface),
        content = content,
    )
}

@Composable
internal fun GroupDivider() {
    HorizontalDivider(color = MaterialTheme.colorScheme.surfaceVariant, thickness = 1.dp)
}

@Composable
fun SettingsRow(
    title: String,
    subtitle: String? = null,
    icon: ImageVector? = null,
    enabled: Boolean = true,
    onClick: (() -> Unit)? = null,
    trailing: (@Composable () -> Unit)? = null,
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(MaterialTheme.colorScheme.surface)
            .clickable(enabled = enabled && onClick != null) { onClick?.invoke() }
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        if (icon != null) {
            Icon(
                icon,
                contentDescription = null,
                tint = if (enabled) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.4f),
                modifier = Modifier.size(22.dp),
            )
            Spacer(Modifier.width(14.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(
                title,
                color = MaterialTheme.colorScheme.onSurface.copy(alpha = if (enabled) 1f else 0.45f),
                fontSize = 15.sp,
            )
            if (subtitle != null) {
                Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }
        }
        trailing?.invoke()
    }
}

@Composable
fun SwitchRow(
    title: String,
    subtitle: String? = null,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
) {
    SettingsRow(
        title = title,
        subtitle = subtitle,
        trailing = { Switch(checked = checked, onCheckedChange = onCheckedChange) },
    )
}

@Composable
private fun SliderRow(
    title: String,
    subtitle: String,
    value: Int,
    range: IntRange,
    onChange: (Int) -> Unit,
) {
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(MaterialTheme.colorScheme.surface)
            .padding(horizontal = 14.dp, vertical = 12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(title, color = MaterialTheme.colorScheme.onSurface, fontSize = 15.sp)
                Text(subtitle, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }
            Text("$value", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium)
        }
        Slider(
            value = value.toFloat(),
            onValueChange = { onChange(it.toInt()) },
            valueRange = range.first.toFloat()..range.last.toFloat(),
        )
    }
}

@Composable
private fun SectionHeader(title: String, onBack: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = onBack) {
            Icon(
                Icons.Outlined.ArrowBack,
                contentDescription = "Back",
                tint = MaterialTheme.colorScheme.onBackground,
            )
        }
        Spacer(Modifier.width(8.dp))
        Text(
            title,
            style = MaterialTheme.typography.headlineSmall,
            color = MaterialTheme.colorScheme.onBackground,
        )
    }
    Spacer(Modifier.height(14.dp))
}

@Composable
private fun ChoiceDialog(
    title: String,
    choices: List<Pair<String, String>>,
    selected: String,
    onSelect: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title) },
        text = {
            Column {
                choices.forEach { (value, label) ->
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(8.dp))
                            .clickable {
                                onSelect(value)
                                onDismiss()
                            }
                            .padding(vertical = 8.dp, horizontal = 4.dp),
                    ) {
                        RadioButton(selected = value == selected, onClick = null)
                        Spacer(Modifier.width(10.dp))
                        Text(label, color = MaterialTheme.colorScheme.onSurface)
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = onDismiss) { Text("Close") } },
    )
}

// ------------------------------------------------------------------ general

@Composable
fun GeneralSettings(
    settings: Settings,
    onBack: () -> Unit,
    onStatus: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var dohPicker by remember { mutableStateOf(false) }
    var showDownloadDirPicker by remember { mutableStateOf(false) }
    SectionHeader("General", onBack)

    SectionLabel("Downloads")
    SettingsGroup {
        SwitchRow(
            title = "Download subtitles",
            subtitle = "Save subtitle tracks next to the downloaded file",
            checked = settings.downloadSubtitles,
            onCheckedChange = {
                settings.downloadSubtitles = it
                onStatus(if (it) "Subtitles enabled" else "Subtitles disabled")
            },
        )
        GroupDivider()
        SwitchRow(
            title = "Archive downloaded files",
            subtitle = "Store finished downloads in the archive folder",
            checked = settings.archiveDownloads,
            onCheckedChange = {
                settings.archiveDownloads = it
                onStatus("Archive setting updated")
            },
        )
        GroupDivider()
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 12.dp),
        ) {
            Column(Modifier.weight(1f)) {
                Text("Download folder", color = MaterialTheme.colorScheme.onSurface, fontSize = 15.sp)
                Text(
                    settings.downloadsDir,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 11.sp,
                    fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            TextButton(onClick = {
                val dialog = javax.swing.JFileChooser(settings.downloadsDir)
                dialog.fileSelectionMode = javax.swing.JFileChooser.DIRECTORIES_ONLY
                if (dialog.showOpenDialog(null) == javax.swing.JFileChooser.APPROVE_OPTION) {
                    dialog.selectedFile?.absolutePath?.let { settings.downloadsDir = it }
                    onStatus("Download folder updated")
                }
            }) { Text("Change") }
        }
    }

    SectionLabel("Player")
    SettingsGroup {
        OutlinedTextField(
            value = settings.playerCommand,
            onValueChange = { settings.playerCommand = it },
            label = { Text("Player command") },
            placeholder = { Text("mpv --no-video %s") },
            modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp),
        )
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 4.dp)) {
            Button(onClick = {
                val cmd = settings.playerCommand.trim()
                if (cmd.isNotBlank()) {
                    val r = runCatching {
                        val p = ProcessBuilder(*cmd.replace("%s", "https://example.com").split(" ").toTypedArray()).start()
                        p.destroy()
                    }
                    onStatus(if (r.isSuccess) "Player command OK" else "Player command failed")
                }
            }) { Text("Test") }
            Spacer(Modifier.width(8.dp))
            Text("Use %s as the file placeholder.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
        }
    }

    SectionLabel("Network and proxy")
    SettingsGroup {
        SettingsRow(
            title = "DNS-over-HTTPS",
            subtitle = "Name lookups go through the chosen resolver",
            onClick = { dohPicker = true },
            trailing = {
                Text(
                    Settings.dohProviders[settings.doh] ?: "Off",
                    color = MaterialTheme.colorScheme.primary,
                    fontSize = 13.sp,
                )
            },
        )
        GroupDivider()
        SwitchRow(
            title = "Github proxy (jsDelivr)",
            subtitle = "Bypass raw.githubusercontent.com blocking",
            checked = settings.githubProxy,
            onCheckedChange = { settings.githubProxy = it },
        )
    }
    if (dohPicker) {
        ChoiceDialog(
            title = "DNS-over-HTTPS",
            choices = Settings.dohProviders.map { (value, label) -> value to label },
            selected = settings.doh,
            onSelect = { value ->
                settings.doh = value
                onStatus(
                    if (Doh.endpoint(value) == null) {
                        "DNS-over-HTTPS off — using the system resolver"
                    } else {
                        "DNS-over-HTTPS: ${Settings.dohProviders[value]}"
                    },
                )
            },
            onDismiss = { dohPicker = false },
        )
    }

    Spacer(Modifier.height(14.dp))
    Button(
        onClick = {
            scope.launch {
                onStatus("Saving…")
                withContext(Dispatchers.IO) { settings.save() }
                onStatus("Settings saved")
            }
        },
        modifier = Modifier.fillMaxWidth(),
    ) {
        Text("Save settings")
    }
}

// ------------------------------------------------------------------ player

@Composable
fun PlayerSettings(
    settings: Settings,
    onBack: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var osUser by remember { mutableStateOf(settings.openSubtitlesUser) }
    var osPassword by remember { mutableStateOf("") }
    var osBusy by remember { mutableStateOf(false) }
    var osMessage by remember { mutableStateOf<String?>(null) }
    var subtitleSize by remember { mutableStateOf(14) }

    SectionHeader("Player", onBack)

    SectionLabel("In-app playback")
    SettingsGroup {
        SettingsRow(
            title = "In-app player (VLC)",
            subtitle = VideoEngine.description(),
            trailing = {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Chip(label = if (VideoEngine.available) "Found" else "Not found")
                    Spacer(Modifier.width(8.dp))
                    Switch(
                        checked = settings.inAppPlayer && VideoEngine.available,
                        onCheckedChange = { settings.inAppPlayer = it },
                        enabled = VideoEngine.available,
                    )
                }
            },
        )
        GroupDivider()
        SwitchRow(
            title = "Autoplay next episode",
            subtitle = "Start the next episode when one finishes",
            checked = settings.autoplayNext,
            onCheckedChange = { settings.autoplayNext = it },
        )
        GroupDivider()
        SwitchRow(
            title = "Resume from last position",
            subtitle = "Continue where playback was left",
            checked = settings.resumePlayback,
            onCheckedChange = { settings.resumePlayback = it },
        )
    }

    SectionLabel("Subtitles")
    SettingsGroup {
        SwitchRow(
            title = "Load subtitles automatically",
            subtitle = "Turn on a subtitle track when an episode starts",
            checked = settings.subtitleAutoLoad,
            onCheckedChange = { settings.subtitleAutoLoad = it },
        )
        GroupDivider()
        OutlinedTextField(
            value = settings.subtitleLanguage,
            onValueChange = { settings.subtitleLanguage = it },
            label = { Text("Preferred subtitle language") },
            placeholder = { Text("en") },
            singleLine = true,
            modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp),
        )
        GroupDivider()
        Column(Modifier.fillMaxWidth().padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Subtitle size", color = MaterialTheme.colorScheme.onSurface, fontSize = 15.sp, modifier = Modifier.weight(1f))
                Text("$subtitleSize", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium)
            }
            Slider(
                value = subtitleSize.toFloat(),
                onValueChange = { subtitleSize = it.toInt() },
                valueRange = 8f..32f,
            )
            Text(
                "The quick brown fox",
                fontSize = subtitleSize.sp,
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
        Text(
            "Subtitle files saved next to a download are picked up automatically.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.sp,
            modifier = Modifier.padding(start = 14.dp, top = 2.dp, bottom = 8.dp),
        )
    }

    SectionLabel("Subtitle search")
    SettingsGroup {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            FilterChip(
                selected = settings.subtitleProvider != SubtitleSearch.PROVIDER_SUBDL &&
                    settings.subtitleProvider != SubtitleSearch.PROVIDER_OPENSUBTITLES,
                onClick = { settings.subtitleProvider = "off" },
                label = { Text("Off") },
            )
            FilterChip(
                selected = settings.subtitleProvider == SubtitleSearch.PROVIDER_SUBDL,
                onClick = { settings.subtitleProvider = SubtitleSearch.PROVIDER_SUBDL },
                label = { Text("SubDL") },
            )
            FilterChip(
                selected = settings.subtitleProvider == SubtitleSearch.PROVIDER_OPENSUBTITLES,
                onClick = { settings.subtitleProvider = SubtitleSearch.PROVIDER_OPENSUBTITLES },
                label = { Text("OpenSubtitles") },
            )
        }
        when (settings.subtitleProvider) {
            SubtitleSearch.PROVIDER_SUBDL -> {
                OutlinedTextField(
                    value = settings.subdlApiKey,
                    onValueChange = { settings.subdlApiKey = it },
                    label = { Text("SubDL API key") },
                    placeholder = { Text("From subdl.com/panel/api") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth().padding(12.dp),
                )
                Text(
                    "Create a free key on your SubDL account; it is stored with the rest of your settings.",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(start = 14.dp, top = 2.dp, bottom = 8.dp),
                )
            }
            SubtitleSearch.PROVIDER_OPENSUBTITLES -> {
                val signedIn = settings.openSubtitlesToken.isNotBlank() &&
                    settings.openSubtitlesTokenExpires > System.currentTimeMillis()
                if (signedIn) {
                    Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "Signed in as ${settings.openSubtitlesUser.ifBlank { "OpenSubtitles" }}",
                            color = MaterialTheme.colorScheme.onSurface,
                            fontSize = 13.sp,
                            modifier = Modifier.weight(1f),
                        )
                        TextButton(onClick = {
                            settings.openSubtitlesToken = ""
                            settings.openSubtitlesTokenExpires = 0
                            osMessage = "Signed out"
                        }) { Text("Sign out") }
                    }
                } else {
                    OutlinedTextField(
                        value = osUser,
                        onValueChange = { osUser = it },
                        label = { Text("OpenSubtitles username") },
                        singleLine = true,
                        modifier = Modifier.fillMaxWidth().padding(12.dp),
                    )
                    OutlinedTextField(
                        value = osPassword,
                        onValueChange = { osPassword = it },
                        label = { Text("OpenSubtitles password") },
                        singleLine = true,
                        visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth().padding(12.dp),
                    )
                    Spacer(Modifier.height(6.dp))
                    Button(
                        onClick = {
                            scope.launch {
                                osBusy = true
                                osMessage = null
                                val result = SubtitleSearch.openSubtitlesLogin(osUser, osPassword)
                                osBusy = false
                                result.onSuccess { session ->
                                    settings.openSubtitlesToken = session.token
                                    settings.openSubtitlesTokenExpires =
                                        System.currentTimeMillis() + 23 * 60 * 60 * 1000L
                                    settings.openSubtitlesUser = session.username
                                    osUser = session.username
                                    osPassword = ""
                                    osMessage = "Signed in as ${session.username}"
                                }.onFailure { osMessage = it.message ?: "Sign-in failed" }
                            }
                        },
                        enabled = !osBusy,
                        modifier = Modifier.padding(12.dp),
                    ) { Text(if (osBusy) "Signing in…" else "Sign in to OpenSubtitles") }
                    Text(
                        "Search works without an account; OpenSubtitles requires this free login before it hands out downloads. The password is not saved — only the 24 hour token it returns.",
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(start = 14.dp, top = 6.dp, bottom = 8.dp),
                    )
                }
                osMessage?.let {
                    Text(
                        it,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(start = 14.dp, bottom = 6.dp),
                    )
                }
            }
            else -> Text(
                "Subtitle search is off. Subtitle files saved next to a download and the source's own tracks still work.",
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 12.sp,
                modifier = Modifier.padding(start = 14.dp, top = 2.dp, bottom = 8.dp),
            )
        }
        OutlinedTextField(
            value = settings.subtitleSearchLanguage,
            onValueChange = { settings.subtitleSearchLanguage = it },
            label = { Text("Subtitle search language") },
            placeholder = { Text("en") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        Text(
            "The player's subtitle menu then lists what the service has for the episode.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.sp,
            modifier = Modifier.padding(start = 14.dp, top = 2.dp, bottom = 8.dp),
        )
    }

    SectionLabel("Torrent streaming")
    SettingsGroup {
        SwitchRow(
            title = "Play torrent links",
            subtitle = TorrentEngine.status(settings.aria2Path),
            checked = settings.torrentEnabled,
            onCheckedChange = { settings.torrentEnabled = it },
        )
        GroupDivider()
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .padding(12.dp)
                .clip(RoundedCornerShape(8.dp))
                .background(MaterialTheme.colorScheme.error.copy(alpha = 0.12f))
                .padding(10.dp),
        ) {
            Text(
                "Torrents are your own responsibility. Your IP address and activity may be visible to others on the network.",
                color = MaterialTheme.colorScheme.error,
                fontSize = 12.sp,
            )
        }
        GroupDivider()
        OutlinedTextField(
            value = settings.aria2Path,
            onValueChange = { settings.aria2Path = it },
            label = { Text("aria2c path (optional)") },
            placeholder = { Text("/usr/bin/aria2c") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        OutlinedTextField(
            value = settings.torrentDir,
            onValueChange = { settings.torrentDir = it },
            label = { Text("Torrent data folder") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        Text(
            "Torrent links are fetched by aria2c and streamed to the player over localhost. Without aria2c installed, torrent providers can list content but cannot play it.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.sp,
            modifier = Modifier.padding(start = 14.dp, top = 2.dp, bottom = 8.dp),
        )
        GroupDivider()
        OutlinedTextField(
            value = settings.vlcPath,
            onValueChange = { settings.vlcPath = it },
            label = { Text("libvlc folder (optional)") },
            placeholder = { Text("/usr/lib/vlc") },
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
    }

    SectionLabel("Fallback player")
    SettingsGroup {
        OutlinedTextField(
            value = settings.playerCommand,
            onValueChange = { settings.playerCommand = it },
            label = { Text("External player command") },
            placeholder = { Text("mpv --no-video %s") },
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
    }
}

// ------------------------------------------------------------------ providers

@Composable
fun ProvidersSettings(
    settings: Settings,
    languages: List<String>,
    testTargets: List<Catalog>,
    onBack: () -> Unit,
) {
    var confirmNsfw by remember { mutableStateOf(false) }
    var nsfwPending by remember { mutableStateOf(false) }
    SectionHeader("Providers", onBack)

    SectionLabel("Provider languages")
    SettingsGroup {
        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (languages.isEmpty()) {
                Text("No provider languages configured.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
            } else {
                languages.forEach { lang ->
                    FilterChip(
                        selected = lang in settings.providerLanguages,
                        onClick = {
                            settings.providerLanguages = if (lang in settings.providerLanguages) {
                                settings.providerLanguages - lang
                            } else {
                                settings.providerLanguages + lang
                            }
                        },
                        label = { Text(lang.uppercase()) },
                    )
                }
            }
        }
    }

    SectionLabel("Media types")
    SettingsGroup {
        Row(
            modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            listOf("MOVIE" to "Movies", "SERIES" to "TV Series", "ANIME" to "Anime", "LIVE" to "Livestreams", "NSFW" to "NSFW").forEach { (media, label) ->
                FilterChip(
                    selected = settings.preferredMedia.isEmpty() || media in settings.preferredMedia,
                    onClick = {
                        val selected = settings.preferredMedia
                        settings.preferredMedia = when {
                            selected.isEmpty() -> listOf("MOVIE","SERIES","ANIME","LIVE") - media
                            media in selected -> selected - media
                            else -> selected + media
                        }
                    },
                    label = { Text(label) },
                )
            }
        }
        GroupDivider()
        SwitchRow(
            title = "Show dubbed / subbed",
            subtitle = "Show both dubbed and subbed versions",
            checked = settings.displayDubbedSubbed,
            onCheckedChange = { settings.displayDubbedSubbed = it },
        )
        GroupDivider()
        SwitchRow(
            title = "NSFW providers",
            subtitle = "Include providers flagged as NSFW",
            checked = settings.nsfwEnabled,
            onCheckedChange = { checked ->
                if (checked && !settings.nsfwEnabled) {
                    nsfwPending = true
                    confirmNsfw = true
                } else {
                    settings.nsfwEnabled = checked
                }
            },
        )
    }

    if (confirmNsfw) {
        AlertDialog(
            onDismissRequest = { confirmNsfw = false; nsfwPending = false },
            title = { Text("Enable NSFW providers?") },
            text = { Text("This will include providers flagged as NSFW.") },
            confirmButton = {
                TextButton(onClick = {
                    settings.nsfwEnabled = true
                    confirmNsfw = false
                    nsfwPending = false
                }) { Text("Enable") }
            },
            dismissButton = { TextButton(onClick = { confirmNsfw = false; nsfwPending = false }) { Text("Cancel") } },
        )
    }
}

// ------------------------------------------------------------------ layout

@Composable
fun LayoutSettings(
    settings: Settings,
    dark: Boolean,
    onThemeChange: (Boolean) -> Unit,
    onBack: () -> Unit,
) {
    SectionHeader("Layout", onBack)

    SettingsGroup {
        SwitchRow(
            title = "Dark theme",
            subtitle = "Use dark theme throughout the app",
            checked = dark,
            onCheckedChange = onThemeChange,
        )
        GroupDivider()
        Column(Modifier.fillMaxWidth().padding(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Poster size", color = MaterialTheme.colorScheme.onSurface, fontSize = 15.sp, modifier = Modifier.weight(1f))
                Text("${settings.posterSize + 3} columns", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 13.sp)
            }
            Slider(
                value = settings.posterSize.toFloat(),
                onValueChange = { settings.posterSize = it.toInt() },
                valueRange = 0f..5f,
            )
            // live preview of grid density
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                repeat((settings.posterSize + 3).coerceIn(3, 8)) {
                    Box(Modifier.weight(1f).height(40.dp).clip(RoundedCornerShape(4.dp)).background(MaterialTheme.colorScheme.surfaceVariant))
                }
            }
        }
        GroupDivider()
        SwitchRow(
            title = "Title under poster",
            subtitle = "Show the title below the artwork",
            checked = settings.posterTitleUnder,
            onCheckedChange = { settings.posterTitleUnder = it },
        )
        GroupDivider()
        SwitchRow(
            title = "Advanced search",
            subtitle = "Search all providers at once",
            checked = settings.advancedSearch,
            onCheckedChange = { settings.advancedSearch = it },
        )
    }
}

// ------------------------------------------------------------------ ui

@Composable
fun UiSettings(
    settings: Settings,
    dark: Boolean,
    onThemeChange: (Boolean) -> Unit,
    onAccentChange: (String) -> Unit,
    onBack: () -> Unit,
    onStatus: (String) -> Unit,
) {
    var showPosterUi by remember { mutableStateOf(false) }
    var hexInput by remember { mutableStateOf(settings.accentColor) }

    SectionHeader("UI", onBack)

    // Live preview card.
    SettingsGroup {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            repeat(4) {
                Box(Modifier.weight(1f).height(60.dp).clip(RoundedCornerShape(6.dp)).background(MaterialTheme.colorScheme.surfaceVariant))
            }
        }
    }

    SectionLabel("App theme")
    SettingsGroup {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("dark" to "Dark", "light" to "Light", "system" to "System").forEach { (value, label) ->
                FilterChip(
                    selected = settings.appTheme == value || (value == "dark" && settings.appTheme !in listOf("light","system")),
                    onClick = {
                        settings.appTheme = value
                        onThemeChange(value == "dark")
                    },
                    label = { Text(label) },
                )
            }
        }
    }

    SectionLabel("Accent color")
    SettingsGroup {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            val swatches = listOf("#F5B94A", "#3D50FA", "#F53B66", "#6200EA", "#00BFA5", "#FF1493", "#FF9800", "#4CAF50", "#2196F3", "#607D8B")
            swatches.forEach { hex ->
                Box(
                    modifier = Modifier
                        .size(32.dp)
                        .clip(RoundedCornerShape(999.dp))
                        .background(accentColor(hex))
                        .clickable {
                            settings.accentColor = hex
                            onAccentChange(hex)
                            onStatus("Accent color updated")
                        },
                )
            }
        }
        OutlinedTextField(
            value = hexInput,
            onValueChange = { hexInput = it; if (it.startsWith("#") && it.length == 7) { settings.accentColor = it; onAccentChange(it) } },
            label = { Text("Custom hex") },
            placeholder = { Text("#F5B94A") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
    }

    SectionLabel("Poster UI")
    SettingsGroup {
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            listOf(false to "Title on poster", true to "Title under poster").forEach { (under, label) ->
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(12.dp))
                        .background(if (settings.posterTitleUnder == under) MaterialTheme.colorScheme.primary.copy(alpha = 0.16f) else MaterialTheme.colorScheme.surfaceVariant)
                        .clickable {
                            settings.posterTitleUnder = under
                            onStatus(if (under) "Titles below posters" else "Titles over posters")
                        }
                        .padding(12.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Box(Modifier.width(40.dp).height(60.dp).clip(RoundedCornerShape(4.dp)).background(MaterialTheme.colorScheme.surface))
                    Spacer(Modifier.height(6.dp))
                    Text(label, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurface)
                }
            }
        }
    }
}

private fun accentColorOptions(): List<Pair<String, String>> = listOf(
    "#3D50FA" to "Blue (default)",
    "#F53B66" to "Red",
    "#6200EA" to "Purple",
    "#00BFA5" to "Green",
    "#FF1493" to "Pink",
    "#FF9800" to "Orange",
    "#4CAF50" to "Light green",
    "#2196F3" to "Light blue",
)

private fun posterUiOptions(): List<Pair<String, String>> = listOf(
    "under" to "Title below poster",
    "over" to "Title over poster",
)

// ------------------------------------------------------------------ root

@Composable
fun SettingsRootScreen(onOpen: (SettingsPage) -> Unit) {
    val sections: List<SettingsPage> = listOf(
        SettingsPage.General,
        SettingsPage.Player,
        SettingsPage.Providers,
        SettingsPage.Ui,
        SettingsPage.Layout,
        SettingsPage.UpdatesBackup,
        SettingsPage.Extensions,
        SettingsPage.Accounts,
    )

    Row(verticalAlignment = Alignment.CenterVertically) {
        Icon(
            Icons.Outlined.AccountCircle,
            contentDescription = null,
            tint = MaterialTheme.colorScheme.primary,
            modifier = Modifier.size(44.dp),
        )
        Spacer(Modifier.width(14.dp))
        Text("Default", style = MaterialTheme.typography.titleLarge, color = MaterialTheme.colorScheme.onBackground)
    }
    Spacer(Modifier.height(20.dp))

    sections.forEach { page ->
        SettingsRow(
            title = page.label,
            subtitle = page.summary,
            icon = page.icon,
            onClick = { onOpen(page) },
            trailing = { Icon(Icons.Outlined.KeyboardArrowRight, contentDescription = null) },
        )
    }
}

// ------------------------------------------------------------------ updates & backup


@Composable
fun UpdatesBackupSettings(
    settings: Settings,
    onBack: () -> Unit,
    onStatus: (String) -> Unit,
    onRefreshExtensions: () -> Unit,
    onUpdatePlugins: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    var updatingPlugins by remember { mutableStateOf(false) }
    var lastChecked by remember { mutableStateOf<String?>(null) }

    SectionHeader("Updates and Backup", onBack)

    // Update banner card.
    SettingsGroup {
        Column(Modifier.fillMaxWidth().padding(12.dp)) {
            Text("CineVault ${appVersion()}", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 15.sp)
            Text("Current version", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Button(onClick = {
                    scope.launch {
                        onStatus("Checking for updates…")
                        val check = withTimeoutOrNull(15_000) {
                            withContext(Dispatchers.IO) { AppUpdates.check(settings.installPrerelease) }
                        }
                        if (check?.newer == true) {
                            onStatus("Update ${check.version} available")
                            runCatching { Desktop.getDesktop().browse(java.net.URI(check.url)) }
                        } else {
                            onStatus("No update available")
                        }
                        lastChecked = java.time.LocalTime.now().toString().take(5)
                    }
                }) { Text("Check for updates") }
                lastChecked?.let { Text("Last checked $it", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, modifier = Modifier.align(Alignment.CenterVertically)) }
            }
        }
    }

    SectionLabel("Updates")
    SettingsGroup {
        SwitchRow(
            title = "Check for app updates on startup",
            subtitle = "Show a banner when a newer version is available",
            checked = settings.showAppUpdates,
            onCheckedChange = { settings.showAppUpdates = it },
        )
        GroupDivider()
        SwitchRow(
            title = "Automatically update plugins",
            subtitle = "Update installed extensions from the repository",
            checked = settings.autoPluginUpdates,
            onCheckedChange = { settings.autoPluginUpdates = it },
        )
        GroupDivider()
        SwitchRow(
            title = "Automatically download plugins",
            subtitle = "Install extensions that are missing locally",
            checked = settings.autoDownloadPlugins,
            onCheckedChange = { settings.autoDownloadPlugins = it },
        )
        GroupDivider()
        SettingsRow(
            title = "Refresh extension repositories",
            subtitle = "Re-fetch the repository list from the configured URLs",
            onClick = {
                scope.launch {
                    onStatus("Refreshing repositories…")
                    withContext(Dispatchers.IO) { onRefreshExtensions() }
                    onStatus("Repository refresh finished")
                }
            },
            trailing = { Icon(Icons.Outlined.KeyboardArrowRight, contentDescription = null) },
        )
        GroupDivider()
        SettingsRow(
            title = "Update plugins now",
            subtitle = "Update everything the repositories offer newer versions of",
            onClick = {
                scope.launch {
                    updatingPlugins = true
                    onStatus("Updating plugins…")
                    withContext(Dispatchers.IO) { onUpdatePlugins() }
                    updatingPlugins = false
                    onStatus("Plugin update finished")
                }
            },
            trailing = {
                if (updatingPlugins) {
                    CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                } else {
                    Icon(Icons.Outlined.KeyboardArrowRight, contentDescription = null)
                }
            },
        )
    }

    SectionLabel("Backup")
    SettingsGroup {
        OutlinedTextField(
            value = settings.backupDir,
            onValueChange = { settings.backupDir = it },
            label = { Text("Backup directory") },
            modifier = Modifier.fillMaxWidth().padding(12.dp),
        )
        Row(Modifier.fillMaxWidth().padding(12.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = {
                scope.launch {
                    onStatus("Creating backup…")
                    val zip = withContext(Dispatchers.IO) {
                        Backup.create(
                            dir = settings.backupDir,
                            extensionsDir = ExtensionHost.ensureExtensionsDir(),
                        )
                    }
                    onStatus("Backup created: ${zip.fileName}")
                }
            }) { Text("Create backup") }
            OutlinedButton(onClick = {
                onStatus("Restore not yet implemented")
            }) { Text("Restore backup") }
        }
        Text(
            "Last backup: never. The backup format stays compatible across versions.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 11.sp,
            modifier = Modifier.padding(start = 14.dp, bottom = 8.dp),
        )
    }

    Spacer(Modifier.height(12.dp))
    SectionLabel("Installed extensions")
    InstalledExtensionsList(extensions = ExtensionHost.loadAll(), installing = null)
}

private fun appVersion(): String = "1.5.4"

// ------------------------------------------------------------------ installed extensions list

@Composable
internal fun InstalledExtensionsList(
    extensions: app.cloudstream.desktop.core.ExtensionLoadResult,
    installing: String?,
) {
    if (extensions.loaded.isEmpty()) {
        Text(
            "No extensions loaded. Install one from file or refresh repositories.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 13.sp,
        )
    } else {
        extensions.loaded.forEach { extension ->
            val manifest = extension.manifest
            SettingsRow(
                title = manifest.name ?: extension.file.fileName.toString(),
                subtitle = "v${manifest.version ?: 0} · loaded",
                icon = Icons.Outlined.Extension,
                trailing = {
                    if (installing == manifest.name) {
                        CircularProgressIndicator(Modifier.height(16.dp).width(16.dp), strokeWidth = 2.dp)
                    }
                },
            )
        }
    }
}

// ------------------------------------------------------------------ accounts

@Composable
fun AccountsSettings(
    settings: Settings,
    onBack: () -> Unit,
    onStatus: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val changes by Accounts.changes.collectAsState()
    var linking by remember { mutableStateOf<String?>(null) }
    var clientIds by remember { mutableStateOf<Map<String, String>>(emptyMap()) }

    SectionHeader("Accounts and Security", onBack)

    // Profile card.
    SettingsGroup {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth().padding(14.dp),
        ) {
            Icon(Icons.Outlined.AccountCircle, contentDescription = null, modifier = Modifier.size(44.dp), tint = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text("Default", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 15.sp)
                Text("Local profile", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            }
            TextButton(onClick = { onStatus("Profile editing not available") }) { Text("Edit") }
        }
    }
    Spacer(Modifier.height(10.dp))

    SwitchRow(
        title = "Sync with linked accounts",
        subtitle = "Push watched episodes and bookmarks to your lists",
        checked = settings.trackSync,
        onCheckedChange = { settings.trackSync = it },
    )

    SectionLabel("Lists")

    TrackingProvider.entries.forEach { provider ->
        val account = remember(changes, provider) { Accounts.get(provider) }
        val busy = linking == provider.id

        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(10.dp))
                .background(MaterialTheme.colorScheme.surface)
                .padding(horizontal = 14.dp, vertical = 12.dp),
        ) {
            Icon(
                Icons.Outlined.AccountCircle,
                contentDescription = null,
                tint = if (account != null) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
            )
            Spacer(Modifier.width(12.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    provider.label,
                    color = MaterialTheme.colorScheme.onSurface,
                    fontWeight = FontWeight.Medium,
                )
                Text(
                    account?.let { "Signed in as ${it.username.ifBlank { "account" }}" } ?: "Not linked",
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    fontSize = 12.sp,
                )
            }
            if (busy) {
                CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
            } else if (account != null) {
                Switch(
                    checked = account.enabled,
                    onCheckedChange = { enabled ->
                        Accounts.setEnabled(provider, enabled)
                        onStatus(if (enabled) "${provider.label} syncing on" else "${provider.label} syncing off")
                    },
                    colors = SwitchDefaults.colors(checkedThumbColor = MaterialTheme.colorScheme.primary),
                )
                Spacer(Modifier.width(6.dp))
                TextButton(
                    onClick = {
                        Accounts.remove(provider)
                        onStatus("Signed out of ${provider.label}")
                    },
                ) { Text("Sign out") }
            }
        }

        if (account == null && provider.usesPassword) {
            var email by remember(provider) { mutableStateOf("") }
            var password by remember(provider) { mutableStateOf("") }
            Spacer(Modifier.height(6.dp))
            OutlinedTextField(
                value = email,
                onValueChange = { email = it },
                label = { Text("${provider.label} email") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(vertical = 4.dp),
            )
            OutlinedTextField(
                value = password,
                onValueChange = { password = it },
                label = { Text("${provider.label} password") },
                singleLine = true,
                visualTransformation = androidx.compose.ui.text.input.PasswordVisualTransformation(),
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(vertical = 4.dp),
            )
            Spacer(Modifier.height(6.dp))
            Text(provider.description, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
            Spacer(Modifier.height(6.dp))
            Button(
                onClick = {
                    if (email.isBlank() || password.isBlank()) {
                        onStatus("Enter your ${provider.label} email and password first")
                        return@Button
                    }
                    scope.launch {
                        linking = provider.id
                        onStatus("Signing in to ${provider.label}…")
                        val result = Accounts.kitsuLogin(email, password)
                        linking = null
                        result.onSuccess {
                            password = ""
                            onStatus("Signed in to ${provider.label} as ${it.username}")
                        }.onFailure {
                            onStatus("${provider.label} sign-in failed: ${it.message}")
                        }
                    }
                },
                enabled = linking == null,
            ) { Text("Sign in") }
        }

        if (account == null && provider.usesPin) {
            var pin by remember(provider) { mutableStateOf<Accounts.PinLogin?>(null) }
            Spacer(Modifier.height(6.dp))
            OutlinedTextField(
                value = clientIds[provider.id].orEmpty(),
                onValueChange = { value -> clientIds = clientIds + (provider.id to value) },
                label = { Text("${provider.label} client ID") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(vertical = 4.dp),
            )
            Spacer(Modifier.height(6.dp))
            Text(provider.description, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = {
                        val id = clientIds[provider.id].orEmpty().trim()
                        if (id.isEmpty()) {
                            onStatus("Enter your ${provider.label} client ID first")
                            return@Button
                        }
                        scope.launch {
                            linking = provider.id
                            val started = Accounts.startPin(id)
                            linking = null
                            started.onSuccess { value ->
                                pin = value
                                runCatching {
                                    Desktop.getDesktop().browse(java.net.URI(value.verificationUrl))
                                }
                                onStatus(
                                    "Enter the PIN ${value.userCode} on ${provider.label}, then press Finish",
                                )
                            }.onFailure {
                                onStatus("${provider.label} sign-in failed: ${it.message}")
                            }
                        }
                    },
                    enabled = linking == null,
                ) { Text("Get PIN") }
                Spacer(Modifier.width(8.dp))
                TextButton(
                    onClick = {
                        runCatching { Desktop.getDesktop().browse(java.net.URI(provider.registerUrl)) }
                        onStatus("Opened ${provider.label} app settings in your browser")
                    },
                ) { Text("Create an app") }
            }
            pin?.let { value ->
                Spacer(Modifier.height(8.dp))
                Text(
                    "PIN ${value.userCode}",
                    color = MaterialTheme.colorScheme.primary,
                    fontWeight = FontWeight.Medium,
                )
                Spacer(Modifier.height(6.dp))
                Button(
                    onClick = {
                        val id = clientIds[provider.id].orEmpty().trim()
                        scope.launch {
                            linking = provider.id
                            onStatus("Waiting for ${provider.label} authorization…")
                            val result = Accounts.completePin(id, value)
                            linking = null
                            result.onSuccess {
                                pin = null
                                onStatus("Signed in to ${provider.label} as ${it.username}")
                            }.onFailure {
                                onStatus("${provider.label} sign-in failed: ${it.message}")
                            }
                        }
                    },
                    enabled = linking == null,
                ) { Text(if (linking == provider.id) "Waiting…" else "Finish sign-in") }
            }
        }

        if (account == null && !provider.usesPassword && !provider.usesPin) {
            Spacer(Modifier.height(6.dp))
            OutlinedTextField(
                value = clientIds[provider.id].orEmpty(),
                onValueChange = { value -> clientIds = clientIds + (provider.id to value) },
                label = { Text("${provider.label} client ID") },
                singleLine = true,
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(vertical = 4.dp),
            )
            Spacer(Modifier.height(6.dp))
            Text(
                provider.description,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                fontSize = 11.sp,
            )
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Button(
                    onClick = {
                        val clientId = clientIds[provider.id].orEmpty().trim()
                        if (clientId.isEmpty()) {
                            onStatus("Enter your ${provider.label} client ID first")
                            return@Button
                        }
                        scope.launch {
                            linking = provider.id
                            onStatus("Waiting for ${provider.label} sign-in…")
                            val result = Accounts.signIn(provider, clientId)
                            linking = null
                            onStatus(
                                result.fold(
                                    onSuccess = { "Signed in to ${provider.label} as ${it.username}" },
                                    onFailure = { "${provider.label} sign-in failed: ${it.message}" },
                                ),
                            )
                        }
                    },
                    enabled = linking == null,
                ) { Text("Sign in") }
                Spacer(Modifier.width(8.dp))
                TextButton(
                    onClick = {
                        runCatching { Desktop.getDesktop().browse(java.net.URI(provider.registerUrl)) }
                        onStatus("Opened ${provider.label} app settings in your browser")
                    },
                ) { Text("Create an app") }
            }
        }
        Spacer(Modifier.height(12.dp))
    }

    SectionLabel("Security")
    var showPinDialog by remember { mutableStateOf(false) }
    var pinDigits by remember { mutableStateOf(listOf("", "", "", "")) }
    SettingsGroup {
        SettingsRow(
            title = "PIN lock",
            subtitle = if (settings.appPin.isBlank()) "No PIN set" else "PIN set",
            trailing = {
                TextButton(onClick = { showPinDialog = true }) {
                    Text(if (settings.appPin.isBlank()) "Set PIN" else "Change PIN")
                }
            },
        )
        GroupDivider()
        Text(
            "Access tokens are kept in accounts.json in your CineVault folder and are sent only " +
                "to the list you signed in to. Signing out deletes the token from this computer.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 12.sp,
            modifier = Modifier.padding(14.dp),
        )
    }
    if (showPinDialog) {
        AlertDialog(
            onDismissRequest = { showPinDialog = false },
            title = { Text(if (settings.appPin.isBlank()) "Set PIN" else "Change PIN") },
            text = {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    pinDigits.forEachIndexed { i, d ->
                        OutlinedTextField(
                            value = d,
                            onValueChange = { v ->
                                if (v.length <= 1) {
                                    val nd = pinDigits.toMutableList()
                                    nd[i] = v
                                    pinDigits = nd
                                }
                            },
                            singleLine = true,
                            modifier = Modifier.width(56.dp),
                        )
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    settings.appPin = pinDigits.joinToString("")
                    showPinDialog = false
                    onStatus("PIN updated")
                }) { Text("Save") }
            },
            dismissButton = {
                if (settings.appPin.isNotBlank()) {
                    TextButton(onClick = { settings.appPin = ""; showPinDialog = false; onStatus("PIN removed") }) { Text("Remove") }
                } else {
                    TextButton(onClick = { showPinDialog = false }) { Text("Cancel") }
                }
            },
        )
    }
}

// ------------------------------------------------------------------ two-pane navigation

@Composable
fun SettingsLeftPane(
    selected: SettingsPage,
    onSelect: (SettingsPage) -> Unit,
    searchQuery: String,
    onSearchChange: (String) -> Unit,
) {
    Column(
        modifier = Modifier
            .width(280.dp)
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.surface)
            .padding(12.dp),
    ) {
        // Profile card.
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(MaterialTheme.colorScheme.surfaceVariant)
                .padding(12.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(RoundedCornerShape(999.dp))
                    .background(MaterialTheme.colorScheme.primary),
                contentAlignment = Alignment.Center,
            ) {
                Text("D", color = Color.White, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.width(10.dp))
            Column {
                Text("Default", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                Text("Local profile", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
            }
        }
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(
            value = searchQuery,
            onValueChange = onSearchChange,
            placeholder = { Text("Search settings", fontSize = 12.sp) },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )
        Spacer(Modifier.height(10.dp))
        val sections = listOf(
            SettingsPage.General, SettingsPage.Player, SettingsPage.Providers, SettingsPage.Ui,
            SettingsPage.Layout, SettingsPage.UpdatesBackup, SettingsPage.Extensions, SettingsPage.Accounts,
        ).filter { it.label.contains(searchQuery, ignoreCase = true) || it.summary.contains(searchQuery, ignoreCase = true) }
        sections.forEach { page ->
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(999.dp))
                    .background(if (selected == page) MaterialTheme.colorScheme.primary.copy(alpha = 0.16f) else Color.Transparent)
                    .clickable { onSelect(page) }
                    .padding(horizontal = 10.dp, vertical = 8.dp),
            ) {
                Icon(page.icon, contentDescription = null, tint = if (selected == page) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(page.label, color = if (selected == page) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onBackground, fontSize = 13.sp, fontWeight = if (selected == page) FontWeight.SemiBold else FontWeight.Normal)
                    Text(page.summary, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
}
