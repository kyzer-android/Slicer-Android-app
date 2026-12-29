package com.kyzer.slicer.ui

import android.media.AudioManager
import android.widget.VideoView
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.kyzer.slicer.R
import com.kyzer.slicer.Video
import com.kyzer.slicer.tr
import kotlinx.coroutines.delay

/** Lit un timelapse sans quitter l'appli. Rien n'est copié dans la galerie tant qu'on ne le demande pas. */
@Composable
fun PlayerScreen(video: Video, busy: String?, snackbar: SnackbarHostState, onSave: () -> Unit, onClose: () -> Unit) {
    BackHandler(onBack = onClose)
    var view by remember { mutableStateOf<VideoView?>(null) }
    var ratio by remember { mutableFloatStateOf(16 / 9f) }
    var length by remember { mutableIntStateOf(0) }
    var position by remember { mutableIntStateOf(0) }
    var playing by remember { mutableStateOf(true) }
    var dragging by remember { mutableStateOf(false) }
    var unreadable by remember { mutableStateOf(false) }

    LaunchedEffect(view) {
        val player = view ?: return@LaunchedEffect
        while (true) {
            if (length > 0) {
                playing = player.isPlaying
                if (!dragging) position = player.currentPosition
            }
            delay(100)
        }
    }

    Surface(Modifier.fillMaxSize(), color = Color.Black, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClose) { Icon(painterResource(R.drawable.ic_back), contentDescription = tr(R.string.back)) }
                Text(video.name, style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            Column(Modifier.weight(1f).fillMaxWidth(), Arrangement.spacedBy(14.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
                Box(Modifier.weight(1f, fill = false).aspectRatio(ratio), Alignment.Center) {
                    AndroidView(
                        factory = { context ->
                            VideoView(context).apply {
                                // Un timelapse n'a pas de son : inutile de couper la musique en cours.
                                setAudioFocusRequest(AudioManager.AUDIOFOCUS_NONE)
                                setOnPreparedListener { media ->
                                    if (media.videoWidth > 0 && media.videoHeight > 0) ratio = media.videoWidth / media.videoHeight.toFloat()
                                    length = media.duration.coerceAtLeast(1)
                                }
                                setOnErrorListener { _, _, _ ->
                                    unreadable = true
                                    true
                                }
                                setVideoPath(video.file.path)
                                start()
                                view = this
                            }
                        },
                        modifier = Modifier.fillMaxSize(),
                        onRelease = { it.stopPlayback() },
                    )
                    if (unreadable) {
                        Text(
                            tr(R.string.this_phone_cant_play_this_video_save_it_to),
                            Modifier.padding(24.dp), textAlign = TextAlign.Center,
                        )
                    } else {
                        // Toucher l'image met en pause ; le bouton n'est montré qu'à l'arrêt, pour ne rien cacher.
                        Box(
                            Modifier.fillMaxSize().clickable(onClickLabel = if (playing) tr(R.string.pause) else tr(R.string.play), role = Role.Button) {
                                view?.let { if (it.isPlaying) it.pause() else it.start() }
                            },
                            Alignment.Center,
                        ) {
                            if (!playing) {
                                Box(Modifier.size(64.dp).clip(CircleShape).background(Color.Black.copy(alpha = 0.68f)), Alignment.Center) {
                                    Icon(painterResource(R.drawable.ic_play), contentDescription = tr(R.string.play), Modifier.size(32.dp), tint = Color.White)
                                }
                            }
                        }
                    }
                }
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
                    Muted(clock(position / 1000))
                    Slider(
                        value = position.toFloat().coerceIn(0f, length.toFloat().coerceAtLeast(1f)),
                        onValueChange = {
                            dragging = true
                            position = it.toInt()
                            view?.seekTo(position)
                        },
                        modifier = Modifier.weight(1f),
                        enabled = length > 0 && !unreadable,
                        valueRange = 0f..length.toFloat().coerceAtLeast(1f),
                        onValueChangeFinished = { dragging = false },
                        colors = SliderDefaults.colors(thumbColor = Color.White, activeTrackColor = Palette.AccentBright, inactiveTrackColor = Color(0xFF4A4A50)),
                    )
                    Muted(clock((length + 500) / 1000))
                }
            }
            SnackbarHost(snackbar)
            PlainButton(
                busy ?: tr(R.string.save_to_the_phone), Modifier.fillMaxWidth().padding(16.dp), enabled = busy == null, icon = R.drawable.ic_download, onClick = onSave,
            )
        }
    }
}
