import com.android.build.api.variant.BuildConfigField

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.plugin.compose")
}

val runtimeUid = providers.gradleProperty("aazRuntimeUid")
    .orNull
    ?.toIntOrNull()
    ?.takeIf { it > 0 }
    ?: -1

android {
    namespace = "org.agenticai.zero"
    compileSdk = 35

    defaultConfig {
        applicationId = "org.agenticai.zero"
        minSdk = 26
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"
    }

    buildFeatures {
        buildConfig = true
        compose = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

androidComponents {
    onVariants { variant ->
        variant.buildConfigFields?.put(
            "AAZ_RUNTIME_PEER_UID",
            BuildConfigField(
                type = "int",
                value = runtimeUid.toString(),
                comment = "Owner-pinned Runtime peer UID; -1 disables IPC.",
            ),
        )
        variant.buildConfigFields?.put(
            "AAZ_RUNTIME_SOCKET_NAME",
            BuildConfigField(
                type = "String",
                value = "\"aaz.runtime.snapshot.v1\"",
                comment = "Abstract Unix socket name for read-only IPC.",
            ),
        )
    }
}

dependencies {
    val composeBom = platform("androidx.compose:compose-bom:2025.02.00")
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.10.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-compose:2.8.7")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.8.7")
}
