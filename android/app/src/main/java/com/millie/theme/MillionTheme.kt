package com.millie.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

/** Material theme for MILLie. */
@Composable
fun MillionTheme(content: @Composable () -> Unit) {
    val colorScheme = lightColorScheme(
        primary = androidx.compose.ui.graphics.Color(0xFF6750A4),
        secondary = androidx.compose.ui.graphics.Color(0xFFA855F7),
        background = androidx.compose.ui.graphics.Color(0xFFFFFFFF),
        surface = androidx.compose.ui.graphics.Color(0xFFFFFFFF),
        onPrimary = androidx.compose.ui.graphics.Color(0xFFFFFFFF),
        onSurface = androidx.compose.ui.graphics.Color(0xFF1F2937)
    )
    MaterialTheme(
        colorScheme = colorScheme,
        content = content
    )
}