package com.kyzer.slicer.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

// Mêmes teintes que la page de test du serveur.
private val Light = lightColorScheme(
    primary = Color(0xFF0B6B57),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFCDEBE2),
    onPrimaryContainer = Color(0xFF04372C),
    secondaryContainer = Color(0xFFDDE8E3),
    onSecondaryContainer = Color(0xFF1D2B26),
    background = Color(0xFFF4F5F3),
    onBackground = Color(0xFF1D2321),
    surface = Color(0xFFF4F5F3),
    onSurface = Color(0xFF1D2321),
    surfaceVariant = Color(0xFFE3E8E5),
    onSurfaceVariant = Color(0xFF55605C),
    surfaceContainer = Color(0xFFE9EDEA),
    surfaceContainerLow = Color.White,
    surfaceContainerHigh = Color.White,
    outline = Color(0xFF7A8580),
    outlineVariant = Color(0xFFD5DAD7),
    error = Color(0xFFB3261E),
)

private val Dark = darkColorScheme(
    primary = Color(0xFF58C7AB),
    onPrimary = Color(0xFF06211A),
    primaryContainer = Color(0xFF0B4A3D),
    onPrimaryContainer = Color(0xFFCDEBE2),
    secondaryContainer = Color(0xFF2B3A35),
    onSecondaryContainer = Color(0xFFDCE8E3),
    background = Color(0xFF131715),
    onBackground = Color(0xFFE8EDEA),
    surface = Color(0xFF131715),
    onSurface = Color(0xFFE8EDEA),
    surfaceVariant = Color(0xFF2B3431),
    onSurfaceVariant = Color(0xFFA3AEAA),
    surfaceContainer = Color(0xFF1A1F1D),
    surfaceContainerLow = Color(0xFF1C2220),
    surfaceContainerHigh = Color(0xFF242B28),
    outline = Color(0xFF84908B),
    outlineVariant = Color(0xFF35403C),
    error = Color(0xFFFF8A80),
)

@Composable
fun SlicerTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (isSystemInDarkTheme()) Dark else Light, content = content)
}
