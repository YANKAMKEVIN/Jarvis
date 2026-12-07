import org.jetbrains.kotlin.gradle.dsl.JvmTarget

// Screen states and ViewModels: no Compose, no Android. Tested on the JVM on any CI runner.
plugins {
    alias(libs.plugins.kotlinMultiplatform)
}

kotlin {
    jvm {
        compilerOptions {
            jvmTarget = JvmTarget.JVM_11
        }
    }
    iosArm64()
    iosSimulatorArm64()

    sourceSets {
        commonMain.dependencies {
            api(projects.core.gateway)
            api(libs.androidx.lifecycle.viewmodel)
            implementation(libs.kotlinx.datetime)
        }
        commonTest {
            // The fakes of the domain contracts live with the contracts.
            kotlin.srcDir("../gateway/src/testFakes/kotlin")
            dependencies {
                implementation(libs.kotlin.test)
                implementation(libs.kotlinx.coroutines.test)
                implementation(libs.turbine)
            }
        }
    }
}
