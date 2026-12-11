pluginManagement {
    repositories {
        gradlePluginPortal()
        mavenCentral()
        google()
        // Not maven.pkg.jetbrains.space/public/p/compose/dev: that host no longer resolves
        // (no DNS record), so any dependency request sent to it fails the build on a fresh
        // machine. Everything this project needs is on the repositories below.
    }
}

dependencyResolutionManagement {
    repositories {
        mavenCentral()
        google()
        // Upstream library dependencies that are only published there: NiceHttp and
        // NewPipeExtractor both resolve from JitPack.
        maven("https://jitpack.io")
    }
}

rootProject.name = "cloudstream-desktop"

// The extension API is published as its own module so extensions compile against a stable
// artifact instead of against the app itself.
include(":plugin-api")
include(":extensions:archive-org")

// Upstream's extension API, compiled for the JVM so real install extensions can run here.
include(":cs-compat")
