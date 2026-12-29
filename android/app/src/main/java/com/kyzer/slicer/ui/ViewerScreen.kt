package com.kyzer.slicer.ui

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color
import android.net.Uri
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.kyzer.slicer.R
import com.kyzer.slicer.Viewer
import com.kyzer.slicer.tr
import org.json.JSONArray
import java.io.File
import java.io.IOException

/** Une pièce en grand, qu'on fait tourner du doigt. Sans forme 3D, on montre son image et la raison. */
@Composable
fun ViewerScreen(viewer: Viewer, onFail: () -> Unit, onClose: () -> Unit) {
    BackHandler(onBack = onClose)
    Surface(Modifier.fillMaxSize(), color = Palette.Bar, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()) {
            Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClose) { Icon(painterResource(R.drawable.ic_back), contentDescription = tr(R.string.back)) }
                Text(viewer.title, Modifier.weight(1f), style = MaterialTheme.typography.titleLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                IconButton(onClose) { Icon(painterResource(R.drawable.ic_close), contentDescription = tr(R.string.close)) }
            }
            val shape = viewer.shape
            if (shape != null) {
                AndroidView(
                    factory = { context -> shapeView(context, shape, viewer.colours, onFail) },
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                    onRelease = { it.destroy() },
                )
            } else {
                Piece(viewer.picture, Modifier.weight(1f).fillMaxWidth(), tr(R.string.picture_of_the_part))
                Text(viewer.reason, Modifier.padding(16.dp), color = Palette.Muted)
            }
        }
    }
}

/** Une adresse qui n'existe pas : la page et la pièce viennent toujours de l'appli, jamais d'Internet. */
private const val HOME = "https://vue3d.invalid/"

/** La page 3D de l'appli (assets/vue3d), sans aucun accès au réseau. */
@SuppressLint("SetJavaScriptEnabled")
private fun shapeView(context: Context, shape: File, colours: List<String>, onFail: () -> Unit) = WebView(context).apply {
    layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
    setBackgroundColor(Color.rgb(0x5C, 0x5C, 0x60))
    settings.javaScriptEnabled = true
    settings.allowFileAccess = false
    settings.allowContentAccess = false
    addJavascriptInterface(ShapeBridge(onFail), "Appli")
    webViewClient = object : WebViewClient() {
        override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse = try {
            when (request.url.toString().substringBefore('#')) {
                HOME -> WebResourceResponse("text/html", "utf-8", context.assets.open("vue3d/index.html"))
                HOME + "piece" -> WebResourceResponse("application/octet-stream", null, shape.inputStream())
                else -> absent()
            }
        } catch (_: IOException) {
            absent()
        }

        // Pièce trop lourde pour la mémoire du téléphone : sans cette réponse, Android fermerait l'appli.
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            onFail()
            return true
        }
    }
    loadUrl(HOME + "#" + Uri.encode(JSONArray(colours).toString()))
}

private fun absent() = WebResourceResponse("text/plain", "utf-8", 404, "Absent", emptyMap(), "".byteInputStream())

/** Ce que la page dit à l'appli. */
class ShapeBridge(private val onFail: () -> Unit) {
    @JavascriptInterface
    fun pret() = Unit

    /** Les gestes possibles, dans la langue de l'appli. */
    @JavascriptInterface
    fun aide(): String = tr(R.string.one_finger_to_rotate)

    @JavascriptInterface
    fun echec(@Suppress("UNUSED_PARAMETER") reason: String) = onFail()
}
