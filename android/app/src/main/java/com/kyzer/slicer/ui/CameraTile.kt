package com.kyzer.slicer.ui

import android.graphics.Bitmap
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalLifecycleOwner
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.kyzer.slicer.R
import com.kyzer.slicer.net.Api
import com.kyzer.slicer.net.ApiError
import com.kyzer.slicer.tr
import kotlinx.coroutines.delay

private const val RETRY_MS = 5_000L

/**
 * La caméra, en tête du suivi et du contrôle. La croix la masque, une simple ligne la remplace alors.
 *
 * Elle ne tourne que sous les yeux de l'utilisateur : changer d'écran ou quitter l'appli la coupe,
 * et une coupure du flux est suivie d'une nouvelle tentative.
 */
@Composable
fun CameraTile(api: Api?, shown: Boolean, onShow: (Boolean) -> Unit) {
    if (!shown) return CameraLine { onShow(true) }
    var full by remember { mutableStateOf(false) }
    var frame by remember { mutableStateOf<Bitmap?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(api, owner) {
        if (api == null) return@LaunchedEffect
        // repeatOnLifecycle garde aussi l'affichage sur le fil de l'écran, alors que les images arrivent d'un autre.
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            frame = null
            while (true) {
                try {
                    api.camera().collect {
                        frame = it
                        error = null
                    }
                } catch (e: ApiError) {
                    error = e.message
                    frame = null
                }
                delay(RETRY_MS)
            }
        }
    }
    val picture = frame
    Box(
        Modifier.fillMaxWidth().aspectRatio(if (picture == null) 16 / 9f else picture.width / picture.height.toFloat())
            .clip(MaterialTheme.shapes.medium).background(Palette.Card),
        Alignment.Center,
    ) {
        if (picture == null) {
            Text(error ?: tr(R.string.opening_the_camera), Modifier.padding(horizontal = 48.dp), color = Palette.Muted, textAlign = TextAlign.Center)
        } else {
            Image(
                picture.asImageBitmap(), contentDescription = tr(R.string.camera_view_tap_to_enlarge),
                Modifier.fillMaxSize().clickable { full = true },
            )
        }
        CloseButton(tr(R.string.hide_the_camera), Modifier.align(Alignment.TopEnd)) { onShow(false) }
    }
    if (full && picture != null) {
        Dialog({ full = false }, DialogProperties(usePlatformDefaultWidth = false)) {
            Box(Modifier.fillMaxSize().background(Color.Black).clickable { full = false }, Alignment.Center) {
                Image(
                    picture.asImageBitmap(), contentDescription = tr(R.string.full_screen_camera_view_tap_to_close),
                    Modifier.fillMaxSize(), contentScale = ContentScale.Fit,
                )
            }
        }
    }
}

@Composable
private fun CameraLine(onShow: () -> Unit) = Row(
    Modifier.fillMaxWidth().clip(MaterialTheme.shapes.medium).background(Palette.Card)
        .clickable(role = Role.Button, onClick = onShow).heightIn(min = 48.dp).padding(horizontal = 14.dp),
    horizontalArrangement = Arrangement.spacedBy(12.dp),
    verticalAlignment = Alignment.CenterVertically,
) {
    Icon(painterResource(R.drawable.ic_monitor), contentDescription = null, Modifier.size(22.dp), tint = Palette.Muted)
    Text(tr(R.string.camera), Modifier.weight(1f))
    Text(tr(R.string.show), color = Palette.AccentText, fontWeight = FontWeight.Medium)
}
