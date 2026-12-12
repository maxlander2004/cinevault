@file:Suppress("DEPRECATION_ERROR")

package app.cloudstream.desktop

import androidx.compose.runtime.Composable
import androidx.compose.ui.ImageComposeScene
import androidx.compose.ui.unit.Density
import app.cloudstream.desktop.api.Catalog
import app.cloudstream.desktop.api.CatalogItem
import app.cloudstream.desktop.api.ItemType
import app.cloudstream.desktop.api.StreamLink
import app.cloudstream.desktop.core.Settings
import app.cloudstream.desktop.core.legacy.CatalogSection
import app.cloudstream.desktop.core.legacy.LegacyCatalog
import app.cloudstream.desktop.core.legacy.ResultItem
import app.cloudstream.desktop.ui.CloudStreamTheme
import app.cloudstream.desktop.ui.HomeScreen
import app.cloudstream.desktop.ui.ResultScreen
import app.cloudstream.desktop.ui.SearchScreen
import app.cloudstream.desktop.ui.SourceEntry
import com.lagradost.cloudstream3.Episode
import com.lagradost.cloudstream3.LoadResponse
import com.lagradost.cloudstream3.MainAPI
import com.lagradost.cloudstream3.TvSeriesLoadResponse
import com.lagradost.cloudstream3.TvType
import org.junit.jupiter.api.Assumptions.assumeTrue
import org.junit.jupiter.api.BeforeEach
import org.junit.jupiter.api.Test

/**
 * Renders the scrolling screens headlessly. A lazy grid inside a verticalScroll Column throws
 * "Vertically scrollable component was measured with an infinity maximum height constraints",
 * which only appears once the screen composes, so each case renders a frame and fails on throw.
 */
class HomeFlatListTest {
    private class TestCatalog : Catalog {
        override val name: String = "Test"
        override suspend fun browse(): List<CatalogItem> = emptyList()
        override suspend fun streams(item: CatalogItem): List<StreamLink> = emptyList()
    }

    @Suppress("DEPRECATION_ERROR")
    private class EpisodeProvider(private val response: LoadResponse) : MainAPI() {
        override var name: String = "Test"
        override var mainUrl: String = "https://example.invalid"
        override suspend fun load(url: String): LoadResponse? = response
    }

    private val catalog = TestCatalog()
    private val sources = listOf(SourceEntry("Test", "", "test.jar", catalog))

    private val items = (1..100).map { index ->
        CatalogItem(
            title = "Title $index",
            url = "https://example.invalid/item/$index",
            subtitle = "Episode $index",
            type = ItemType.MOVIE,
        )
    }

    @BeforeEach
    fun requireRendering() {
        // Layout constraints fail during measure, so a raster surface is all this needs; a
        // machine without fonts can still prove the screen does not throw.
        val failure = runCatching {
            org.jetbrains.skia.Surface.makeRasterN32Premul(4, 4).close()
        }.exceptionOrNull()
        if (failure != null) println("headless render unavailable: $failure")
        assumeTrue(failure == null, "Compose cannot render here (no Skiko native library)")
    }

    private fun render(content: @Composable () -> Unit) {
        val scene = ImageComposeScene(width = 1280, height = 800, density = Density(1f)) {
            CloudStreamTheme { content() }
        }
        try {
            scene.render()
            // Let LaunchedEffect work (episode map, focus) settle before the next frame.
            Thread.sleep(50)
            scene.render()
        } finally {
            scene.close()
        }
    }

    @Composable
    private fun Home(
        homeItems: List<CatalogItem>,
        sections: List<CatalogSection>,
        homeSources: List<SourceEntry>,
    ) {
        HomeScreen(
            sources = homeSources,
            currentSourceIndex = 0,
            onSelectSource = {},
            onSelectHomepage = {},
            items = homeItems,
            sections = sections,
            continueWatching = emptyList(),
            onResume = {},
            loading = false,
            failure = null,
            onRetry = {},
            onOpen = {},
            onAddExtension = {},
            posterSize = 4,
            titleUnder = true,
        )
    }

    @Test
    fun `home renders a flat list with no sections`() {
        render { Home(homeItems = items, sections = emptyList(), homeSources = sources) }
    }

    @Test
    fun `home renders sections with rails`() {
        val sections = listOf(
            CatalogSection("Trending", items.take(10)),
            CatalogSection("New releases", items.drop(10).take(10)),
        )
        render { Home(homeItems = items, sections = sections, homeSources = sources) }
    }

    @Test
    fun `home renders with no providers`() {
        render { Home(homeItems = emptyList(), sections = emptyList(), homeSources = emptyList()) }
    }

    @Test
    fun `result screen renders thirty episodes`() {
        val episodes = (1..30).map { index ->
            Episode(data = "episode-$index", name = "Episode $index", season = 1, episode = index)
        }
        val response = TvSeriesLoadResponse(
            name = "Thirty Episodes",
            url = "https://example.invalid/show",
            apiName = "Test",
            type = TvType.TvSeries,
            episodes = episodes,
        )
        val legacy = LegacyCatalog(EpisodeProvider(response), "TestPlugin")
        render {
            ResultScreen(
                item = ResultItem(response, "TestPlugin"),
                catalog = legacy,
                posterSize = 4,
                titleUnder = true,
                settings = Settings(),
                onDismiss = {},
                onPlay = { _, _ -> },
                onDownload = {},
                onOpenRecommendation = {},
                onSearchTag = {},
                onStatus = {},
            )
        }
    }

    @Test
    fun `search renders grouped advanced results`() {
        val groups = listOf(
            "Provider A" to items.take(10),
            "Provider B" to items.drop(10).take(10),
        )
        render {
            SearchScreen(
                query = "title",
                onQueryChange = {},
                onSubmit = {},
                searching = false,
                items = emptyList(),
                searchGroups = groups,
                advanced = true,
                failure = null,
                searches = emptyList(),
                onRemoveSearch = {},
                onClearSearches = {},
                preferredMedia = emptyList(),
                onToggleMedia = {},
                onOpen = {},
                posterSize = 4,
                titleUnder = true,
            )
        }
    }
}
