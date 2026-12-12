package app.cloudstream.desktop.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.Download
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.compose.material.icons.outlined.Share
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TooltipBox
import androidx.compose.material3.TooltipDefaults
import androidx.compose.material3.rememberTooltipState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.cloudstream.desktop.api.Catalog
import app.cloudstream.desktop.api.CatalogItem
import app.cloudstream.desktop.api.ItemType
import app.cloudstream.desktop.api.StreamLink
import app.cloudstream.desktop.core.Bookmark
import app.cloudstream.desktop.core.DownloadManager
import app.cloudstream.desktop.core.Library
import app.cloudstream.desktop.core.Tracking
import app.cloudstream.desktop.core.PlaybackSession
import app.cloudstream.desktop.core.Player
import app.cloudstream.desktop.core.ResumePolicy
import app.cloudstream.desktop.core.SessionEpisode
import app.cloudstream.desktop.core.Settings
import app.cloudstream.desktop.core.bestDownloadLink
import app.cloudstream.desktop.core.episodeLabelOf
import app.cloudstream.desktop.core.sessionEpisodes
import app.cloudstream.desktop.core.WatchRecord
import app.cloudstream.desktop.core.legacy.DesktopEpisode
import app.cloudstream.desktop.core.legacy.EpisodeSelection
import app.cloudstream.desktop.core.legacy.LegacyCatalog
import app.cloudstream.desktop.core.legacy.ResultItem
import androidx.compose.material.icons.filled.KeyboardArrowDown
import coil3.compose.AsyncImage
import com.lagradost.cloudstream3.DubStatus
import kotlinx.coroutines.launch
import java.awt.Desktop
import java.awt.Toolkit
import java.awt.datatransfer.StringSelection
import java.net.URI
import java.util.Locale

@Composable
fun ResultScreen(
    item: ResultItem,
    catalog: Catalog,
    posterSize: Int,
    titleUnder: Boolean,
    settings: Settings,
    resumeEpisodeData: String? = null,
    onDismiss: () -> Unit,
    onPlay: (StreamLink, PlaybackSession?) -> Unit,
    onDownload: (StreamLink) -> Unit,
    onOpenRecommendation: (CatalogItem) -> Unit,
    onSearchTag: (String) -> Unit,
    onStatus: (String) -> Unit,
) {
    val legacy = catalog as? LegacyCatalog
    val scope = rememberCoroutineScope()
    var episodeMap by remember { mutableStateOf<Map<DubStatus, Map<Int, List<DesktopEpisode>>>?>(null) }
    var episodeSelection by remember { mutableStateOf<EpisodeSelection?>(null) }
    var loadingStreams by remember { mutableStateOf(false) }
    var streamError by remember { mutableStateOf<String?>(null) }
    var streams by remember { mutableStateOf<List<StreamLink>>(emptyList()) }
    var retryCount by remember { mutableStateOf(0) }
    var bookmarked by remember(item.url) { mutableStateOf(Library.isBookmarked(item.url)) }
    var sortDescending by remember { mutableStateOf(false) }
    var showSeasonMenu by remember { mutableStateOf(false) }
    var synopsisExpanded by remember { mutableStateOf(false) }

    fun episodeLabel(episode: DesktopEpisode): String = episodeLabelOf(episode)

    fun selectEpisode(season: Int, episode: DesktopEpisode) {
        val dub = episodeMap?.entries
            ?.firstOrNull { (_, seasons) -> seasons[season]?.any { it.data == episode.data } == true }
            ?.key
            ?: episodeSelection?.dubStatus
            ?: return
        episodeSelection = EpisodeSelection(dub, season, episode)
    }

    fun recordWatch(episode: DesktopEpisode?) {
        Library.recordWatch(
            WatchRecord(
                itemUrl = item.url,
                apiName = item.apiName,
                title = item.title,
                posterUrl = item.posterUrl,
                type = item.type.name,
                episodeData = episode?.data,
                episodeLabel = episode?.let(::episodeLabel).orEmpty(),
                season = episode?.season,
                episode = episode?.episode,
            ),
        )
    }

    LaunchedEffect(item, resumeEpisodeData) {
        if (!item.episodeBased) return@LaunchedEffect
        val loaded = legacy?.episodeMapFor(item.url)
        if (loaded.isNullOrEmpty()) {
            episodeMap = null
            return@LaunchedEffect
        }
        episodeMap = loaded
        val resume = resumeEpisodeData?.let { data ->
            loaded.entries.firstNotNullOfOrNull { (dub, seasons) ->
                seasons.entries.firstNotNullOfOrNull { (season, episodes) ->
                    episodes.firstOrNull { it.data == data }?.let { EpisodeSelection(dub, season, it) }
                }
            }
        }
        episodeSelection = resume ?: run {
            val firstDub = loaded.keys.first()
            val seasonsForDub = loaded[firstDub].orEmpty()
            val firstSeason = seasonsForDub.keys.firstOrNull()
            EpisodeSelection(firstDub, firstSeason, firstSeason?.let { seasonsForDub[it] }?.firstOrNull())
        }
    }

    LaunchedEffect(episodeSelection, retryCount) {
        val selection = episodeSelection
        if (selection?.canResolve != true && item.directDataUrl == null) return@LaunchedEffect
        loadingStreams = true
        streamError = null
        streams = emptyList()
        try {
            val resolved = when {
                legacy == null -> emptyList()
                item.directDataUrl != null -> legacy.streamsFor(item.directDataUrl)
                else -> legacy.streamsFor(selection?.episode?.data, selection?.episode?.name)
            }
            streams = resolved
            if (resolved.isEmpty()) streamError = "No streams returned for this item"
        } catch (t: Throwable) {
            streamError = t.message ?: "Could not resolve streams"
        } finally {
            loadingStreams = false
        }
    }

    fun downloadSeason(episodes: List<DesktopEpisode>, batchName: String) {
        val target = legacy
        if (target == null) {
            onStatus("This source cannot be batch downloaded")
            return
        }
        if (episodes.isEmpty()) return
        val group = "${item.title} · $batchName"
        scope.launch {
            var queued = 0
            var skipped = 0
            val alreadyQueued = DownloadManager.tasks.value.map { task -> task.url }.toSet()
            episodes.forEachIndexed { index, episode ->
                onStatus("Downloading ${index + 1}/${episodes.size}…")
                val links = runCatching { target.streamsFor(episode.data, episode.name) }
                    .getOrNull()
                    .orEmpty()
                val best = links.bestDownloadLink()
                if (best == null || best.url in alreadyQueued) {
                    skipped++
                    return@forEachIndexed
                }
                DownloadManager.add(
                    settings = settings,
                    title = "${item.title} · ${episodeLabel(episode)}",
                    url = best.url,
                    headers = best.headers,
                    subtitles = best.subtitles,
                    group = group,
                )
                queued++
            }
            onStatus(
                when {
                    queued > 0 && skipped > 0 ->
                        "Queued $queued episode(s); $skipped already queued or had no link"
                    queued > 0 -> "Queued $queued episode(s) for $batchName — see Downloads"
                    else -> "Nothing new to download in $batchName"
                },
            )
        }
    }

    fun playbackSession(stream: StreamLink): PlaybackSession? {
        val selection = episodeSelection
        val episodes = if (item.episodeBased && episodeMap != null) {
            sessionEpisodes(episodeMap!![selection?.dubStatus ?: DubStatus.None] ?: emptyMap())
                .map { episode ->
                    if (episode.data == selection?.episode?.data) {
                        episode.copy(streams = streams)
                    } else {
                        episode
                    }
                }
        } else {
            listOf(
                SessionEpisode(
                    label = item.title,
                    data = item.directDataUrl,
                    season = null,
                    episode = null,
                    streams = listOf(stream),
                ),
            )
        }
        if (episodes.isEmpty()) return null
        val start = episodes.indexOfFirst { episode ->
            if (item.episodeBased) episode.data == selection?.episode?.data else true
        }.coerceAtLeast(0)
        return PlaybackSession(
            itemUrl = item.url,
            title = item.title,
            apiName = item.apiName,
            posterUrl = item.posterUrl,
            type = item.type.name,
            episodes = episodes,
            startIndex = start,
            directDataUrl = item.directDataUrl,
            catalog = legacy,
        )
    }

    val resumeLabel = remember(episodeSelection, streams) {
        val sel = episodeSelection
        if (item.episodeBased && sel != null) "Resume ${episodeLabel(sel.episode!!)}" else "Play"
    }

    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState()),
        ) {
            // Header: the backdrop, with the poster and the actions drawn over it.
            // The padded Column gives the overlap. No negative padding is needed.
            Box(Modifier.fillMaxWidth()) {
                // Backdrop.
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(380.dp),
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
                            Brush.verticalGradient(listOf(Color.Transparent, MaterialTheme.colorScheme.background)),
                        ),
                    )
                    // Back button top-left.
                    IconButton(
                        onClick = onDismiss,
                        modifier = Modifier.align(Alignment.TopStart).padding(8.dp),
                    ) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Back", tint = Color.White)
                    }
                }

                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 260.dp),
                ) {
                    // Poster overlaps the last 120 dp of the backdrop.
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 20.dp),
                        verticalAlignment = Alignment.Bottom,
                    ) {
                        if (item.posterUrl != null) {
                            AsyncImage(
                                model = item.posterUrl,
                                contentDescription = item.title,
                                contentScale = ContentScale.Crop,
                                modifier = Modifier
                                    .width(200.dp)
                                    .height(300.dp)
                                    .clip(RoundedCornerShape(12.dp))
                                    .background(MaterialTheme.colorScheme.surface),
                            )
                        }
                        Spacer(Modifier.width(16.dp))
                        Column(Modifier.weight(1f).padding(bottom = 8.dp)) {
                            Text(
                                item.title,
                                style = MaterialTheme.typography.displaySmall,
                                color = MaterialTheme.colorScheme.onBackground,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                            )
                            Spacer(Modifier.height(6.dp))
                            // Metadata row.
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                item.year?.let { Text(it.toString(), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp) }
                                item.score?.takeIf { it > 0f }?.let { score ->
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Icon(Icons.Filled.Star, contentDescription = null, tint = MaterialTheme.colorScheme.primary, modifier = Modifier.size(14.dp))
                                        Spacer(Modifier.width(2.dp))
                                        Text(String.format(Locale.US, "%.1f", score), color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
                                    }
                                }
                                item.durationMinutes?.takeIf { it > 0 }?.let { Text("$it min", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp) }
                                Chip(label = item.type.displayName)
                                if (item.isLive) Chip(label = "Live")
                            }
                            Spacer(Modifier.height(6.dp))
                            // Genre chips.
                            if (item.tags.isNotEmpty()) {
                                Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                    item.tags.take(6).forEach { tag ->
                                        FilterChip(selected = false, onClick = { onSearchTag(tag) }, label = { Text(tag, fontSize = 11.sp) })
                                    }
                                }
                                Spacer(Modifier.height(6.dp))
                            }
                            // Synopsis 3 lines.
                            item.plot?.takeIf { it.isNotBlank() }?.let { plot ->
                                Text(
                                    plot,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    fontSize = 13.sp,
                                    maxLines = if (synopsisExpanded) Int.MAX_VALUE else 3,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                if (!synopsisExpanded && plot.length > 120) {
                                    TextButton(onClick = { synopsisExpanded = true }) { Text("Read more", fontSize = 12.sp) }
                                }
                            }
                        }
                    }
                    Spacer(Modifier.height(8.dp))

                    // Action row.
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 20.dp),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Button(onClick = {
                            val stream = streams.firstOrNull()
                            if (stream != null) {
                                recordWatch(episodeSelection?.episode)
                                onPlay(stream, playbackSession(stream))
                                onDismiss()
                            } else if (item.directDataUrl != null) {
                                // trigger resolve by retryCount? just play first when available
                            }
                        }) {
                            Icon(Icons.Filled.PlayArrow, contentDescription = null, modifier = Modifier.size(18.dp))
                            Spacer(Modifier.width(6.dp))
                            Text(resumeLabel, fontSize = 13.sp)
                        }
                        item.trailers.firstOrNull()?.let { trailer ->
                            OutlinedButton(onClick = {
                                onStatus(Player.open(StreamLink("Trailer", trailer), settings.playerCommand))
                            }) { Text("Trailer", fontSize = 13.sp) }
                        }
                        // Bookmark icon button with tooltip.
                        TooltipIconButton(
                            tooltip = if (bookmarked) "Remove bookmark" else "Bookmark",
                            onClick = {
                                val bookmark = Bookmark(
                                    url = item.url,
                                    apiName = item.apiName,
                                    title = item.title,
                                    posterUrl = item.posterUrl,
                                    type = item.type.name,
                                )
                                bookmarked = Library.toggleBookmark(bookmark)
                                Tracking.onBookmarkedAsync(bookmark, bookmarked)
                                onStatus(if (bookmarked) "Bookmarked ${item.title}" else "Removed bookmark")
                            },
                        ) {
                            Icon(
                                if (bookmarked) Icons.Filled.Bookmark else Icons.Outlined.BookmarkBorder,
                                contentDescription = null,
                                tint = if (bookmarked) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant,
                            )
                        }
                        TooltipIconButton(
                            tooltip = "Share",
                            onClick = {
                                runCatching { Toolkit.getDefaultToolkit().systemClipboard.setContents(StringSelection(item.url), null) }
                                onStatus("Link copied to the clipboard")
                            },
                        ) { Icon(Icons.Outlined.Share, contentDescription = null) }
                        if (item.url.startsWith("http")) {
                            TooltipIconButton(
                                tooltip = "Open in browser",
                                onClick = {
                                    runCatching { Desktop.getDesktop().browse(URI.create(item.url)) }
                                    onStatus("Opened in your browser")
                                },
                            ) { Icon(Icons.AutoMirrored.Outlined.OpenInNew, contentDescription = null) }
                        }
                    }
                }
            }

            Spacer(Modifier.height(16.dp))

            // Body: two columns.
            BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 20.dp)) {
                val twoCols = maxWidth >= 1200.dp
                if (twoCols) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(20.dp)) {
                        Column(Modifier.weight(1f)) {
                            // Season selector pill.
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Box {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(999.dp))
                                            .background(MaterialTheme.colorScheme.surfaceVariant)
                                            .clickable { showSeasonMenu = true }
                                            .padding(horizontal = 12.dp, vertical = 6.dp),
                                    ) {
                                        val sel = episodeSelection
                                        val seasonName = item.seasonNames.firstOrNull { it.first == sel?.season }?.second
                                            ?: sel?.season?.let { "Season $it" } ?: "Season"
                                        Text(seasonName, fontSize = 13.sp, color = MaterialTheme.colorScheme.onBackground)
                                        Spacer(Modifier.width(4.dp))
                                        Icon(Icons.Filled.KeyboardArrowDown, contentDescription = null, modifier = Modifier.size(16.dp))
                                    }
                                    DropdownMenu(expanded = showSeasonMenu, onDismissRequest = { showSeasonMenu = false }) {
                                        val dubs = episodeMap?.keys ?: emptySet()
                                        val allSeasons = episodeMap?.values?.flatMap { it.keys }?.sorted()?.distinct() ?: emptyList()
                                        allSeasons.forEach { season ->
                                            DropdownMenuItem(
                                                text = { Text(item.seasonNames.firstOrNull { it.first == season }?.second ?: "Season $season", fontSize = 13.sp) },
                                                onClick = {
                                                    showSeasonMenu = false
                                                    val sel = episodeSelection ?: return@DropdownMenuItem
                                                    val episodesForSeason = seasonsForSeason(season, episodeMap!![sel.dubStatus] ?: emptyMap())
                                                    episodeSelection = sel.copy(season = season, episode = episodesForSeason.firstOrNull())
                                                },
                                            )
                                        }
                                    }
                                }
                                Spacer(Modifier.width(8.dp))
                                // Dub/Sub chips.
                                if (settings.displayDubbedSubbed) {
                                    episodeMap?.keys?.forEach { status ->
                                        val label = when (status) {
                                            DubStatus.Dubbed -> "Dubbed"
                                            DubStatus.Subbed -> "Subbed"
                                            else -> "Unknown"
                                        }
                                        FilterChip(
                                            selected = episodeSelection?.dubStatus == status,
                                            onClick = {
                                                val newDub = status
                                                val seasonsForDub = episodeMap!![newDub] ?: emptyMap()
                                                val firstSeason = seasonsForDub.keys.firstOrNull()
                                                val episodesForSeason = seasonsForSeason(firstSeason, seasonsForDub)
                                                episodeSelection = EpisodeSelection(newDub, firstSeason, episodesForSeason.firstOrNull())
                                            },
                                            label = { Text(label, fontSize = 11.sp) },
                                        )
                                    }
                                }
                            }
                            Spacer(Modifier.height(8.dp))
                            // Controls line.
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                                TextButton(onClick = { sortDescending = !sortDescending }) {
                                    Text(if (sortDescending) "Newest first" else "Oldest first", fontSize = 12.sp)
                                }
                                val sel = episodeSelection
                                val episodes = sel?.let { seasonsForSeason(it.season, episodeMap?.get(it.dubStatus) ?: emptyMap()) }?.sortedBy { it.episode ?: 0 }?.let { if (sortDescending) it.reversed() else it } ?: emptyList()
                                val seasonName = item.seasonNames.firstOrNull { it.first == sel?.season }?.second ?: sel?.season?.let { "Season $it" } ?: "This season"
                                Spacer(Modifier.width(8.dp))
                                Button(onClick = { downloadSeason(episodes, seasonName) }, enabled = episodes.isNotEmpty()) {
                                    Icon(Icons.Outlined.Download, contentDescription = null, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(6.dp))
                                    Text("Download all", fontSize = 12.sp)
                                }
                                Spacer(Modifier.width(8.dp))
                                val everySeason = episodeMap?.get(sel?.dubStatus)?.toSortedMap()?.values?.flatMap { list -> list.sortedBy { it.episode ?: 0 } } ?: emptyList()
                                OutlinedButton(onClick = { downloadSeason(everySeason, "All seasons") }, enabled = everySeason.isNotEmpty()) {
                                    Text("All seasons (${everySeason.size})", fontSize = 12.sp)
                                }
                            }
                            Spacer(Modifier.height(8.dp))
                            // Episode rows.
                            val sel = episodeSelection
                            val episodes = sel?.let { seasonsForSeason(it.season, episodeMap?.get(it.dubStatus) ?: emptyMap()) }?.sortedBy { it.episode ?: 0 }?.let { if (sortDescending) it.reversed() else it } ?: emptyList()
                            if (episodes.isEmpty()) {
                                Text("No episodes for this season", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                            } else {
                                LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.heightIn(max = 420.dp)) {
                                    items(episodes, key = { it.upstream.data }) { episode ->
                                        EpisodeRowNew(
                                            episode = episode,
                                            selected = episode == sel?.episode,
                                            watched = Library.isEpisodeWatched(episode.data),
                                            nextUp = false,
                                            onClick = { selectEpisode(sel!!.season!!, episode) },
                                        )
                                    }
                                }
                            }
                        }
                        Column(Modifier.width(360.dp)) {
                            Text("Streams", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                            Spacer(Modifier.height(6.dp))
                            StreamList(
                                streams = streams,
                                loading = loadingStreams,
                                error = streamError,
                                onRetry = { retryCount++ },
                                onPlay = { stream ->
                                    recordWatch(episodeSelection?.episode)
                                    onPlay(stream, playbackSession(stream))
                                    onDismiss()
                                },
                                onDownload = { stream ->
                                    recordWatch(episodeSelection?.episode)
                                    onDownload(stream)
                                    onDismiss()
                                },
                            )
                        }
                    }
                } else {
                    Column {
                        Column(Modifier.weight(1f)) {
                            // Season selector pill.
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Box {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        modifier = Modifier
                                            .clip(RoundedCornerShape(999.dp))
                                            .background(MaterialTheme.colorScheme.surfaceVariant)
                                            .clickable { showSeasonMenu = true }
                                            .padding(horizontal = 12.dp, vertical = 6.dp),
                                    ) {
                                        val sel = episodeSelection
                                        val seasonName = item.seasonNames.firstOrNull { it.first == sel?.season }?.second
                                            ?: sel?.season?.let { "Season $it" } ?: "Season"
                                        Text(seasonName, fontSize = 13.sp, color = MaterialTheme.colorScheme.onBackground)
                                        Spacer(Modifier.width(4.dp))
                                        Icon(Icons.Filled.KeyboardArrowDown, contentDescription = null, modifier = Modifier.size(16.dp))
                                    }
                                    DropdownMenu(expanded = showSeasonMenu, onDismissRequest = { showSeasonMenu = false }) {
                                        val dubs = episodeMap?.keys ?: emptySet()
                                        val allSeasons = episodeMap?.values?.flatMap { it.keys }?.sorted()?.distinct() ?: emptyList()
                                        allSeasons.forEach { season ->
                                            DropdownMenuItem(
                                                text = { Text(item.seasonNames.firstOrNull { it.first == season }?.second ?: "Season $season", fontSize = 13.sp) },
                                                onClick = {
                                                    showSeasonMenu = false
                                                    val sel = episodeSelection ?: return@DropdownMenuItem
                                                    val episodesForSeason = seasonsForSeason(season, episodeMap!![sel.dubStatus] ?: emptyMap())
                                                    episodeSelection = sel.copy(season = season, episode = episodesForSeason.firstOrNull())
                                                },
                                            )
                                        }
                                    }
                                }
                                Spacer(Modifier.width(8.dp))
                                // Dub/Sub chips.
                                if (settings.displayDubbedSubbed) {
                                    episodeMap?.keys?.forEach { status ->
                                        val label = when (status) {
                                            DubStatus.Dubbed -> "Dubbed"
                                            DubStatus.Subbed -> "Subbed"
                                            else -> "Unknown"
                                        }
                                        FilterChip(
                                            selected = episodeSelection?.dubStatus == status,
                                            onClick = {
                                                val newDub = status
                                                val seasonsForDub = episodeMap!![newDub] ?: emptyMap()
                                                val firstSeason = seasonsForDub.keys.firstOrNull()
                                                val episodesForSeason = seasonsForSeason(firstSeason, seasonsForDub)
                                                episodeSelection = EpisodeSelection(newDub, firstSeason, episodesForSeason.firstOrNull())
                                            },
                                            label = { Text(label, fontSize = 11.sp) },
                                        )
                                    }
                                }
                            }
                            Spacer(Modifier.height(8.dp))
                            // Controls line.
                            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                                TextButton(onClick = { sortDescending = !sortDescending }) {
                                    Text(if (sortDescending) "Newest first" else "Oldest first", fontSize = 12.sp)
                                }
                                val sel = episodeSelection
                                val episodes = sel?.let { seasonsForSeason(it.season, episodeMap?.get(it.dubStatus) ?: emptyMap()) }?.sortedBy { it.episode ?: 0 }?.let { if (sortDescending) it.reversed() else it } ?: emptyList()
                                val seasonName = item.seasonNames.firstOrNull { it.first == sel?.season }?.second ?: sel?.season?.let { "Season $it" } ?: "This season"
                                Spacer(Modifier.width(8.dp))
                                Button(onClick = { downloadSeason(episodes, seasonName) }, enabled = episodes.isNotEmpty()) {
                                    Icon(Icons.Outlined.Download, contentDescription = null, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(6.dp))
                                    Text("Download all", fontSize = 12.sp)
                                }
                                Spacer(Modifier.width(8.dp))
                                val everySeason = episodeMap?.get(sel?.dubStatus)?.toSortedMap()?.values?.flatMap { list -> list.sortedBy { it.episode ?: 0 } } ?: emptyList()
                                OutlinedButton(onClick = { downloadSeason(everySeason, "All seasons") }, enabled = everySeason.isNotEmpty()) {
                                    Text("All seasons (${everySeason.size})", fontSize = 12.sp)
                                }
                            }
                            Spacer(Modifier.height(8.dp))
                            // Episode rows.
                            val sel = episodeSelection
                            val episodes = sel?.let { seasonsForSeason(it.season, episodeMap?.get(it.dubStatus) ?: emptyMap()) }?.sortedBy { it.episode ?: 0 }?.let { if (sortDescending) it.reversed() else it } ?: emptyList()
                            if (episodes.isEmpty()) {
                                Text("No episodes for this season", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp)
                            } else {
                                LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.heightIn(max = 420.dp)) {
                                    items(episodes, key = { it.upstream.data }) { episode ->
                                        EpisodeRowNew(
                                            episode = episode,
                                            selected = episode == sel?.episode,
                                            watched = Library.isEpisodeWatched(episode.data),
                                            nextUp = false,
                                            onClick = { selectEpisode(sel!!.season!!, episode) },
                                        )
                                    }
                                }
                            }
                        }
                        Spacer(Modifier.height(16.dp))
                        Column(Modifier.width(360.dp)) {
                            Text("Streams", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                            Spacer(Modifier.height(6.dp))
                            StreamList(
                                streams = streams,
                                loading = loadingStreams,
                                error = streamError,
                                onRetry = { retryCount++ },
                                onPlay = { stream ->
                                    recordWatch(episodeSelection?.episode)
                                    onPlay(stream, playbackSession(stream))
                                    onDismiss()
                                },
                                onDownload = { stream ->
                                    recordWatch(episodeSelection?.episode)
                                    onDownload(stream)
                                    onDismiss()
                                },
                            )
                        }
                    }
                }
            }

            // Cast rail.
            if (item.cast.isNotEmpty()) {
                Spacer(Modifier.height(16.dp))
                Text("Cast", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                Spacer(Modifier.height(6.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    items(item.cast) { member ->
                        Column(Modifier.width(88.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                            Box(Modifier.size(64.dp).clip(CircleShape).background(MaterialTheme.colorScheme.surface)) {
                                if (member.imageUrl != null) {
                                    AsyncImage(model = member.imageUrl, contentDescription = member.name, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                                }
                            }
                            Spacer(Modifier.height(4.dp))
                            Text(member.name, color = MaterialTheme.colorScheme.onBackground, fontSize = 11.sp, maxLines = 2, textAlign = TextAlign.Center)
                        }
                    }
                }
            }

            // Recommendations.
            if (item.recommendations.isNotEmpty()) {
                Spacer(Modifier.height(16.dp))
                Text("Recommendations", color = MaterialTheme.colorScheme.onBackground, fontWeight = FontWeight.Medium, fontSize = 14.sp)
                Spacer(Modifier.height(6.dp))
                PosterRail(
                    items = item.recommendations,
                    titleUnder = titleUnder,
                    onOpen = onOpenRecommendation,
                    onPrev = {},
                    onNext = {},
                )
            }

            Spacer(Modifier.height(24.dp))
        }
    }
}

/** Upstream's media-type labels, as the result screen's meta row shows them. */
internal val ItemType.displayName: String
    get() = when (this) {
        ItemType.MOVIE -> "Movie"
        ItemType.SERIES -> "Series"
        ItemType.ANIME -> "Anime"
        ItemType.LIVE -> "Live"
        ItemType.NSFW -> "NSFW"
        ItemType.OTHER -> "Other"
    }

private fun seasonsForSeason(
    season: Int?,
    seasonsForDub: Map<Int, List<DesktopEpisode>>,
): List<DesktopEpisode> {
    return season?.let { seasonsForDub[it] }.orEmpty()
}

@Composable
private fun EpisodeRowNew(
    episode: DesktopEpisode,
    selected: Boolean,
    watched: Boolean,
    nextUp: Boolean,
    onClick: () -> Unit,
) {
    val episodeNum = episode.episode ?: return
    val name = episode.name
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .height(96.dp)
            .clickable(onClick = onClick),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surface,
        ),
        border = if (selected) androidx.compose.foundation.BorderStroke(2.dp, MaterialTheme.colorScheme.primary) else null,
    ) {
        Row(
            modifier = Modifier.fillMaxSize().padding(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .width(120.dp)
                    .height(72.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(MaterialTheme.colorScheme.surfaceVariant),
            ) {
                if (watched) {
                    Icon(
                        Icons.Filled.Check,
                        contentDescription = "Watched",
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(16.dp).padding(4.dp).align(Alignment.TopEnd),
                    )
                }
            }
            Spacer(Modifier.width(10.dp))
            Column(Modifier.weight(1f)) {
                Text(
                    text = if (name != null) "E$episodeNum - $name" else "E$episodeNum",
                    fontSize = 13.sp,
                    color = MaterialTheme.colorScheme.onBackground,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                episode.runTimeMinutes?.let { rt ->
                    Text("$rt min", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp)
                }
                if (nextUp) {
                    Chip(label = "Next E${episodeNum}")
                }
            }
            IconButton(onClick = { }) {
                Icon(Icons.Outlined.Download, contentDescription = "Download", tint = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

@Composable
private fun StreamList(
    streams: List<StreamLink>,
    loading: Boolean,
    error: String?,
    onRetry: () -> Unit,
    onPlay: (StreamLink) -> Unit,
    onDownload: (StreamLink) -> Unit,
) {
    when {
        loading -> {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                repeat(3) {
                    SkeletonBox(Modifier.fillMaxWidth().height(48.dp), cornerRadius = 8.dp)
                }
            }
        }
        error != null -> {
            ErrorState(message = error, onRetry = onRetry)
        }
        else -> {
            if (streams.isEmpty()) {
                EmptyState(message = "No streams returned for this item")
            } else {
                LazyColumn(
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.fillMaxWidth().heightIn(max = 420.dp),
                ) {
                    items(streams) { stream ->
                        StreamRow(stream = stream, onPlay = { onPlay(stream) }, onDownload = { onDownload(stream) })
                    }
                }
            }
        }
    }
}

@Composable
private fun StreamRow(
    stream: StreamLink,
    onPlay: () -> Unit,
    onDownload: () -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(text = stream.title, fontSize = 13.sp, fontWeight = FontWeight.Medium, maxLines = 1)
            val provider = stream.headers["Referer"] ?: stream.headers["Origin"] ?: stream.headers["User-Agent"] ?: stream.url.substringBefore("/")
            Text(provider, color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 11.sp, maxLines = 1)
        }
        Chip(label = qualityOf(stream))
        Spacer(Modifier.width(6.dp))
        Button(onClick = onPlay) { Text("Play", fontSize = 12.sp) }
        Spacer(Modifier.width(6.dp))
        OutlinedButton(onClick = onDownload) { Text("Download", fontSize = 12.sp) }
    }
}

private fun qualityOf(stream: StreamLink): String {
    val t = stream.title
    if (t.contains("2160") || t.contains("4K", ignoreCase = true)) return "4K"
    if (t.contains("1080")) return "1080p"
    if (t.contains("720")) return "720p"
    return "HD"
}

@Composable
private fun TooltipIconButton(tooltip: String, onClick: () -> Unit, content: @Composable () -> Unit) {
    TooltipBox(
        positionProvider = TooltipDefaults.rememberPlainTooltipPositionProvider(),
        tooltip = { Text(tooltip, fontSize = 11.sp) },
        state = rememberTooltipState(),
    ) {
        IconButton(onClick = onClick) { content() }
    }
}

// kept for compatibility: old EpisodeSelector unused now but keep compile.
@Composable
private fun MetadataRow(item: ResultItem, duration: Int?) {
    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(item.type.displayName, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
        duration?.let { if (it > 0) Text("$it min", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 12.sp) }
    }
}
