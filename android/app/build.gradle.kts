import groovy.json.JsonSlurper

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Fourni par GitHub Actions (numéro du build). En local : 1.
val buildNumber = (findProperty("buildNumber") as String?)?.toInt() ?: 1

// Notifications : valeurs lues dans app/google-services.json s'il est là (jamais dans le dépôt). Sinon, pas de notification.
val firebase: Map<String, String> = file("google-services.json").takeIf { it.exists() }?.let { f ->
    val json = JsonSlurper().parse(f) as Map<*, *>
    val project = json["project_info"] as Map<*, *>
    val client = (json["client"] as List<*>).map { it as Map<*, *> }.firstOrNull {
        ((it["client_info"] as Map<*, *>)["android_client_info"] as Map<*, *>)["package_name"] == "com.kyzer.slicer"
    } ?: error("google-services.json ne contient pas l'app com.kyzer.slicer")
    mapOf(
        "FB_APP_ID" to (client["client_info"] as Map<*, *>)["mobilesdk_app_id"].toString(),
        "FB_API_KEY" to ((client["api_key"] as List<*>).first() as Map<*, *>)["current_key"].toString(),
        "FB_PROJECT" to project["project_id"].toString(),
        "FB_SENDER" to project["project_number"].toString(),
    )
} ?: emptyMap()

android {
    namespace = "com.kyzer.slicer"
    compileSdk = 34

    defaultConfig {
        applicationId = "com.kyzer.slicer"
        minSdk = 29
        targetSdk = 34
        versionCode = buildNumber
        versionName = "1.$buildNumber"
        for (key in listOf("FB_APP_ID", "FB_API_KEY", "FB_PROJECT", "FB_SENDER")) {
            buildConfigField("String", key, "\"${firebase[key].orEmpty()}\"")
        }
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    signingConfigs {
        // Clé fixe et versionnée, comme sur Jeux à 2 : sans elle, chaque build serait signé
        // différemment et Android refuserait la mise à jour par-dessus l'ancienne version.
        create("fixe") {
            storeFile = rootProject.file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }

    buildTypes {
        debug { signingConfig = signingConfigs.getByName("fixe") }
        release {
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName("fixe")
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    composeOptions { kotlinCompilerExtensionVersion = "1.5.14" }
}

dependencies {
    val compose = platform("androidx.compose:compose-bom:2024.06.00")
    implementation(compose)
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.foundation:foundation")
    implementation("androidx.compose.material3:material3")
    implementation("androidx.activity:activity-compose:1.9.0")
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.lifecycle:lifecycle-viewmodel-ktx:2.7.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.7.0")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.8.1")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.google.firebase:firebase-messaging:24.0.0")

    testImplementation("junit:junit:4.13.2")
    // Le org.json d'Android est vide dans les tests JVM : on prend le vrai.
    testImplementation("org.json:json:20240303")

    androidTestImplementation(compose)
    androidTestImplementation("androidx.compose.ui:ui-test-junit4")
    androidTestImplementation("androidx.test.ext:junit:1.1.5")
    androidTestImplementation("androidx.test:runner:1.5.2")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.3.0")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}
