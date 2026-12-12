package app.cloudstream.desktop.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.outlined.FilterList
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.outlined.Home
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.VideoLibrary
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRailItemDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.cloudstream.desktop.api.Catalog
import app.cloudstream.desktop.api.CatalogItem
import app.cloudstream.desktop.api.ItemType
import app.cloudstream.desktop.api.StreamLink
import app.cloudstream.desktop.core.AppUpdates
import app.cloudstream.desktop.core.AppVersion
import app.cloudstream.desktop.core.DownloadManager
import app.cloudstream.desktop.core.ExtensionHost
import app.cloudstream.desktop.core.ExtensionLoadResult
import app.cloudstream.desktop.core.ExtensionRepository
import app.cloudstream.desktop.core.InstalledArchive
import app.cloudstream.desktop.core.Library
import app.cloudstream.desktop.core.PlaybackSession
import app.cloudstream.desktop.core.Player
import app.cloudstream.desktop.core.SessionEpisode
import app.cloudstream.desktop.core.RepositoryPlugin
import app.cloudstream.desktop.core.RepositorySet
import app.cloudstream.desktop.core.Settings
import app.cloudstream.desktop.core.UpdateCheck
import app.cloudstream.desktop.core.WatchRecord
import app.cloudstream.desktop.core.watchLabel
import app.cloudstream.desktop.core.legacy.CatalogSection
import app.cloudstream.desktop.core.legacy.LegacyCatalog
import app.cloudstream.desktop.core.legacy.ResultItem
import coil3.compose.AsyncImage
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.awt.Desktop
import java.awt.FileDialog
import java.awt.Frame
import java.net.URI
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.Paths

import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.isCtrlPressed
import androidx.compose.ui.input.key.isAltPressed
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.focus.focusRequester
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.filled.ArrowDropDown
import androidx.compose.foundation.layout.heightIn
private enum class Screen(val label: String, val icon: ImageVector) {
    Home("Home", Icons.Outlined.Home),
    Search("Search", Icons.Outlined.Search),
    Library("Library", Icons.Outlined.VideoLibrary),
    Downloads("Downloads", Icons.Outlined.Download),
    Settings("Settings", Icons.Outlined.Settings),
}

internal data class SourceEntry(
    val name: String,
    val description: String,
    val origin: String,
    val catalog: Catalog,
)

@Composable
fun App() {
    val scope = rememberCoroutineScope()
    val settings = remember { Settings() }

    var extensions by remember { mutableStateOf(ExtensionLoadResult()) }
    /** Every archive on disk, including disabled ones; drives the Extensions screen list. */
    var installedExtensions by remember { mutableStateOf<List<InstalledArchive>>(emptyList()) }
    var screen by remember { mutableStateOf(Screen.Home) }
    var settingsPage by remember { mutableStateOf(SettingsPage.Root) }
    var settingsSearch by remember { mutableStateOf("") }
    var darkTheme by remember { mutableStateOf(settings.appTheme != "light") }
    // Upstream opens on the provider that was set as the homepage.
    var sourceIndex by remember { mutableStateOf(settings.homepageProviderIndex.coerceAtLeast(0)) }
    var showSources by remember { mutableStateOf(false) }
    var items by remember { mutableStateOf<List<CatalogItem>>(emptyList()) }
    // A provider's named home rows, when it has them — drawn as the original's poster rails.
    var sections by remember { mutableStateOf<List<CatalogSection>>(emptyList()) }
    var loading by remember { mutableStateOf(false) }
    var accent by remember { mutableStateOf(accentColor(settings.accentColor)) }
    var failure by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf("Loading…") }
    // Upstream surfaces these messages as toasts; a snackbar keeps the window free of a
    // permanent status line.
    val snackbar = remember { SnackbarHostState() }

    var query by remember { mutableStateOf("") }
    var searching by remember { mutableStateOf(false) }
    var searchGroups by remember { mutableStateOf<List<Pair<String, List<CatalogItem>>>>(emptyList()) }

    var repos by remember { mutableStateOf<RepositorySet?>(null) }
    var repoLoading by remember { mutableStateOf(false) }
    var repoError by remember { mutableStateOf<String?>(null) }
    var repoQuery by remember { mutableStateOf("") }
    var installing by remember { mutableStateOf<String?>(null) }
    var fetchedFrom by remember { mutableStateOf<List<String>?>(null) }

    var activeItem by remember { mutableStateOf<CatalogItem?>(null) }
    var resultItem by remember { mutableStateOf<ResultItem?>(null) }
    var loadingResult by remember { mutableStateOf(false) }
    var resultError by remember { mutableStateOf<String?>(null) }
    var streams by remember { mutableStateOf<List<StreamLink>>(emptyList()) }
    var resolving by remember { mutableStateOf(false) }
    var showResultScreen by remember { mutableStateOf(false) }
    /** Episode `data` to preselect when the detail screen opens (Continue watching). */
    var resumeEpisode by remember { mutableStateOf<String?>(null) }
    /** Non-null while the in-app player is open. */
    var playerSession by remember { mutableStateOf<PlaybackSession?>(null) }

    var updateBanner by remember { mutableStateOf<UpdateCheck?>(null) }

    // One source per provider an installed extension registered, exactly like the original's
    // provider list; the app ships no sources of its own.
    val allSources = remember(extensions) {
        extensions.loaded.map {
            SourceEntry(
                name = it.manifest.name ?: it.catalog.name,
                description = it.catalog.description,
                origin = it.file.fileName.toString(),
                catalog = it.catalog,
            )
        }
    }
    val sources = remember(allSources, settings.providerLanguages) {
        if (settings.providerLanguages.isEmpty()) allSources
        else allSources.filter { source ->
            source.catalog.language?.lowercase() in settings.providerLanguages
        }
    }
    val current = sources.getOrNull(sourceIndex.coerceIn(0, sources.lastIndex.coerceAtLeast(0)))

    // Bookmarks and watch history; every Library change bumps the version and re-reads them.
    val libraryVersion by Library.changes.collectAsState()
    val continueWatching = remember(libraryVersion) { Library.history() }

    fun visibleItems(list: List<CatalogItem>): List<CatalogItem> {
        val media = settings.preferredMedia.toSet()
        return list.filter { item ->
            (media.isEmpty() || item.type.name in media || item.type == ItemType.OTHER) &&
                (settings.nsfwEnabled || item.type != ItemType.NSFW)
        }
    }

    /** Reloads providers and the on-disk list together; every install path ends here. */
    suspend fun reloadExtensionsFromDisk(): ExtensionLoadResult {
        val loaded = withContext(Dispatchers.IO) { ExtensionHost.loadAll() }
        extensions = loaded
        installedExtensions = withContext(Dispatchers.IO) { ExtensionHost.installed() }
        return loaded
    }

    fun installExtension() {
        val dialog = FileDialog(
            null as Frame?,
            "Select an extension (.cs3, .cs, .apk or .jar)",
            FileDialog.LOAD,
        )
        dialog.isVisible = true
        val file = dialog.file
        val directory = dialog.directory
        dialog.dispose()
        if (file == null || directory == null) return

        val source = Paths.get(directory, file)
        scope.launch {
            status = "Installing ${source.fileName}…"
            val result = withContext(Dispatchers.IO) { ExtensionHost.install(source) }
            reloadExtensionsFromDisk()
            sourceIndex = 0
            status = result.fold(
                onSuccess = { "Installed ${it.manifest.name ?: it.catalog.name}" },
                onFailure = { "Install failed: ${it.message}" },
            )
        }
    }

    fun reloadExtensions() {
        scope.launch {
            status = "Loading extensions…"
            reloadExtensionsFromDisk()
            sourceIndex = 0
            status = "${extensions.loaded.size} extension(s) loaded"
        }
    }

    /** Removes an extension and its providers, the original's delete action. */
    fun uninstallExtension(file: Path) {
        scope.launch {
            status = "Removing ${file.fileName}…"
            val result = withContext(Dispatchers.IO) { ExtensionHost.uninstall(file) }
            reloadExtensionsFromDisk()
            sourceIndex = 0
            status = result.fold(
                onSuccess = { "Removed ${file.fileName}" },
                onFailure = { "Could not remove ${file.fileName}: ${it.message}" },
            )
        }
    }

    /** Enable/disable without deleting, like the original's per-extension switch. */
    fun setExtensionEnabled(file: Path, enabled: Boolean) {
        scope.launch {
            withContext(Dispatchers.IO) { ExtensionHost.setEnabled(file, enabled) }
            reloadExtensionsFromDisk()
            sourceIndex = 0
            status = if (enabled) "Enabled ${file.fileName}" else "Disabled ${file.fileName}"
        }
    }

    /** Installs an extension from a .cs3/.jar url, the way the app handles a plugin link. */
    fun installExtensionFromUrl(url: String) {
        scope.launch {
            installing = url
            status = "Downloading ${url.substringAfterLast('/')}…"
            val result = withContext(Dispatchers.IO) { ExtensionHost.installFromUrl(url) }
            reloadExtensionsFromDisk()
            sourceIndex = 0
            installing = null
            status = result.fold(
                onSuccess = { "Installed ${it.manifest.name ?: it.file.fileName}" },
                onFailure = { "Install failed: ${it.message}" },
            )
        }
    }

    fun refreshRepository() {
        scope.launch {
            repoLoading = true
            repoError = null
            status = "Loading repositories…"
            runCatching {
                withContext(Dispatchers.IO) { ExtensionRepository.fetchAll(settings.repositoryUrls) }
            }.onSuccess {
                repos = it
                fetchedFrom = settings.repositoryUrls
                status = "${it.pluginCount} extension(s) from ${it.repositories.size} repositories" +
                    if (it.failures.isEmpty()) "" else " (${it.failures.size} unreachable)"
            }.onFailure {
                repoError = it.message ?: "Could not reach the repositories"
                status = "Repository load failed"
            }
            repoLoading = false
        }
    }

    /** Shared install path for manual installs, updates and the auto-update options. */
    suspend fun installPlugin(plugin: RepositoryPlugin): Result<String> = runCatching {
        withContext(Dispatchers.IO) {
            val file = ExtensionRepository.install(plugin, ExtensionHost.ensureExtensionsDir())
            // Remember where it came from: plugins look themselves up in the installed-plugin
            // registry by their install url, and treat a missing entry as "not installed".
            ExtensionHost.recordSource(file.fileName.toString(), plugin.url)
            // Same rule as a manual install: a copy is only kept if it actually loads.
            ExtensionHost.setEnabled(file, true)
            val load = ExtensionHost.loadAll()
            load.loaded.firstOrNull { it.file == file }
                ?: run {
                    runCatching { Files.deleteIfExists(file) }
                    val reason = load.errors
                        .firstOrNull { it.startsWith(file.fileName.toString()) }
                        ?.substringAfter(": ")
                        ?: "does not contain a loadable extension"
                    error(reason)
                }
            // A repository can mark a provider Down; upstream installs it disabled until it
            // comes back, so it stays on disk without joining the provider list.
            if (plugin.status == 0) {
                ExtensionHost.setEnabled(file, false)
                ExtensionHost.loadAll()
            }
        }
        "${plugin.name} v${plugin.version}"
    }

    fun installFromRepository(plugin: RepositoryPlugin) {
        scope.launch {
            installing = plugin.internalName
            status = "Downloading ${plugin.name} v${plugin.version}…"
            val result = installPlugin(plugin)
            reloadExtensionsFromDisk()
            sourceIndex = 0
            installing = null
            status = result.fold(
                onSuccess = { "Installed $it" },
                onFailure = { "Install failed: ${it.message}" },
            )
        }
    }

    /**
     * Updates and Backup → Update Plugins: update everything the repositories offer newer
     * versions of, and when *Automatically download plugins* is on, install what is missing.
     */
    fun updateInstalledPlugins() {
        scope.launch {
            status = "Checking extension updates…"
            val set = runCatching {
                withContext(Dispatchers.IO) { ExtensionRepository.fetchAll(settings.repositoryUrls) }
            }.getOrElse {
                status = "Update check failed: ${it.message}"
                return@launch
            }
            repos = set
            fetchedFrom = settings.repositoryUrls

            var changed = 0
            val plugins = set.repositories.flatMap { it.plugins }
            for (plugin in plugins) {
                val installed = extensions.installedVersion(plugin)
                if (installed != null && plugin.version > installed && installing == null) {
                    installing = plugin.internalName
                    if (installPlugin(plugin).isSuccess) changed++
                    installing = null
                    reloadExtensionsFromDisk()
                }
            }
            if (settings.autoDownloadPlugins) {
                for (plugin in plugins) {
                    if (extensions.installedVersion(plugin) == null) {
                        installing = plugin.internalName
                        if (installPlugin(plugin).isSuccess) changed++
                        installing = null
                        reloadExtensionsFromDisk()
                    }
                }
            }
            sourceIndex = 0
            status = if (changed > 0) {
                "$changed extension(s) updated or installed"
            } else {
                "All extensions are up to date"
            }
        }
    }

    fun loadBrowse() {
        val target = current ?: return
        scope.launch {
            loading = true
            failure = null
            items = emptyList()
            sections = emptyList()

            // Providers expose named home rows; upstream draws each one as a horizontal rail.
            val loaded = runCatching {
                withContext(Dispatchers.IO) {
                    (target.catalog as? LegacyCatalog)?.browseSections()
                }
            }.getOrElse {
                failure = it.message ?: "Could not load ${target.name}"
                status = "Failed to load ${target.name}"
                loading = false
                return@launch
            }

            if (loaded != null) {
                val rows = loaded
                    .map { row -> CatalogSection(row.name, visibleItems(row.items)) }
                    .filter { it.items.isNotEmpty() }
                items = rows.flatMap { it.items }
                // Named rows become rails; a provider with one unnamed row keeps the poster grid.
                sections = rows.takeIf { rows.isNotEmpty() && rows.all { it.name.isNotBlank() } }.orEmpty()
                status = "${items.size} items from ${target.name}"
            } else {
                runCatching { withContext(Dispatchers.IO) { target.catalog.browse() } }
                    .onSuccess {
                        items = visibleItems(it)
                        status = "${items.size} items from ${target.name}"
                    }
                    .onFailure {
                        failure = it.message ?: "Could not load ${target.name}"
                        status = "Failed to load ${target.name}"
                    }
            }
            loading = false
        }
    }

    fun runSearch() {
        if (query.isBlank()) return
        Library.addSearch(query)
        val targets = if (settings.advancedSearch) sources else listOfNotNull(current)
        scope.launch {
            searching = true
            failure = null
            items = emptyList()
            sections = emptyList()
            searchGroups = emptyList()

            if (settings.advancedSearch && targets.size > 1) {
                // Advanced Search: results separated by provider, like the original.
                val results = targets.map { target ->
                    async {
                        target.name to runCatching {
                            withContext(Dispatchers.IO) { target.catalog.search(query) }
                        }.getOrElse { emptyList() }
                    }
                }.awaitAll()
                searchGroups = results.map { (name, list) -> name to visibleItems(list) }
                status = "${searchGroups.sumOf { it.second.size }} result(s) for \"$query\""
            } else {
                val target = targets.firstOrNull()
                if (target == null) {
                    searching = false
                    return@launch
                }
                runCatching { withContext(Dispatchers.IO) { target.catalog.search(query) } }
                    .onSuccess {
                        items = visibleItems(it)
                        status = "${items.size} result(s) for \"$query\""
                    }
                    .onFailure {
                        failure = it.message ?: "Search failed"
                        status = "Search failed"
                    }
            }
            searching = false
        }
    }

    fun openStreams(item: CatalogItem) {
        val target = current ?: return
        scope.launch {
            resolving = true
            activeItem = item
            streams = emptyList()
            runCatching { withContext(Dispatchers.IO) { target.catalog.streams(item) } }
                .onSuccess {
                    streams = it
                    if (it.isEmpty()) status = "No streams returned for ${item.title}"
                }
                .onFailure {
                    failure = it.message ?: "Could not resolve streams"
                    activeItem = null
                }
            resolving = false
        }
    }

    /**
     * Opens the result/detail screen for an item when the current source is an upstream
     * extension (LegacyCatalog). Falls back to the simple stream dialog for plain catalogs.
     */
    fun openItem(item: CatalogItem, resumeEpisodeData: String? = null) {
        resumeEpisode = resumeEpisodeData
        val target = current ?: return
        val legacy = target.catalog as? LegacyCatalog
        if (legacy != null) {
            showResultScreen = true
            resultItem = null
            loadingResult = true
            resultError = null
            scope.launch {
                val loaded = withContext(Dispatchers.IO) {
                    runCatching { legacy.loadResult(item.url) }.getOrNull()
                }
                loadingResult = false
                if (loaded != null) {
                    resultItem = loaded
                } else {
                    resultError = "Could not load details for ${item.title}"
                    status = resultError ?: "Could not load details"
                    showResultScreen = false
                }
            }
        } else {
            // Native catalog: reuse the existing simple stream dialog.
            openStreams(item)
        }
    }

    /** Continue watching: reopen the item on the episode the history entry points at. */
    fun resumeItem(record: WatchRecord) {
        openItem(
            CatalogItem(
                title = record.title,
                url = record.itemUrl,
                subtitle = record.episodeLabel.takeIf { it.isNotBlank() },
                posterUrl = record.posterUrl,
                type = ItemType.entries.firstOrNull { it.name == record.type } ?: ItemType.OTHER,
            ),
            record.episodeData,
        )
    }

    /** In-app playback when the embedded engine is available, otherwise the external player. */
    fun startPlayback(session: PlaybackSession?, stream: StreamLink) {
        if (session != null && settings.inAppPlayer && VideoEngine.available) {
            playerSession = session
            status = "Playing ${session.title} in the app"
        } else {
            status = Player.open(stream, settings.playerCommand)
        }
    }

    LaunchedEffect(status) { snackbar.showSnackbar(status) }

    LaunchedEffect(Unit) {
        reloadExtensionsFromDisk()
        status = "${extensions.loaded.size} extension(s) loaded"
        refreshRepository()

        // Updates and Backup → startup behaviour.
        if (settings.autoPluginUpdates || settings.autoDownloadPlugins) updateInstalledPlugins()
        if (settings.showAppUpdates) {
            updateBanner = runCatching { AppUpdates.check(settings.installPrerelease) }
                .getOrNull()?.takeIf { it.newer }
            if (updateBanner != null) status = "Update ${updateBanner!!.version} available"
        }
    }

    LaunchedEffect(sourceIndex, extensions) {
        if (screen == Screen.Home) loadBrowse()
    }

    // Re-fetch when the configured repositories changed, e.g. after adding one.
    LaunchedEffect(screen, settingsPage) {
        if (screen == Screen.Settings && settingsPage == SettingsPage.Extensions &&
            fetchedFrom != settings.repositoryUrls
        ) {
            refreshRepository()
        }
    }

    val focusRequester = remember { androidx.compose.ui.focus.FocusRequester() }
    CloudStreamTheme(dark = darkTheme, accent = accent) {
        // The detail screen takes over the whole window, like the original's result page.
        Box(
            Modifier.fillMaxSize(),
        ) {
        val sidebarWidth = 232.dp
        val collapsed = false
        Row(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
            // New CineVault sidebar (hidden in the Player).
            if (playerSession == null) {
            Column(
                modifier = Modifier
                    .width(sidebarWidth)
                    .fillMaxHeight()
                    .background(MaterialTheme.colorScheme.surface)
                    .padding(vertical = 16.dp, horizontal = if (collapsed) 8.dp else 16.dp),
            ) {
                // Wordmark.
                if (!collapsed) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "Cine",
                            color = MaterialTheme.colorScheme.onBackground,
                            fontSize = 20.sp,
                            fontWeight = FontWeight.Normal,
                        )
                        Text(
                            "Vault",
                            color = MaterialTheme.colorScheme.onBackground,
                            fontSize = 20.sp,
                            fontWeight = FontWeight.SemiBold,
                        )
                        Spacer(Modifier.width(6.dp))
                        Box(
                            Modifier
                                .size(18.dp)
                                .clip(RoundedCornerShape(6.dp))
                                .background(MaterialTheme.colorScheme.primary),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                Icons.Filled.PlayArrow,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.onPrimary,
                                modifier = Modifier.size(12.dp),
                            )
                        }
                    }
                    Spacer(Modifier.height(16.dp))
                }
                Screen.entries.forEach { entry ->
                    val selected = screen == entry
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .background(
                                if (selected) MaterialTheme.colorScheme.primary.copy(alpha = 0.16f)
                                else Color.Transparent,
                            )
                            .clickable {
                                screen = entry
                                if (entry == Screen.Home) loadBrowse()
                            }
                            .padding(horizontal = 10.dp, vertical = 8.dp),
                    ) {
                        if (selected) {
                            Box(
                                Modifier
                                    .width(3.dp)
                                    .height(20.dp)
                                    .clip(RoundedCornerShape(2.dp))
                                    .background(MaterialTheme.colorScheme.primary),
                            )
                            Spacer(Modifier.width(8.dp))
                        } else if (!collapsed) {
                            Spacer(Modifier.width(11.dp))
                        }
                        Icon(
                            entry.icon,
                            contentDescription = entry.label,
                            tint = if (selected) MaterialTheme.colorScheme.primary
                                   else MaterialTheme.colorScheme.onBackground,
                            modifier = Modifier.size(20.dp),
                        )
                        if (!collapsed) {
                            Spacer(Modifier.width(10.dp))
                            Text(
                                entry.label,
                                color = if (selected) MaterialTheme.colorScheme.primary
                                        else MaterialTheme.colorScheme.onBackground,
                                fontSize = 14.sp,
                                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                            )
                        }
                    }
                    Spacer(Modifier.height(2.dp))
                }
                Spacer(Modifier.weight(1f))
                // Profile chip.
                if (!collapsed) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(999.dp))
                            .background(MaterialTheme.colorScheme.surfaceVariant)
                            .padding(horizontal = 10.dp, vertical = 6.dp),
                    ) {
                        Box(
                            Modifier
                                .size(24.dp)
                                .clip(RoundedCornerShape(999.dp))
                                .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.3f)),
                            contentAlignment = Alignment.Center,
                        ) {
                            Text("D", color = MaterialTheme.colorScheme.primary, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        }
                        Spacer(Modifier.width(8.dp))
                        Text("Default", fontSize = 12.sp, color = MaterialTheme.colorScheme.onBackground)
                    }
                    Spacer(Modifier.height(6.dp))
                }
                // Download badge.
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .clickable { screen = Screen.Downloads }
                        .padding(horizontal = 10.dp, vertical = 6.dp),
                ) {
                    Icon(
                        Icons.Outlined.Download,
                        contentDescription = "Downloads",
                        tint = MaterialTheme.colorScheme.onBackground,
                        modifier = Modifier.size(18.dp),
                    )
                    if (!collapsed) {
                        Spacer(Modifier.width(6.dp))
                        Text("Downloads", fontSize = 12.sp, color = MaterialTheme.colorScheme.onBackground)
                    }
                }
            }

            Box(Modifier.width(1.dp).fillMaxHeight().background(MaterialTheme.colorScheme.outline))
            }

            Column(Modifier.weight(1f).fillMaxHeight()) {
                // Top bar 64dp.
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(64.dp)
                        .background(MaterialTheme.colorScheme.background)
                        .padding(horizontal = 16.dp),
                ) {
                    if (showResultScreen || playerSession != null) {
                        IconButton(onClick = {
                            if (showResultScreen) showResultScreen = false
                            else playerSession = null
                        }) {
                            Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back")
                        }
                        Spacer(Modifier.width(8.dp))
                    }
                    if (screen == Screen.Home && sources.isNotEmpty()) {
                        Box {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier
                                    .clip(RoundedCornerShape(999.dp))
                                    .background(MaterialTheme.colorScheme.surfaceVariant)
                                    .clickable { showSources = true }
                                    .padding(horizontal = 12.dp, vertical = 6.dp),
                            ) {
                                Text(
                                    sources.getOrElse(sourceIndex) { sources.first() }.name,
                                    fontSize = 12.sp,
                                    color = MaterialTheme.colorScheme.onBackground,
                                )
                                Spacer(Modifier.width(4.dp))
                                Icon(Icons.Filled.ArrowDropDown, contentDescription = null, modifier = Modifier.size(16.dp))
                            }
                            DropdownMenu(
                                expanded = showSources,
                                onDismissRequest = { showSources = false },
                            ) {
                                sources.forEachIndexed { index, source ->
                                    DropdownMenuItem(
                                        text = { Text(source.name, fontSize = 13.sp) },
                                        leadingIcon = {
                                            if (index == sourceIndex) {
                                                Icon(Icons.Filled.Check, contentDescription = null, modifier = Modifier.size(16.dp))
                                            }
                                        },
                                        onClick = {
                                            showSources = false
                                            sourceIndex = index
                                            loadBrowse()
                                        },
                                    )
                                }
                                HorizontalDivider()
                                DropdownMenuItem(
                                    text = { Text("Use as homepage", fontSize = 13.sp) },
                                    onClick = {
                                        showSources = false
                                        settings.homepageProviderIndex = sourceIndex
                                        loadBrowse()
                                    },
                                )
                            }
                        }
                        Spacer(Modifier.width(8.dp))
                    }
                    OutlinedTextField(
                        value = query,
                        onValueChange = { query = it },
                        placeholder = { Text("Search (Ctrl+K)") },
                        singleLine = true,
                        shape = RoundedCornerShape(24.dp),
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        keyboardActions = KeyboardActions(onSearch = { runSearch() }),
                        modifier = Modifier
                            .width(420.dp)
                            .focusRequester(focusRequester),
                    )
                    Spacer(Modifier.weight(1f))
                    Text(
                        status,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        fontSize = 12.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Box(Modifier.weight(1f).padding(horizontal = 28.dp, vertical = 12.dp)) {
                    when (screen) {
                    Screen.Home -> {
                        updateBanner?.let { info ->
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(MaterialTheme.colorScheme.surface)
                                    .clickable {
                                        runCatching { Desktop.getDesktop().browse(URI(info.url)) }
                                    }
                                    .padding(horizontal = 14.dp, vertical = 10.dp),
                            ) {
                                Text(
                                    "Update ${info.version} available — click to open the download page",
                                    color = MaterialTheme.colorScheme.primary,
                                    fontSize = 13.sp,
                                    fontWeight = FontWeight.Medium,
                                )
                            }
                            Spacer(Modifier.height(10.dp))
                        }

                        HomeScreen(
                            sources = sources,
                            currentSourceIndex = sourceIndex,
                            onSelectSource = { index ->
                                sourceIndex = index
                                loadBrowse()
                            },
                            onSelectHomepage = { index ->
                                settings.homepageProviderIndex = index
                                sourceIndex = index
                                loadBrowse() },
                            items = items,
                            sections = sections,
                            continueWatching = continueWatching,
                            onResume = ::resumeItem,
                            loading = loading,
                            failure = failure,
                            onRetry = ::loadBrowse,
                            onOpen = { openItem(it) },
                            onAddExtension = {
                                screen = Screen.Settings
                                settingsPage = SettingsPage.Extensions
                            },
                            posterSize = settings.posterSize,
                            titleUnder = settings.posterTitleUnder,
                        )
                    }

                    Screen.Search -> SearchScreen(
                        query = query,
                        onQueryChange = { query = it },
                        onSubmit = ::runSearch,
                        searching = searching,
                        items = items,
                        searchGroups = searchGroups,
                        advanced = settings.advancedSearch,
                        failure = failure,
                        searches = Library.searches(),
                        onRemoveSearch = { Library.removeSearch(it) },
                        onClearSearches = { Library.clearSearches() },
                        preferredMedia = settings.preferredMedia,
                        onToggleMedia = { media ->
                            val selected = settings.preferredMedia
                            settings.preferredMedia = when {
                                selected.isEmpty() -> MediaTypeChips.map { it.first } - media
                                media in selected -> selected - media
                                else -> selected + media
                            }
                            if (query.isNotBlank()) runSearch()
                        },
                        onOpen = { openItem(it) },
                        posterSize = settings.posterSize,
                        titleUnder = settings.posterTitleUnder,
                    )

                    Screen.Library -> LibraryScreen(
                        settings = settings,
                        onOpen = { openItem(it) },
                        onResume = ::resumeItem,
                        onStatus = { status = it },
                        onHome = { screen = Screen.Home; loadBrowse() },
                    )

                    Screen.Downloads -> DownloadsScreen(
                        settings = settings,
                        onStatus = { status = it },
                        onPlayFile = { title, location ->
                            val link = StreamLink(title, location)
                            startPlayback(
                                PlaybackSession(
                                    itemUrl = location,
                                    title = title,
                                    apiName = "Download",
                                    episodes = listOf(
                                        SessionEpisode(
                                            label = title,
                                            data = location,
                                            season = null,
                                            episode = null,
                                            streams = listOf(link),
                                        ),
                                    ),
                                    directDataUrl = location,
                                ),
                                link,
                            )
                        },
                    )

                    Screen.Settings -> {
                        val settingsContent: @Composable () -> Unit = {
                            when (settingsPage) {
                        SettingsPage.Root -> SettingsRootScreen(onOpen = { settingsPage = it })

                        SettingsPage.General -> GeneralSettings(
                            settings = settings,
                            onBack = { settingsPage = SettingsPage.Root },
                            onStatus = { status = it },
                        )

                        SettingsPage.Player -> PlayerSettings(
                            settings = settings,
                            onBack = { settingsPage = SettingsPage.Root },
                        )

                        SettingsPage.Providers -> ProvidersSettings(
                            settings = settings,
                            languages = allSources.mapNotNull { it.catalog.language?.lowercase() }.distinct(),
                            testTargets = allSources.map { it.catalog },
                            onBack = { settingsPage = SettingsPage.Root },
                        )

                        SettingsPage.Layout -> LayoutSettings(
                            settings = settings,
                            dark = darkTheme,
                            onThemeChange = { darkTheme = it },
                            onBack = { settingsPage = SettingsPage.Root },
                        )

                        SettingsPage.Ui -> UiSettings(
                            settings = settings,
                            dark = darkTheme,
                            onThemeChange = { darkTheme = it },
                            onAccentChange = { hex ->
                                settings.accentColor = hex
                                accent = accentColor(hex)
                            },
                            onBack = { settingsPage = SettingsPage.Root },
                            onStatus = { status = it },
                        )

                        SettingsPage.UpdatesBackup -> UpdatesBackupSettings(
                            settings = settings,
                            onBack = { settingsPage = SettingsPage.Root },
                            onStatus = { status = it },
                            onRefreshExtensions = ::reloadExtensions,
                            onUpdatePlugins = ::updateInstalledPlugins,
                        )

                        SettingsPage.Extensions -> ExtensionsScreen(
                            settings = settings,
                            extensions = extensions,
                            installed = installedExtensions,
                            repos = repos,
                            repoLoading = repoLoading,
                            repoError = repoError,
                            repoQuery = repoQuery,
                            onQueryChange = { repoQuery = it },
                            installing = installing,
                            onReload = ::reloadExtensions,
                            onInstallFile = ::installExtension,
                            onInstallUrl = ::installExtensionFromUrl,
                            onRefreshRepository = ::refreshRepository,
                            onUpdateAll = ::updateInstalledPlugins,
                            onInstallRepository = ::installFromRepository,
                            onUninstall = ::uninstallExtension,
                            onToggleEnabled = ::setExtensionEnabled,
                            onStatus = { status = it },
                            onBack = { settingsPage = SettingsPage.Root },
                        )

                        SettingsPage.Accounts -> AccountsSettings(
                            settings = settings,
                            onBack = { settingsPage = SettingsPage.Root },
                            onStatus = { status = it },
                        )
                    }
        }
        BoxWithConstraints(Modifier.fillMaxSize()) {
            if (maxWidth >= 1000.dp) {
                Row(Modifier.fillMaxSize()) {
                    SettingsLeftPane(
                        selected = if (settingsPage == SettingsPage.Root) SettingsPage.General else settingsPage,
                        onSelect = { settingsPage = it },
                        searchQuery = settingsSearch,
                        onSearchChange = { settingsSearch = it },
                    )
                    Box(Modifier.weight(1f).fillMaxSize()) { settingsContent() }
                }
            } else {
                settingsContent()
            }
        }
    }
                }

            }
        }

        val item = activeItem
        if (item != null) {
            AlertDialog(
                onDismissRequest = { activeItem = null },
                title = { Text(item.title) },
                text = {
                    if (resolving) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            CircularProgressIndicator(Modifier.height(18.dp).width(18.dp), strokeWidth = 2.dp)
                            Spacer(Modifier.width(12.dp))
                            Text("Resolving streams…")
                        }
                    } else {
                        LazyColumn(Modifier.height(320.dp)) {
                            items(streams) { stream ->
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    TextButton(
                                        onClick = {
                                            status = Player.open(stream, settings.playerCommand)
                                            activeItem = null
                                        },
                                    ) {
                                        Text(stream.title, modifier = Modifier.padding(end = 8.dp))
                                    }
                                    TextButton(
                                        onClick = {
                                            DownloadManager.add(
                                                settings = settings,
                                                title = "${item.title} · ${stream.title}",
                                                url = stream.url,
                                                headers = stream.headers,
                                            )
                                            status = "Queued ${item.title}"
                                            activeItem = null
                                            screen = Screen.Downloads
                                        },
                                    ) { Text("Download") }
                                }
                            }
                        }
                    }
                },
                confirmButton = {
                    TextButton(onClick = { activeItem = null }) { Text("Close") }
                },
            )
        }

        if (showResultScreen && loadingResult) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(horizontal = 20.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                SkeletonBox(Modifier.fillMaxWidth().height(200.dp), cornerRadius = 12.dp)
                SkeletonBox(Modifier.fillMaxWidth(0.6f).height(24.dp), cornerRadius = 8.dp)
                SkeletonBox(Modifier.fillMaxWidth(0.4f).height(16.dp), cornerRadius = 8.dp)
                repeat(3) { SkeletonBox(Modifier.fillMaxWidth().height(36.dp), cornerRadius = 8.dp) }
            }
        } else if (showResultScreen && resultItem != null) {
            ResultScreen(
                item = resultItem!!,
                catalog = current?.catalog ?: return@CloudStreamTheme,
                posterSize = settings.posterSize,
                titleUnder = settings.posterTitleUnder,
                settings = settings,
                resumeEpisodeData = resumeEpisode,
                onDismiss = { showResultScreen = false },
                onOpenRecommendation = { related -> openItem(related) },
                onSearchTag = { tag ->
                    query = tag
                    showResultScreen = false
                    screen = Screen.Search
                    runSearch()
                },
                onStatus = { status = it },
                onPlay = { stream, session -> startPlayback(session, stream) },
                onDownload = { stream ->
                    DownloadManager.add(
                        settings = settings,
                        title = "${resultItem!!.title} · ${stream.title}",
                        url = stream.url,
                        headers = stream.headers,
                        subtitles = stream.subtitles,
                    )
                    status = "Queued ${resultItem!!.title}"
                    showResultScreen = false
                    screen = Screen.Downloads
                },
            )
        }

        // The player covers the whole window, like the original's player activity.
        playerSession?.let { session ->
            PlayerScreen(
                session = session,
                settings = settings,
                onClose = { playerSession = null },
                onStatus = { status = it },
            )
        }

        SnackbarHost(
            snackbar,
            Modifier.padding(16.dp),
        )
        }
        }
    }
}

@Composable
internal fun HomeScreen(
    sources: List<SourceEntry>,
    currentSourceIndex: Int,
    onSelectSource: (Int) -> Unit,
    onSelectHomepage: (Int) -> Unit,
    items: List<CatalogItem>,
    sections: List<CatalogSection>,
    continueWatching: List<WatchRecord>,
    onResume: (WatchRecord) -> Unit,
    loading: Boolean,
    failure: String?,
    onRetry: () -> Unit,
    onOpen: (CatalogItem) -> Unit,
    onAddExtension: () -> Unit,
    posterSize: Int,
    titleUnder: Boolean,
) {
    if (sources.isEmpty()) {
        EmptyVaultState(onAddExtension = onAddExtension)
        return
    }

    val featured = items.take(5)
    var heroIndex by remember { mutableStateOf(0) }
    var hovered by remember { mutableStateOf(false) }

    LaunchedEffect(featured.size, hovered) {
        if (featured.size <= 1 || hovered) return@LaunchedEffect
        while (true) {
            kotlinx.coroutines.delay(8000)
            heroIndex = (heroIndex + 1) % featured.size
        }
    }

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
        if (loading) {
            SkeletonBox(Modifier.fillMaxWidth().height(420.dp), cornerRadius = 0.dp)
        } else if (featured.isNotEmpty()) {
            HeroBanner(
                item = featured.getOrElse(heroIndex) { featured.first() },
                featuredCount = featured.size,
                heroIndex = heroIndex,
                onIndexChange = { heroIndex = it },
                onHoverChange = { hovered = it },
                onPlay = { onOpen(featured.getOrElse(heroIndex) { featured.first() }) },
                onMoreInfo = { onOpen(featured.getOrElse(heroIndex) { featured.first() }) },
            )
        }

        Spacer(Modifier.height(16.dp))

        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            MediaTypeChips.forEach { (_, label) ->
                Chip(label = label)
            }
        }

        Spacer(Modifier.height(16.dp))

        when {
            loading -> {
                repeat(3) {
                    SkeletonBox(Modifier.fillMaxWidth().height(200.dp).padding(vertical = 8.dp), cornerRadius = 12.dp)
                }
            }
            failure != null -> ErrorState(message = failure, onRetry = onRetry)
            else -> {
                if (continueWatching.isNotEmpty()) {
                    SectionHeader(title = "Continue watching")
                    Spacer(Modifier.height(6.dp))
                    LazyRow(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
                        items(continueWatching) { record ->
                            ContinueCard(record = record, onResume = { onResume(record) })
                        }
                    }
                    Spacer(Modifier.height(20.dp))
                }

                if (sections.isNotEmpty()) {
                    sections.forEach { section ->
                        SectionHeader(title = section.name, action = "See all", onAction = {})
                        Spacer(Modifier.height(6.dp))
                        PosterRail(
                            items = section.items,
                            titleUnder = titleUnder,
                            onOpen = onOpen,
                            onPrev = {},
                            onNext = {},
                        )
                        Spacer(Modifier.height(20.dp))
                    }
                } else {
                    SectionHeader(title = "Browse", action = "See all", onAction = {})
                    Spacer(Modifier.height(6.dp))
                    StaticPosterGrid(
                        items = items,
                        posterSize = posterSize,
                        titleUnder = titleUnder,
                        onOpen = onOpen,
                    )
                }
            }
        }

        Spacer(Modifier.height(24.dp))
    }
}

@Composable
private fun EmptyVaultState(onAddExtension: () -> Unit) {
    Column(
        modifier = Modifier.fillMaxSize().padding(32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Box(
            modifier = Modifier
                .size(120.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(MaterialTheme.colorScheme.surface),
            contentAlignment = Alignment.Center,
        ) {
            Text("Vault", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 14.sp)
        }
        Spacer(Modifier.height(16.dp))
        Text(
            "Your vault is empty",
            color = MaterialTheme.colorScheme.onBackground,
            fontSize = 22.sp,
            fontWeight = FontWeight.SemiBold,
        )
        Spacer(Modifier.height(8.dp))
        Text(
            "CineVault comes with no sources. Add an extension to start browsing.",
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            fontSize = 14.sp,
            textAlign = TextAlign.Center,
        )
        Spacer(Modifier.height(16.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            PillButton(label = "Open Extensions", onClick = onAddExtension, filled = true)
            PillButton(label = "How extensions work", onClick = {}, ghost = true)
        }
        Spacer(Modifier.height(24.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StepCard(number = "1", text = "Add a repository")
            StepCard(number = "2", text = "Install a provider")
            StepCard(number = "3", text = "Pick it as your Home source")
        }
    }
}

@Composable
private fun StepCard(number: String, text: String) {
    Column(
        modifier = Modifier
            .width(140.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(MaterialTheme.colorScheme.surface)
            .padding(12.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(number, color = MaterialTheme.colorScheme.primary, fontSize = 18.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(4.dp))
        Text(text, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, textAlign = TextAlign.Center)
    }
}

@Composable
private fun HeroBanner(
    item: CatalogItem,
    featuredCount: Int,
    heroIndex: Int,
    onIndexChange: (Int) -> Unit,
    onHoverChange: (Boolean) -> Unit,
    onPlay: () -> Unit,
    onMoreInfo: () -> Unit,
) {
    var hovered by remember { mutableStateOf(false) }
    LaunchedEffect(hovered) { onHoverChange(hovered) }
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .height(420.dp),
    ) {
        if (item.posterUrl != null) {
            AsyncImage(
                model = item.posterUrl,
                contentDescription = item.title,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        }
        Box(
            Modifier.fillMaxSize().background(
                Brush.horizontalGradient(listOf(Color.Black.copy(alpha = 0.85f), Color.Transparent)),
            ),
        )
        Box(
            Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(160.dp).background(
                Brush.verticalGradient(listOf(Color.Transparent, MaterialTheme.colorScheme.background)),
            ),
        )
        Column(
            modifier = Modifier.align(Alignment.BottomStart).padding(32.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Chip(label = item.type.displayName)
            }
            Spacer(Modifier.height(8.dp))
            Text(
                item.title,
                color = Color.White,
                fontSize = 32.sp,
                fontWeight = FontWeight.Bold,
                maxLines = 2,
            )
            Spacer(Modifier.height(8.dp))
            Spacer(Modifier.height(16.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                PillButton(label = "Play", onClick = onPlay, filled = true)
                PillButton(label = "More info", onClick = onMoreInfo, tonal = true)
            }
        }
        if (featuredCount > 1) {
            Row(
                modifier = Modifier.align(Alignment.BottomCenter).padding(bottom = 12.dp),
                horizontalArrangement = Arrangement.spacedBy(6.dp),
            ) {
                repeat(featuredCount) { i ->
                    Box(
                        modifier = Modifier
                            .size(if (i == heroIndex) 10.dp else 6.dp)
                            .clip(RoundedCornerShape(999.dp))
                            .background(if (i == heroIndex) MaterialTheme.colorScheme.primary else Color.White.copy(alpha = 0.4f))
                            .clickable { onIndexChange(i) },
                    )
                }
            }
        }
    }
}

@Composable
private fun ContinueCard(record: WatchRecord, onResume: () -> Unit) {
    Column(modifier = Modifier.width(260.dp).clickable(onClick = onResume)) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(16f / 9f)
                .clip(RoundedCornerShape(12.dp))
                .background(MaterialTheme.colorScheme.surface),
        ) {
            if (record.posterUrl != null) {
                AsyncImage(
                    model = record.posterUrl,
                    contentDescription = record.title,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            }
            Box(
                Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(4.dp).background(MaterialTheme.colorScheme.surfaceVariant),
            )
        }
        Spacer(Modifier.height(4.dp))
        Text(record.title, color = MaterialTheme.colorScheme.onBackground, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1)
        Text(watchLabel(record), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, maxLines = 1)
    }
}


@Composable
internal fun SearchScreen(
    query: String,
    onQueryChange: (String) -> Unit,
    onSubmit: () -> Unit,
    searching: Boolean,
    items: List<CatalogItem>,
    searchGroups: List<Pair<String, List<CatalogItem>>>,
    advanced: Boolean,
    failure: String?,
    searches: List<String>,
    onRemoveSearch: (String) -> Unit,
    onClearSearches: () -> Unit,
    preferredMedia: List<String>,
    onToggleMedia: (String) -> Unit,
    onOpen: (CatalogItem) -> Unit,
    posterSize: Int,
    titleUnder: Boolean,
) {
    val focusRequester = remember { androidx.compose.ui.focus.FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focusRequester.requestFocus() } }

    var segment by remember { mutableStateOf(0) }
    val segments = listOf("All", "Movies", "Series", "Anime", "Live")

    fun matchesSegment(item: CatalogItem): Boolean {
        if (segment == 0) return true
        val target = when (segment) {
            1 -> ItemType.MOVIE
            2 -> ItemType.SERIES
            3 -> ItemType.ANIME
            4 -> ItemType.LIVE
            else -> null
        } ?: return true
        return item.type == target
    }

    Column(Modifier.fillMaxSize()) {
        // Large search field.
        OutlinedTextField(
            value = query,
            onValueChange = onQueryChange,
            placeholder = { Text("Search") },
            leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    IconButton(onClick = { onQueryChange("") }) {
                        Icon(Icons.Filled.Close, contentDescription = "Clear search")
                    }
                }
            },
            singleLine = true,
            shape = RoundedCornerShape(999.dp),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            keyboardActions = KeyboardActions(onSearch = { onSubmit() }),
            modifier = Modifier
                .fillMaxWidth()
                .height(56.dp)
                .focusRequester(focusRequester),
        )

        Spacer(Modifier.height(10.dp))

        // Media-type chips.
        Row(
            Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            MediaTypeChips.forEach { (media, label) ->
                FilterChip(
                    selected = preferredMedia.isEmpty() || media in preferredMedia,
                    onClick = { onToggleMedia(media) },
                    label = { Text(label, fontSize = 11.sp) },
                )
            }
        }

        Spacer(Modifier.height(16.dp))

        if (query.isBlank()) {
            // Recent searches.
            if (searches.isNotEmpty()) {
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                    Text("Recent searches", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                    Spacer(Modifier.weight(1f))
                    TextButton(onClick = onClearSearches) { Text("Clear history", fontSize = 12.sp) }
                }
                Spacer(Modifier.height(6.dp))
                Row(
                    Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    searches.forEach { entry ->
                        FilterChip(
                            selected = false,
                            onClick = {
                                onQueryChange(entry)
                                onSubmit()
                            },
                            label = { Text(entry, fontSize = 12.sp) },
                            trailingIcon = {
                                Icon(
                                    Icons.Filled.Close,
                                    contentDescription = "Remove $entry",
                                    modifier = Modifier.size(16.dp).clickable { onRemoveSearch(entry) },
                                )
                            },
                        )
                    }
                }
                Spacer(Modifier.height(20.dp))
            }

            // Browse by type tiles.
            Text("Browse by type", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                TypeTile(label = "Movies", gradient = Brush.linearGradient(listOf(Color(0xFF3A2A1A), Color(0xFF1A1408))))
                TypeTile(label = "TV Series", gradient = Brush.linearGradient(listOf(Color(0xFF1A2A3A), Color(0xFF0A1418))))
                TypeTile(label = "Anime", gradient = Brush.linearGradient(listOf(Color(0xFF2A1A3A), Color(0xFF140818))))
                TypeTile(label = "Live", gradient = Brush.linearGradient(listOf(Color(0xFF1A3A2A), Color(0xFF081814))))
            }

            return@Column
        }

        // Segmented control.
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            segments.forEachIndexed { index, label ->
                FilterChip(
                    selected = segment == index,
                    onClick = { segment = index },
                    label = { Text(label, fontSize = 12.sp) },
                )
            }
        }

        Spacer(Modifier.height(12.dp))

        when {
            searching -> {
                LazyVerticalGrid(
                    columns = GridCells.Fixed(gridColumns(posterSize)),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                    horizontalArrangement = Arrangement.spacedBy(12.dp),
                    modifier = Modifier.fillMaxWidth().heightIn(max = 600.dp),
                ) {
                    items(12) {
                        SkeletonBox(Modifier.aspectRatio(2f / 3f), cornerRadius = 12.dp)
                    }
                }
            }
            failure != null -> Text(failure, color = MaterialTheme.colorScheme.error)
            advanced && searchGroups.isNotEmpty() -> {
                val filtered = searchGroups.map { (name, list) -> name to list.filter { matchesSegment(it) } }.filter { it.second.isNotEmpty() }
                if (filtered.isEmpty()) {
                    EmptyState(message = "Nothing found for '$query'")
                } else {
                    LazyVerticalGrid(
                        columns = GridCells.Fixed(gridColumns(posterSize)),
                        verticalArrangement = Arrangement.spacedBy(14.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        modifier = Modifier.fillMaxWidth().heightIn(max = 600.dp),
                    ) {
                        filtered.forEach { (sourceName, group) ->
                            item(key = "header:$sourceName", span = { GridItemSpan(maxLineSpan) }) {
                                Text(
                                    "$sourceName (${group.size})",
                                    color = MaterialTheme.colorScheme.primary,
                                    fontWeight = FontWeight.Medium,
                                    fontSize = 13.sp,
                                )
                            }
                            items(group, key = { "$sourceName:${it.url}:${it.title}" }) { item ->
                                PosterCell(item = item, titleUnder = titleUnder, onOpen = onOpen)
                            }
                        }
                    }
                }
            }
            items.isEmpty() -> EmptyState(
                message = "Nothing found for '$query'",
                actionLabel = null,
                onAction = null,
            )
            else -> {
                val filtered = items.filter { matchesSegment(it) }
                if (filtered.isEmpty()) {
                    EmptyState(message = "Nothing found for '$query'")
                } else {
                    PosterGrid(
                        items = filtered,
                        posterSize = posterSize,
                        titleUnder = titleUnder,
                        onOpen = onOpen,
                    )
                }
            }
        }
    }
}

@Composable
private fun TypeTile(label: String, gradient: Brush) {
    Box(
        modifier = Modifier
            .width(140.dp)
            .height(96.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(gradient),
        contentAlignment = Alignment.BottomStart,
    ) {
        Text(
            label,
            color = Color.White,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold,
            modifier = Modifier.padding(12.dp),
        )
    }
}


/** Matches a repository entry to its installed extension, whatever the local file is called. */
internal fun ExtensionLoadResult.installedVersion(plugin: RepositoryPlugin): Int? {
    val match = loaded.firstOrNull { extension ->
        extension.file.fileName.toString().substringBeforeLast('.') == plugin.internalName ||
            extension.manifest.name == plugin.internalName ||
            extension.manifest.name == plugin.name
    } ?: return null
    // A version we do not know counts as older than anything the repository offers.
    return match.manifest.version ?: 0
}
