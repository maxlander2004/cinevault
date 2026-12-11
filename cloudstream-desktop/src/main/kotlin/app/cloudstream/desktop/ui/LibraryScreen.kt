package app.cloudstream.desktop.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.Sort
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.cloudstream.desktop.api.CatalogItem
import app.cloudstream.desktop.api.ItemType
import app.cloudstream.desktop.core.Library
import app.cloudstream.desktop.core.ResumePolicy
import app.cloudstream.desktop.core.Settings
import app.cloudstream.desktop.core.WatchProgress
import app.cloudstream.desktop.core.WatchRecord
import app.cloudstream.desktop.core.watchLabel
import coil3.compose.AsyncImage

private enum class LibraryTab(val label: String) {
    ContinueWatching("Continue watching"),
    Bookmarks("Bookmarks"),
}

@Composable
fun LibraryScreen(
    settings: Settings,
    onOpen: (CatalogItem) -> Unit,
    onResume: (WatchRecord) -> Unit,
    onStatus: (String) -> Unit,
    onHome: () -> Unit = {},
) {
    val version by Library.changes.collectAsState()
    val history = remember(version) { Library.history() }
    val bookmarks = remember(version) { Library.bookmarks() }

    var tab by remember { mutableStateOf(LibraryTab.ContinueWatching) }
    var filter by remember { mutableStateOf("") }
    var sortByName by remember { mutableStateOf(false) }
    var showSort by remember { mutableStateOf(false) }
    var showOverflow by remember { mutableStateOf(false) }
    var confirmClearHistory by remember { mutableStateOf(false) }
    var confirmClearBookmarks by remember { mutableStateOf(false) }

    fun visible(items: List<CatalogItem>): List<CatalogItem> = items.filter { item ->
        (settings.preferredMedia.isEmpty() || item.type.name in settings.preferredMedia ||
            item.type == ItemType.OTHER) && (settings.nsfwEnabled || item.type != ItemType.NSFW)
    }

    val records: List<CatalogItem> = history.map { record ->
        CatalogItem(
            title = record.title,
            url = record.itemUrl,
            subtitle = watchLabel(record).takeIf { it.isNotBlank() },
            posterUrl = record.posterUrl,
            type = ItemType.entries.firstOrNull { it.name == record.type } ?: ItemType.OTHER,
        )
    }
    val marked: List<CatalogItem> = bookmarks.map { bookmark ->
        CatalogItem(
            title = bookmark.title,
            url = bookmark.url,
            subtitle = bookmark.apiName.takeIf { it.isNotBlank() },
            posterUrl = bookmark.posterUrl,
            type = ItemType.entries.firstOrNull { it.name == bookmark.type } ?: ItemType.OTHER,
        )
    }

    val shownRecords = history.filter { record ->
        filter.isBlank() || record.title.contains(filter, ignoreCase = true)
    }.let { list -> if (sortByName) list.sortedBy { it.title.lowercase() } else list }

    val shownBookmarks = visible(marked)
        .filter { filter.isBlank() || it.title.contains(filter, ignoreCase = true) }
        .let { list -> if (sortByName) list.sortedBy { it.title.lowercase() } else list }

    Column(Modifier.fillMaxSize()) {
        // Header row.
        Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
            Text(
                "Library",
                style = MaterialTheme.typography.headlineMedium,
                color = MaterialTheme.colorScheme.onBackground,
            )
            Spacer(Modifier.weight(1f))
            TextButton(onClick = { showSort = true }) {
                Icon(Icons.AutoMirrored.Outlined.Sort, contentDescription = null, modifier = Modifier.size(18.dp))
                Spacer(Modifier.width(6.dp))
                Text(if (sortByName) "A-Z" else "Newest")
            }
            Spacer(Modifier.width(8.dp))
            val hasShown = if (tab == LibraryTab.ContinueWatching) shownRecords.isNotEmpty() else shownBookmarks.isNotEmpty()
            if (hasShown) {
                Button(onClick = {
                    if (tab == LibraryTab.ContinueWatching) {
                        shownRecords.randomOrNull()?.let(onResume)
                    } else {
                        shownBookmarks.randomOrNull()?.let(onOpen)
                    }
                }) { Text("Surprise me") }
            }
            Spacer(Modifier.width(8.dp))
            Box {
                IconButton(onClick = { showOverflow = true }) {
                    Icon(Icons.Outlined.MoreVert, contentDescription = "More")
                }
                DropdownMenu(expanded = showOverflow, onDismissRequest = { showOverflow = false }) {
                    if (history.isNotEmpty()) {
                        DropdownMenuItem(
                            text = { Text("Clear history") },
                            onClick = { showOverflow = false; confirmClearHistory = true },
                        )
                    }
                    if (bookmarks.isNotEmpty()) {
                        DropdownMenuItem(
                            text = { Text("Clear bookmarks") },
                            onClick = { showOverflow = false; confirmClearBookmarks = true },
                        )
                    }
                }
            }
        }
        Spacer(Modifier.height(10.dp))

        // Underlined tabs.
        Row(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
            LibraryTab.entries.forEach { entry ->
                val count = if (entry == LibraryTab.ContinueWatching) history.size else bookmarks.size
                Column(
                    modifier = Modifier.clickable { tab = entry },
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            entry.label,
                            color = if (tab == entry) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            fontWeight = if (tab == entry) FontWeight.SemiBold else FontWeight.Normal,
                            fontSize = 14.sp,
                        )
                        if (count > 0) {
                            Spacer(Modifier.width(6.dp))
                            Box(
                                modifier = Modifier
                                    .clip(RoundedCornerShape(999.dp))
                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.16f))
                                    .padding(horizontal = 6.dp, vertical = 2.dp),
                            ) {
                                Text(count.toString(), color = MaterialTheme.colorScheme.primary, fontSize = 10.sp)
                            }
                        }
                    }
                    Spacer(Modifier.height(4.dp))
                    Box(
                        modifier = Modifier
                            .height(2.dp)
                            .width(40.dp)
                            .background(if (tab == entry) MaterialTheme.colorScheme.primary else Color.Transparent),
                    )
                }
            }
        }
        Spacer(Modifier.height(10.dp))

        // Search field.
        OutlinedTextField(
            value = filter,
            onValueChange = { filter = it },
            placeholder = { Text("Search your library") },
            leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
            trailingIcon = {
                if (filter.isNotEmpty()) {
                    IconButton(onClick = { filter = "" }) {
                        Icon(Icons.Filled.Close, contentDescription = "Clear")
                    }
                }
            },
            singleLine = true,
            shape = RoundedCornerShape(24.dp),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            modifier = Modifier.width(520.dp),
        )
        Spacer(Modifier.height(12.dp))

        when (tab) {
            LibraryTab.ContinueWatching -> {
                if (shownRecords.isEmpty()) {
                    EmptyState(
                        message = "Nothing in progress. Start something!",
                        actionLabel = "Go to Home",
                        onAction = onHome,
                    )
                } else {
                    LazyVerticalGrid(
                        columns = GridCells.Fixed(gridColumns(settings.posterSize).coerceAtMost(4)),
                        verticalArrangement = Arrangement.spacedBy(14.dp),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                    ) {
                        items(shownRecords, key = { it.itemUrl }) { record ->
                            val progress = Library.progressFor(record.itemUrl, record.episodeData)
                            val fraction = if (progress != null && progress.durationMs > 0) {
                                (progress.positionMs.toFloat() / progress.durationMs).coerceIn(0f, 1f)
                            } else 0f
                            ContinueLibCard(
                                record = record,
                                fraction = fraction,
                                onResume = { onResume(record) },
                                onRemove = { Library.clearProgress(record.itemUrl, record.episodeData); onStatus("Removed") },
                            )
                        }
                    }
                }
            }
            LibraryTab.Bookmarks -> {
                if (shownBookmarks.isEmpty()) {
                    EmptyState(message = "No bookmarks yet. Tap the heart on any title.")
                } else {
                    PosterGrid(
                        items = shownBookmarks,
                        posterSize = settings.posterSize,
                        titleUnder = settings.posterTitleUnder,
                        onOpen = onOpen,
                    )
                }
            }
        }
    }

    if (showSort) {
        AlertDialog(
            onDismissRequest = { showSort = false },
            title = { Text("Sort by") },
            text = {
                Column {
                    listOf(true to "Name (A-Z)", false to "Newest first").forEach { (byName, label) ->
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp)).clickable {
                                sortByName = byName
                                showSort = false
                            }.padding(vertical = 10.dp, horizontal = 4.dp),
                        ) {
                            Text(
                                label,
                                color = if (sortByName == byName) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                                fontWeight = if (sortByName == byName) FontWeight.Medium else FontWeight.Normal,
                            )
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { showSort = false }) { Text("Close") } },
        )
    }

    if (confirmClearHistory) {
        AlertDialog(
            onDismissRequest = { confirmClearHistory = false },
            title = { Text("Clear history?") },
            text = { Text("This removes all watch history.") },
            confirmButton = {
                TextButton(onClick = {
                    Library.clearHistory()
                    onStatus("Watch history cleared")
                    confirmClearHistory = false
                }) { Text("Clear") }
            },
            dismissButton = { TextButton(onClick = { confirmClearHistory = false }) { Text("Cancel") } },
        )
    }

    if (confirmClearBookmarks) {
        AlertDialog(
            onDismissRequest = { confirmClearBookmarks = false },
            title = { Text("Clear bookmarks?") },
            text = { Text("This removes all bookmarks.") },
            confirmButton = {
                TextButton(onClick = {
                    bookmarks.forEach { Library.removeBookmark(it.url) }
                    onStatus("Bookmarks cleared")
                    confirmClearBookmarks = false
                }) { Text("Clear") }
            },
            dismissButton = { TextButton(onClick = { confirmClearBookmarks = false }) { Text("Cancel") } },
        )
    }
}

@Composable
private fun ContinueLibCard(
    record: WatchRecord,
    fraction: Float,
    onResume: () -> Unit,
    onRemove: () -> Unit,
) {
    var hovered by remember { mutableStateOf(false) }
    Column(modifier = Modifier.clickable(onClick = onResume)) {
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
            // progress bar
            Box(
                Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .height(4.dp)
                    .background(MaterialTheme.colorScheme.surfaceVariant),
            ) {
                Box(
                    Modifier
                        .fillMaxWidth(fraction)
                        .height(4.dp)
                        .background(MaterialTheme.colorScheme.primary),
                )
            }
            if (hovered) {
                IconButton(
                    onClick = onRemove,
                    modifier = Modifier.align(Alignment.TopEnd).padding(4.dp),
                ) {
                    Icon(Icons.Filled.Close, contentDescription = "Remove", tint = Color.White)
                }
            }
        }
        Spacer(Modifier.height(4.dp))
        Text(record.title, color = MaterialTheme.colorScheme.onBackground, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1)
        Text(watchLabel(record), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, maxLines = 1)
    }
}
