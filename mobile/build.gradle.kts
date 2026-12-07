plugins {
    alias(libs.plugins.androidApplication) apply false
    alias(libs.plugins.androidMultiplatformLibrary) apply false
    alias(libs.plugins.composeCompiler) apply false
    alias(libs.plugins.composeMultiplatform) apply false
    alias(libs.plugins.kotlinMultiplatform) apply false
    alias(libs.plugins.kotlinxSerialization) apply false
    alias(libs.plugins.detekt)
    alias(libs.plugins.kover)
}

// Static analysis of every Kotlin source of the project, in one pass (no compilation needed).
// There is no baseline: anything detekt reports fails the build.
detekt {
    buildUponDefaultConfig = true
    parallel = true
    config.setFrom(files("config/detekt/detekt.yml"))
    basePath = projectDir
    source.setFrom(
        fileTree(projectDir) {
            include("**/src/**/*.kt")
            exclude("**/build/**")
        },
    )
}

// Coverage of the domain, data and presentation layers (JVM tests). The CI fails below the bound.
val coveredModules = listOf(":core:gateway", ":core:presentation")

dependencies {
    coveredModules.forEach { kover(project(it)) }
}

subprojects {
    if (path in coveredModules) apply(plugin = "org.jetbrains.kotlinx.kover")
    // A failing test prints its message and stack trace in the CI log, not only its name.
    tasks.withType<AbstractTestTask>().configureEach {
        testLogging {
            events("failed")
            exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
        }
    }
}

kover {
    reports {
        filters {
            excludes {
                // Generated serializers: no behaviour of ours to cover.
                annotatedBy("kotlinx.serialization.Serializable")
            }
        }
        verify {
            rule("Line coverage of the domain, data and presentation layers") {
                minBound(90)
            }
        }
    }
}
