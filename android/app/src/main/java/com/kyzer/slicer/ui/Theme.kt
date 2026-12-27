package com.kyzer.slicer.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** Les couleurs de l'appli, proches de la page de l'imprimante. */
object Palette {
    val Background = Color(0xFF151517)
    val Bar = Color(0xFF1F1F22)
    val Card = Color(0xFF252528)
    val Band = Color(0xFF2F2F33)
    val Inset = Color(0xFF1B1B1E)
    val Control = Color(0xFF3A3A3F)
    val Home = Color(0xFF101012)

    /** Fond des images de pièces : assez clair pour une pièce noire, assez sombre pour une blanche. */
    val Piece = Color(0xFF5B5B60)
    val Border = Color(0xFF5D5D63)
    val Text = Color(0xFFF2F2F4)
    val Muted = Color(0xFFB4B4BA)
    val Disabled = Color(0xFF85858C)

    /** Vert canard : les boutons, les traits et interrupteurs, les textes, les fonds. */
    val Accent = Color(0xFF0B7A75)
    val AccentBright = Color(0xFF19B0A5)
    val AccentText = Color(0xFF3FC9BE)
    val AccentTint = Color(0xFF14393A)
    val GreenTint = Color(0xFF17382A)
    val Green = Color(0xFF35C274)
    val GreenText = Color(0xFF5FD394)
    val Red = Color(0xFFF2384F)
    val RedText = Color(0xFFFF8F9C)
}

private val Colours = darkColorScheme(
    primary = Palette.AccentText,
    onPrimary = Color(0xFF05211F),
    primaryContainer = Palette.AccentTint,
    onPrimaryContainer = Palette.Text,
    secondaryContainer = Palette.AccentTint,
    onSecondaryContainer = Palette.Text,
    background = Palette.Background,
    onBackground = Palette.Text,
    surface = Palette.Background,
    onSurface = Palette.Text,
    surfaceVariant = Palette.Control,
    onSurfaceVariant = Palette.Muted,
    surfaceContainer = Palette.Bar,
    surfaceContainerLow = Palette.Card,
    surfaceContainerHigh = Palette.Band,
    surfaceContainerHighest = Palette.Control,
    outline = Palette.Border,
    outlineVariant = Palette.Control,
    error = Palette.RedText,
)

private val Forms = Shapes(small = RoundedCornerShape(6.dp), medium = RoundedCornerShape(10.dp), large = RoundedCornerShape(16.dp))

private val Letters = Typography().run {
    copy(
        titleLarge = titleLarge.copy(fontSize = 18.sp, lineHeight = 24.sp, fontWeight = FontWeight.Medium),
        titleMedium = titleMedium.copy(fontSize = 15.sp, lineHeight = 20.sp, fontWeight = FontWeight.Medium),
        bodyLarge = bodyLarge.copy(fontSize = 15.sp, lineHeight = 20.sp),
        bodyMedium = bodyMedium.copy(fontSize = 13.sp, lineHeight = 18.sp),
        labelLarge = labelLarge.copy(fontSize = 15.sp),
    )
}

@Composable
fun SlicerTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = Colours, shapes = Forms, typography = Letters, content = content)
}
