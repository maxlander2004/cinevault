package app.cloudstream.desktop.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// CineVault palette. Keep the user's accent-color setting working: the accent picker
// value is applied on top of these palettes in CloudStreamTheme.
val CvBackground = Color(0xFF0B0B0F)
val CvSurface = Color(0xFF14141A)
val CvSurface2 = Color(0xFF1D1D26)
val CvOutline = Color(0xFF2A2A36)
val CvTextPrimary = Color(0xFFF2F2F5)
val CvTextSecondary = Color(0xFFA3A3B2)
val CvTextDisabled = Color(0xFF6E6E7E)
val CvAccentDefault = Color(0xFFF5B94A)
val CvSuccess = Color(0xFF3DDC97)
val CvError = Color(0xFFFF5C6C)
val CvInfo = Color(0xFF5CA8FF)

val CvLightBackground = Color(0xFFF6F5F2)
val CvLightSurface = Color(0xFFFFFFFF)
val CvLightTextPrimary = Color(0xFF15151A)

private val CineVaultDark = darkColorScheme(
    primary = CvAccentDefault,
    onPrimary = Color(0xFF1A1408),
    secondary = CvAccentDefault,
    onSecondary = Color(0xFF1A1408),
    tertiary = CvInfo,
    onTertiary = Color.White,
    background = CvBackground,
    onBackground = CvTextPrimary,
    surface = CvSurface,
    onSurface = CvTextPrimary,
    surfaceVariant = CvSurface2,
    onSurfaceVariant = CvTextSecondary,
    outline = CvOutline,
    outlineVariant = CvOutline,
    error = CvError,
    onError = Color.White,
    primaryContainer = CvSurface2,
    onPrimaryContainer = CvTextPrimary,
)

private val CineVaultLight = lightColorScheme(
    primary = CvAccentDefault,
    onPrimary = Color(0xFF1A1408),
    secondary = CvAccentDefault,
    onSecondary = Color(0xFF1A1408),
    tertiary = CvInfo,
    onTertiary = Color.White,
    background = CvLightBackground,
    onBackground = CvLightTextPrimary,
    surface = CvLightSurface,
    onSurface = CvLightTextPrimary,
    surfaceVariant = Color(0xFFECEAE5),
    onSurfaceVariant = Color(0xFF5A5A66),
    outline = Color(0xFFD6D4CE),
    outlineVariant = Color(0xFFD6D4CE),
    error = CvError,
    onError = Color.White,
    primaryContainer = Color(0xFFECEAE5),
    onPrimaryContainer = CvLightTextPrimary,
)

val MediaTypeChips: List<Pair<String, String>> = listOf(
    "MOVIE" to "Movies",
    "SERIES" to "TV Series",
    "ANIME" to "Anime",
    "LIVE" to "Livestreams",
    "NSFW" to "NSFW",
)

fun accentColor(value: String): Color =
    runCatching { Color(0xFF000000L or value.removePrefix("#").toLong(16)) }
        .getOrDefault(CvAccentDefault)

@Composable
fun CloudStreamTheme(
    dark: Boolean = true,
    accent: Color = CvAccentDefault,
    content: @Composable () -> Unit,
) {
    val base = if (dark) CineVaultDark else CineVaultLight
    val scheme = base.copy(
        primary = accent,
        secondary = accent,
        primaryContainer = accent.copy(alpha = 0.16f),
        onPrimaryContainer = accent,
    )
    MaterialTheme(colorScheme = scheme, content = content)
}
