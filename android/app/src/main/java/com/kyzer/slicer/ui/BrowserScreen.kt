package com.kyzer.slicer.ui

import android.annotation.SuppressLint
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.view.ViewGroup
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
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
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import com.kyzer.slicer.Browser
import com.kyzer.slicer.Link
import com.kyzer.slicer.ModelScript
import com.kyzer.slicer.PageScript
import com.kyzer.slicer.R
import com.kyzer.slicer.SlicerViewModel
import com.kyzer.slicer.Ui
import com.kyzer.slicer.follow
import com.kyzer.slicer.modelKey

/**
 * Le vrai site, dans l'appli. Un modèle téléchargé arrive directement sur l'écran d'impression.
 *
 * Caché, il n'affiche plus rien mais garde sa page : on la retrouve au même endroit.
 */
@Composable
fun BrowserScreen(browser: Browser, ui: Ui, snackbar: SnackbarHostState, model: SlicerViewModel) {
    val context = LocalContext.current
    var web by remember { mutableStateOf<WebView?>(null) }
    var loaded by remember { mutableIntStateOf(0) }
    var handy by remember { mutableStateOf<String?>(null) }
    DisposableEffect(Unit) {
        onDispose {
            CookieManager.getInstance().flush()
            web?.run {
                (parent as? ViewGroup)?.removeView(this)
                stopLoading()
                destroy()
            }
        }
    }
    LaunchedEffect(browser.shown) { if (browser.shown) web?.onResume() else web?.onPause() }
    if (!browser.shown) return
    LaunchedEffect(browser.jump) {
        browser.jump?.let {
            web?.loadUrl(it.url)
            model.jumped(browser.id)
        }
    }
    val busy = ui.busy
    val key = modelKey(browser.address)
    val kept = ui.favourites.orEmpty().any { it.key == key }
    BackHandler { web?.takeIf { it.canGoBack() }?.goBack() ?: model.leaveSite() }
    Surface(Modifier.fillMaxSize(), color = Palette.Bar, contentColor = Palette.Text) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().imePadding()) {
            Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                IconButton({ web?.takeIf { it.canGoBack() }?.goBack() ?: model.leaveSite() }) {
                    Icon(painterResource(R.drawable.ic_back), contentDescription = "Retour")
                }
                Column(Modifier.weight(1f)) {
                    Text(busy ?: browser.site.label, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(
                        "Ouvrir dans le navigateur",
                        Modifier.clip(MaterialTheme.shapes.small).clickable(role = Role.Button) { web?.url?.let { openOutside(context, it) } }
                            .padding(top = 2.dp, bottom = 6.dp),
                        color = Palette.Muted, fontSize = 12.sp, lineHeight = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                    )
                }
                if (key != null) {
                    IconButton({
                        val view = web
                        val url = view?.url
                        when {
                            kept -> model.removeFavourite(key)
                            url != null -> view.evaluateJavascript(ModelScript) { answer -> model.addFavourite(url, view.settings.userAgentString, answer) }
                        }
                    }, enabled = busy == null) {
                        Icon(
                            painterResource(if (kept) R.drawable.ic_star_full else R.drawable.ic_star),
                            contentDescription = if (kept) "Enlever des favoris" else "Ajouter aux favoris",
                            tint = if (kept) Palette.AccentText else Palette.Text,
                        )
                    }
                }
                IconButton(model::openFavourites) { Icon(painterResource(R.drawable.ic_favourites), contentDescription = "Voir les favoris") }
                IconButton(model::closeSite) { Icon(painterResource(R.drawable.ic_close), contentDescription = "Fermer") }
            }
            when {
                busy != null -> LinearProgressIndicator(Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
                loaded < 100 -> LinearProgressIndicator({ loaded / 100f }, Modifier.fillMaxWidth(), color = Palette.AccentBright, trackColor = Palette.Control)
            }
            AndroidView(
                // Au retour d'une pièce, c'est la même page qu'on raccroche à l'écran.
                factory = { context ->
                    val view = web ?: siteView(context, browser, model, { handy = it }) { loaded = it }.also { web = it }
                    view.apply {
                        (parent as? ViewGroup)?.removeView(this)
                        // Sans taille imposée, la page croit sa fenêtre haute de zéro et écrase ses menus déroulants.
                        layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                    }
                },
                modifier = Modifier.weight(1f).fillMaxWidth(),
            )
            if (!ui.favouritesOpen) SnackbarHost(snackbar)
        }
    }
    handy?.let { format -> HandyDialog(format, context) { handy = null } }
}

@SuppressLint("SetJavaScriptEnabled")
private fun siteView(context: Context, browser: Browser, model: SlicerViewModel, onHandy: (String) -> Unit, onProgress: (Int) -> Unit) = WebView(context).apply {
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

        // Appelé aussi quand le site change de page sans la recharger.
        override fun doUpdateVisitedHistory(view: WebView, url: String?, isReload: Boolean) {
            url?.let { model.visited(browser.id, it) }
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) = view.evaluateJavascript(PageScript, null)

        override fun onPageFinished(view: WebView, url: String?) = view.evaluateJavascript(PageScript, null)

        // Sans cette réponse, Android fermerait toute l'appli avec la page.
        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            model.siteLost(browser.id)
            return true
        }
    }
    webChromeClient = object : WebChromeClient() {
        override fun onProgressChanged(view: WebView, newProgress: Int) = onProgress(newProgress)
    }
    setDownloadListener { url, agent, disposition, _, _ ->
        if (url.startsWith("blob:")) evaluateJavascript(bridge.ask(url), null) else model.download(url, agent, this.url, disposition)
    }
    loadUrl(browser.address)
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
