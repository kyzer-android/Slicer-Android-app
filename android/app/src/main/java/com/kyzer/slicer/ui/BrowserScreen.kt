package com.kyzer.slicer.ui

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebIconDatabase
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import com.kyzer.slicer.Link
import com.kyzer.slicer.PageScript
import com.kyzer.slicer.R
import com.kyzer.slicer.Site
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.follow

/** Le vrai site, dans l'appli. Un modèle téléchargé arrive directement sur l'écran d'impression. */
@Composable
fun BrowserScreen(site: Site, busy: String?, snackbar: SnackbarHostState, model: SlicerViewModel) {
    val context = LocalContext.current
    var web by remember { mutableStateOf<WebView?>(null) }
    var loaded by remember { mutableIntStateOf(0) }
    var handy by remember { mutableStateOf<String?>(null) }
    BackHandler { web?.takeIf { it.canGoBack() }?.goBack() ?: model.closeSite() }
    Surface(Modifier.fillMaxSize(), color = Palette.Bar, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()) {
            Row(Modifier.fillMaxWidth().heightIn(min = 52.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                IconButton({ web?.takeIf { it.canGoBack() }?.goBack() ?: model.closeSite() }) {
                    Icon(painterResource(R.drawable.ic_back), contentDescription = "Retour")
                }
                Text(
                    busy ?: site.label, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis,
                )
                TextButton({ web?.url?.let { openOutside(context, it) } }) { Text("Ouvrir dans Chrome") }
                IconButton(model::closeSite) { Icon(painterResource(R.drawable.ic_close), contentDescription = "Fermer") }
            }
            when {
                busy != null -> LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
                loaded < 100 -> LinearProgressIndicator({ loaded / 100f }, Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
            }
            AndroidView(
                factory = { siteView(it, site, model, { handy = it }) { loaded = it }.also { view -> web = view } },
                modifier = Modifier.weight(1f).fillMaxWidth(),
                onRelease = {
                    CookieManager.getInstance().flush()
                    it.stopLoading()
                    it.destroy()
                },
            )
            SnackbarHost(snackbar)
        }
    }
    handy?.let { format -> HandyDialog(format, context) { handy = null } }
}

@Suppress("DEPRECATION") // WebIconDatabase : le seul moyen de demander au navigateur de charger les icônes.
@SuppressLint("SetJavaScriptEnabled")
private fun siteView(context: Context, site: Site, model: SlicerViewModel, onHandy: (String) -> Unit, onProgress: (Int) -> Unit) = WebView(context).apply {
    WebIconDatabase.getInstance().open(context.cacheDir.path)
    // Sans JavaScript, aucun de ces deux sites ne s'affiche. Le reste du téléphone leur est fermé.
    settings.javaScriptEnabled = true
    settings.domStorageEnabled = true
    settings.allowFileAccess = false
    settings.allowContentAccess = false
    // Garde la connexion au compte, dans l'espace privé de l'appli.
    CookieManager.getInstance().setAcceptCookie(true)
    CookieManager.getInstance().setAcceptThirdPartyCookies(this, true)
    val bridge = model.siteBridge()
    addJavascriptInterface(bridge, "SlicerFichier")
    webViewClient = object : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            when (val link = follow(request.url.toString())) {
                Link.Page -> return false
                is Link.Model -> model.download(link.url, settings.userAgentString, view.url, null)
                is Link.Handy -> onHandy(link.format)
                Link.Other -> Unit
            }
            return true
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) = view.evaluateJavascript(PageScript, null)

        override fun onPageFinished(view: WebView, url: String?) = view.evaluateJavascript(PageScript, null)

        // Sans cette réponse, Android fermerait toute l'appli avec la page.
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            model.siteLost()
            return true
        }
    }
    webChromeClient = object : WebChromeClient() {
        override fun onProgressChanged(view: WebView, newProgress: Int) = onProgress(newProgress)

        override fun onReceivedIcon(view: WebView, icon: Bitmap?) {
            icon?.let { model.siteIcon(site, it) }
        }
    }
    setDownloadListener { url, agent, disposition, _, _ ->
        if (url.startsWith("blob:")) evaluateJavascript(bridge.ask(url), null) else model.download(url, agent, this.url, disposition)
    }
    loadUrl(site.home)
}

/** Le navigateur du téléphone, même si une appli comme Bambu Handy s'est déclarée pour ces adresses. */
private fun openOutside(context: Context, url: String) {
    try {
        context.startActivity(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_BROWSER).setData(Uri.parse(url)))
    } catch (_: ActivityNotFoundException) {
        try {
            context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        } catch (_: ActivityNotFoundException) {
            // Aucun navigateur sur ce téléphone.
        }
    }
}

@Composable
private fun HandyDialog(format: String, context: Context, onDismiss: () -> Unit) = AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text("Bambu Handy n'est pas nécessaire") },
    text = {
        Column {
            Text("Touche la petite flèche à côté de ce bouton, puis « Télécharger 3MF » : le modèle s'ouvrira ici.")
            Muted("Lien reçu : $format", Modifier.padding(top = 12.dp))
        }
    },
    confirmButton = { TextButton(onDismiss) { Text("D'accord") } },
    dismissButton = {
        TextButton({
            context.getSystemService(ClipboardManager::class.java).setPrimaryClip(ClipData.newPlainText("Lien Bambu Handy", format))
            onDismiss()
        }) { Text("Copier le lien") }
    },
)
