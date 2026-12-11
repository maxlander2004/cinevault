package app.cloudstream.desktop.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Extension
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.cloudstream.desktop.core.ExtensionHost
import app.cloudstream.desktop.core.ExtensionLoadResult
import app.cloudstream.desktop.core.InstalledArchive
import app.cloudstream.desktop.core.RepositoryPlugin
import app.cloudstream.desktop.core.RepositorySet
import app.cloudstream.desktop.core.Settings
import java.awt.Desktop
import java.nio.file.Path

private enum class Pane { Repositories, Installed }

@Composable
fun ExtensionsScreen(
    settings: Settings,
    extensions: ExtensionLoadResult,
    installed: List<InstalledArchive>,
    repos: RepositorySet?,
    repoLoading: Boolean,
    repoError: String?,
    repoQuery: String,
    onQueryChange: (String) -> Unit,
    installing: String?,
    onReload: () -> Unit,
    onInstallFile: () -> Unit,
    onInstallUrl: (String) -> Unit,
    onRefreshRepository: () -> Unit,
    onUpdateAll: () -> Unit,
    onInstallRepository: (RepositoryPlugin) -> Unit,
    onUninstall: (Path) -> Unit,
    onToggleEnabled: (Path, Boolean) -> Unit,
    onStatus: (String) -> Unit,
    onBack: () -> Unit,
) {
    var pane by remember { mutableStateOf(Pane.Repositories) }
    var openRepository by remember { mutableStateOf<String?>(null) }
    var menu by remember { mutableStateOf(false) }
    var showAddRepository by remember { mutableStateOf(false) }
    var showInstallUrl by remember { mutableStateOf(false) }
    var pluginTab by remember { mutableStateOf(0) }

    val repository = openRepository?.let { url -> repos?.repositories?.firstOrNull { it.url == url } }
    val title = when {
        openRepository != null -> repository?.name ?: "Extensions"
        pane == Pane.Installed -> "Installed extensions"
        else -> "Extensions"
    }

    Box(Modifier.fillMaxSize()) {
        Column(Modifier.fillMaxSize()) {
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                IconButton(onClick = {
                    if (openRepository != null || pane == Pane.Installed) {
                        openRepository = null
                        pane = Pane.Repositories
                        onQueryChange("")
                    } else {
                        onBack()
                    }
                }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back") }
                Text(title, style = MaterialTheme.typography.headlineMedium, color = MaterialTheme.colorScheme.onBackground)
                Spacer(Modifier.weight(1f))
                if (repoLoading) {
                    CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                    Spacer(Modifier.width(10.dp))
                }
                Box {
                    IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, contentDescription = "More options") }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("Add repository") }, onClick = { menu = false; showAddRepository = true })
                        DropdownMenuItem(text = { Text("Installed extensions") }, onClick = { menu = false; openRepository = null; pane = Pane.Installed })
                        DropdownMenuItem(text = { Text("Update plugins manually") }, onClick = { menu = false; onUpdateAll() })
                        HorizontalDivider()
                        DropdownMenuItem(text = { Text("Install from file…") }, onClick = { menu = false; onInstallFile() })
                        DropdownMenuItem(text = { Text("Install from URL…") }, onClick = { menu = false; showInstallUrl = true })
                        DropdownMenuItem(text = { Text("Reload extensions") }, onClick = { menu = false; onReload() })
                        DropdownMenuItem(text = { Text("Open extensions folder") }, onClick = {
                            menu = false
                            runCatching { Desktop.getDesktop().open(ExtensionHost.ensureExtensionsDir().toFile()) }
                            onStatus("Opened ${ExtensionHost.ensureExtensionsDir()}")
                        })
                        DropdownMenuItem(text = { Text("Refresh repositories") }, onClick = { menu = false; onRefreshRepository() })
                    }
                }
            }

            Spacer(Modifier.height(12.dp))
            OutlinedTextField(
                value = repoQuery,
                onValueChange = onQueryChange,
                placeholder = { Text(if (openRepository != null) "Search extensions" else "Search repositories") },
                leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
                singleLine = true,
                shape = RoundedCornerShape(24.dp),
                modifier = Modifier.fillMaxWidth(),
            )
            Spacer(Modifier.height(12.dp))

            when {
                pane == Pane.Installed -> InstalledList(installed = installed, extensions = extensions, onUninstall = onUninstall, onToggleEnabled = onToggleEnabled)
                openRepository != null || repository != null -> RepositoryPlugins(
                    repository = repository,
                    repositoryUrl = openRepository,
                    query = repoQuery,
                    installed = installed,
                    installing = installing,
                    repoLoading = repoLoading,
                    repoError = repoError,
                    pluginTab = pluginTab,
                    onTabChange = { pluginTab = it },
                    onInstall = onInstallRepository,
                    onUninstall = onUninstall,
                )
                else -> RepositoryList(
                    settings = settings,
                    repos = repos,
                    repoLoading = repoLoading,
                    repoError = repoError,
                    query = repoQuery,
                    onAddRepository = { showAddRepository = true },
                    onOpen = { url -> openRepository = url },
                    onRemove = { url ->
                        settings.repositoryUrls = settings.repositoryUrls - url
                        onStatus("Repository removed")
                        onRefreshRepository()
                    },
                    onRefreshRepository = onRefreshRepository,
                )
            }
        }

        if (pane == Pane.Repositories && openRepository == null) {
            ExtendedFloatingActionButton(
                onClick = { showAddRepository = true },
                icon = { Icon(Icons.Filled.Add, contentDescription = null) },
                text = { Text("Add repository") },
                containerColor = MaterialTheme.colorScheme.primary,
                contentColor = MaterialTheme.colorScheme.onPrimary,
                modifier = Modifier.align(Alignment.BottomEnd).padding(18.dp),
            )
        }
    }

    if (showAddRepository) {
        var url by remember { mutableStateOf("") }
        val valid = url.trim().isNotEmpty()
        AlertDialog(
            onDismissRequest = { showAddRepository = false },
            title = { Text("Add repository") },
            text = {
                Column {
                    Text("Paste a repository url (repo.json) — shortcodes like megarepo work too.", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(10.dp))
                    OutlinedTextField(value = url, onValueChange = { url = it }, singleLine = true, placeholder = { Text("https://…/repo.json or megarepo") }, modifier = Modifier.fillMaxWidth())
                    if (!valid && url.isNotBlank()) {
                        Text("Enter a valid URL or shortcode.", color = MaterialTheme.colorScheme.error, fontSize = 11.sp)
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    val entry = url.trim()
                    if (entry.isNotEmpty()) {
                        settings.repositoryUrls = settings.repositoryUrls + entry
                        onStatus("Repository added")
                        onRefreshRepository()
                    }
                    showAddRepository = false
                }, enabled = valid) { Text("Add") }
            },
            dismissButton = { TextButton(onClick = { showAddRepository = false }) { Text("Cancel") } },
        )
    }

    if (showInstallUrl) {
        var url by remember { mutableStateOf("") }
        val valid = url.trim().isNotEmpty()
        AlertDialog(
            onDismissRequest = { showInstallUrl = false },
            title = { Text("Install from URL") },
            text = {
                Column {
                    Text("Paste a link to a .cs3 archive (or a desktop .jar).", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    Spacer(Modifier.height(10.dp))
                    OutlinedTextField(value = url, onValueChange = { url = it }, singleLine = true, placeholder = { Text("https://…/provider.cs3") }, modifier = Modifier.fillMaxWidth())
                }
            },
            confirmButton = {
                TextButton(onClick = {
                    val entry = url.trim()
                    if (entry.isNotEmpty()) onInstallUrl(entry)
                    showInstallUrl = false
                }, enabled = valid) { Text("Install") }
            },
            dismissButton = { TextButton(onClick = { showInstallUrl = false }) { Text("Cancel") } },
        )
    }
}

@Composable
private fun RepositoryList(
    settings: Settings,
    repos: RepositorySet?,
    repoLoading: Boolean,
    repoError: String?,
    query: String,
    onAddRepository: () -> Unit,
    onOpen: (String) -> Unit,
    onRemove: (String) -> Unit,
    onRefreshRepository: () -> Unit,
) {
    val urls = settings.repositoryUrls
    val expanded = repos?.repositories.orEmpty()
    val expandedUrls = expanded.map { it.url }.toSet()
    val shortcodes = urls.filter { entry -> !entry.startsWith("http") && entry !in expandedUrls }
    val failures = repos?.failures.orEmpty().filter { it.first !in expandedUrls }
    fun matchesQuery(text: String) = query.isBlank() || text.contains(query, ignoreCase = true)

    when {
        repoError != null -> Column {
            Text(repoError, color = MaterialTheme.colorScheme.error, fontSize = 13.sp)
            Spacer(Modifier.height(10.dp))
            TextButton(onClick = onRefreshRepository) { Text("Retry") }
        }
        repos == null && repoLoading -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            repeat(4) {
                Box(Modifier.fillMaxWidth().height(72.dp).clip(RoundedCornerShape(12.dp)).background(MaterialTheme.colorScheme.surface))
            }
        }
        urls.isEmpty() -> Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
            Text("No repositories yet", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 16.sp)
            Spacer(Modifier.height(6.dp))
            Text("Add one to browse extensions. Megarepo shortcodes work too.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
            Spacer(Modifier.height(10.dp))
            TextButton(onClick = onAddRepository) { Text("Add repository") }
        }
        else -> {
            val visibleShortcodes = shortcodes.filter(::matchesQuery)
            val visibleRepos = expanded.filter { matchesQuery(it.name) || matchesQuery(it.url.orEmpty()) }
            val visibleFailures = failures.filter { matchesQuery(it.first) }
            if (visibleShortcodes.isEmpty() && visibleRepos.isEmpty() && visibleFailures.isEmpty()) {
                Text("No repository matches \"$query\".", color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(visibleShortcodes, key = { "shortcode:$it" }) { entry ->
                        RepositoryCard(name = entry, shortcode = true, pluginCount = null, unreachable = false, onClick = null, onRemove = { onRemove(entry) }, onRetry = null)
                    }
                    items(visibleRepos, key = { it.url.orEmpty() }) { state ->
                        RepositoryCard(name = state.name, shortcode = false, pluginCount = state.plugins.size, unreachable = false, onClick = { onOpen(state.url.orEmpty()) }, onRemove = state.url?.takeIf { it in urls }?.let { url -> { onRemove(url) } }, onRetry = null)
                    }
                    items(visibleFailures, key = { "failed:${it.first}" }) { (url, reason) ->
                        RepositoryCard(name = url, shortcode = false, pluginCount = null, unreachable = true, onClick = null, onRemove = url.takeIf { it in urls }?.let { entry -> { onRemove(entry) } }, onRetry = onRefreshRepository, reason = reason)
                    }
                }
            }
        }
    }
}

@Composable
private fun RepositoryCard(
    name: String,
    shortcode: Boolean,
    pluginCount: Int?,
    unreachable: Boolean,
    onClick: (() -> Unit)?,
    onRemove: (() -> Unit)?,
    onRetry: (() -> Unit)?,
    reason: String? = null,
) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(MaterialTheme.colorScheme.surface)
            .then(if (onClick != null) Modifier.clickable { onClick() } else Modifier)
            .padding(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(name, color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 15.sp, modifier = Modifier.weight(1f))
            if (shortcode) {
                Box(Modifier.clip(RoundedCornerShape(999.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 8.dp, vertical = 2.dp)) {
                    Text("shortcode", fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (unreachable) {
                Box(Modifier.clip(RoundedCornerShape(999.dp)).background(MaterialTheme.colorScheme.error.copy(alpha = 0.16f)).padding(horizontal = 8.dp, vertical = 2.dp)) {
                    Text("Unreachable", fontSize = 10.sp, color = MaterialTheme.colorScheme.error)
                }
            }
            if (onRemove != null) {
                IconButton(onClick = onRemove) { Icon(Icons.Outlined.Delete, contentDescription = "Remove", tint = MaterialTheme.colorScheme.onSurfaceVariant) }
            }
        }
        if (pluginCount != null) {
            Text("$pluginCount extensions", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
        }
        if (unreachable && reason != null) {
            Text(reason, color = MaterialTheme.colorScheme.error, fontSize = 11.sp)
            Spacer(Modifier.height(6.dp))
            TextButton(onClick = { onRetry?.invoke() }) { Text("Retry") }
        }
    }
}

@Composable
private fun RepositoryPlugins(
    repository: app.cloudstream.desktop.core.RepositoryState?,
    repositoryUrl: String?,
    query: String,
    installed: List<InstalledArchive>,
    installing: String?,
    repoLoading: Boolean,
    repoError: String?,
    pluginTab: Int,
    onTabChange: (Int) -> Unit,
    onInstall: (RepositoryPlugin) -> Unit,
    onUninstall: (Path) -> Unit,
) {
    if (repository == null) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (repoLoading) {
                CircularProgressIndicator(Modifier.size(16.dp), strokeWidth = 2.dp)
                Spacer(Modifier.width(12.dp))
                Text("Loading…", color = MaterialTheme.colorScheme.onSurfaceVariant)
            } else {
                Text(repoError ?: "This repository could not be loaded.", color = if (repoError != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
        return
    }

    var type by remember(repository.name) { mutableStateOf<String?>(null) }
    val types = repository.plugins.flatMap { it.tvTypes.orEmpty().map(::typeLabel) }.distinct().sorted()
    val filtered = repository.plugins.filter { plugin ->
        val matchesQuery = query.isBlank() || plugin.name.contains(query, ignoreCase = true) || plugin.internalName.contains(query, ignoreCase = true) || plugin.description?.contains(query, ignoreCase = true) == true
        val matchesType = type == null || plugin.tvTypes.orEmpty().any { typeLabel(it) == type }
        matchesQuery && matchesType
    }

    // Tabs: All | Installed | Updates
    val tabFiltered = when (pluginTab) {
        1 -> filtered.filter { installed.installedFile(it) != null }
        2 -> filtered.filter { val iv = installed.installedVersion(it); iv != null && iv < it.version }
        else -> filtered
    }

    Column(Modifier.fillMaxSize()) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            listOf("All", "Installed", "Updates").forEachIndexed { i, label ->
                FilterChip(selected = pluginTab == i, onClick = { onTabChange(i) }, label = { Text(label) })
            }
        }
        Spacer(Modifier.height(8.dp))
        if (types.isNotEmpty()) {
            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(types) { entry ->
                    FilterChip(selected = entry == type, onClick = { type = if (type == entry) null else entry }, label = { Text(entry, fontSize = 11.sp) })
                }
            }
            Spacer(Modifier.height(10.dp))
        }
        if (tabFiltered.isEmpty()) {
            Text("No extensions match this filter.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            return@Column
        }
        LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxSize()) {
            items(tabFiltered, key = { it.internalName }) { plugin ->
                PluginCard(
                    plugin = plugin,
                    installedVersion = installed.installedVersion(plugin),
                    installedFile = installed.installedFile(plugin),
                    installing = installing == plugin.internalName,
                    onInstall = { onInstall(plugin) },
                    onUninstall = { path -> onUninstall(path) },
                )
            }
        }
    }
}

@Composable
private fun PluginCard(
    plugin: RepositoryPlugin,
    installedVersion: Int?,
    installedFile: Path?,
    installing: Boolean,
    onInstall: () -> Unit,
    onUninstall: (Path) -> Unit,
) {
    val downByAuthor = plugin.status == 0
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(MaterialTheme.colorScheme.surface)
            .padding(14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(Icons.Outlined.Extension, contentDescription = null, tint = if (downByAuthor) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.primary, modifier = Modifier.size(26.dp))
            Spacer(Modifier.width(10.dp))
            Text(if (downByAuthor) "${plugin.name} (disabled by author)" else plugin.name, color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 15.sp, modifier = Modifier.weight(1f))
            if (plugin.language?.isNotBlank() == true) {
                Box(Modifier.clip(RoundedCornerShape(999.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 6.dp, vertical = 2.dp)) {
                    Text(plugin.language.uppercase(), fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        Text("v${plugin.version}", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
        plugin.description?.takeIf { it.isNotBlank() }?.let { description ->
            Text(description, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, maxLines = 3)
        }
        Spacer(Modifier.height(6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            plugin.tvTypes.orEmpty().map(::typeLabel).distinct().forEach { t ->
                Box(Modifier.clip(RoundedCornerShape(999.dp)).background(MaterialTheme.colorScheme.surfaceVariant).padding(horizontal = 6.dp, vertical = 2.dp)) {
                    Text(t, fontSize = 10.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (plugin.tvTypes.orEmpty().contains("NSFW")) {
                Box(Modifier.clip(RoundedCornerShape(999.dp)).background(MaterialTheme.colorScheme.error.copy(alpha = 0.16f)).padding(horizontal = 6.dp, vertical = 2.dp)) {
                    Text("NSFW", fontSize = 10.sp, color = MaterialTheme.colorScheme.error)
                }
            }
        }
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
            when {
                installing -> CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
                installedFile != null && installedVersion != null && installedVersion >= plugin.version -> TextButton(onClick = { onUninstall(installedFile) }) { Text("Installed ✓", color = MaterialTheme.colorScheme.onSurfaceVariant) }
                installedFile != null -> TextButton(onClick = onInstall) { Text("Update to v${plugin.version}") }
                downByAuthor -> Text("Down", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp, modifier = Modifier.padding(horizontal = 12.dp))
                else -> androidx.compose.material3.Button(onClick = onInstall) { Text("Install") }
            }
        }
    }
}

@Composable
private fun InstalledList(
    installed: List<InstalledArchive>,
    extensions: ExtensionLoadResult,
    onUninstall: (Path) -> Unit,
    onToggleEnabled: (Path, Boolean) -> Unit,
) {
    if (installed.isEmpty()) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.fillMaxWidth()) {
            Text("No extensions installed", color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium)
            Text("Open a repository and press Install.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
        }
        return
    }
    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(installed, key = { it.file.toString() }) { archive ->
            var confirm by remember(archive.file) { mutableStateOf(false) }
            val providers = extensions.loaded.count { it.file == archive.file }
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(14.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Outlined.Extension, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(26.dp))
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(archive.name, color = MaterialTheme.colorScheme.onSurface, fontWeight = FontWeight.Medium, fontSize = 15.sp)
                        Text("v${archive.version} · ${archive.file.fileName}", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                        Text(
                            when {
                                providers == 1 -> "1 provider · loaded"
                                providers > 1 -> "$providers providers · loaded"
                                !archive.enabled -> "disabled"
                                else -> "not loaded"
                            },
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontSize = 11.sp,
                        )
                    }
                    Switch(checked = archive.enabled, onCheckedChange = { onToggleEnabled(archive.file, it) })
                    IconButton(onClick = { confirm = true }) { Icon(Icons.Outlined.Delete, contentDescription = "Uninstall", tint = MaterialTheme.colorScheme.error) }
                }
            }
            if (confirm) {
                AlertDialog(
                    onDismissRequest = { confirm = false },
                    title = { Text("Uninstall ${archive.name}?") },
                    text = { Text("${archive.file.fileName} is deleted from the extensions folder.", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) },
                    confirmButton = { TextButton(onClick = { confirm = false; onUninstall(archive.file) }) { Text("Uninstall", color = MaterialTheme.colorScheme.error) } },
                    dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancel") } },
                )
            }
        }
    }
}

private fun typeLabel(raw: String): String = when (raw.lowercase()) {
    "movie" -> "Movies"
    "tvseries", "tvshow" -> "TV Series"
    "anime", "animemovie", "ova", "animeothers" -> "Anime"
    "cartoon" -> "Cartoons"
    "asiandrama" -> "Asian Drama"
    "live", "livestream" -> "Livestreams"
    "documentary" -> "Documentaries"
    "torrent" -> "Torrent"
    "nsfw" -> "NSFW"
    "audio", "audiobook", "podcast", "music" -> "Audio"
    else -> "Other"
}

internal fun List<InstalledArchive>.installedVersion(plugin: RepositoryPlugin): Int? =
    installedFile(plugin)?.let { file -> firstOrNull { it.file == file }?.version }

internal fun List<InstalledArchive>.installedFile(plugin: RepositoryPlugin): Path? =
    firstOrNull { archive ->
        archive.file.fileName.toString().substringBeforeLast('.') == plugin.internalName ||
            archive.name == plugin.internalName ||
            archive.name == plugin.name
    }?.file