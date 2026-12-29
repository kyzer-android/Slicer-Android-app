package com.kyzer.slicer

import android.content.Context
import android.content.res.Configuration
import android.content.res.Resources
import androidx.annotation.StringRes
import java.util.Locale

/** La langue de l'appli : celle choisie dans les réglages, sinon celle du téléphone. */
enum class Language(val code: String, val locale: Locale, val label: String) {
    French("fr", Locale.FRANCE, "Français"),
    English("en", Locale.US, "English");

    companion object {
        /** Celle des textes affichés. */
        @Volatile
        var current = French
            private set

        /** Va chercher un texte ; les tests, qui tournent sans Android, donnent le leur. */
        @Volatile
        private var texts: (Int, Array<out Any?>) -> String = { _, _ -> "" }

        /** [chosen] est vide pour suivre le téléphone. Une langue que l'appli n'a pas donne l'anglais. */
        fun of(chosen: String, phone: String): Language =
            entries.firstOrNull { it.code == chosen.ifEmpty { phone } } ?: English

        /** À refaire quand la langue change, dans l'appli ou dans Android. */
        fun load(context: Context) {
            val language = of(Prefs(context).language, Resources.getSystem().configuration.locales[0].language)
            val here = Configuration(context.resources.configuration).apply { setLocale(language.locale) }
            val resources = context.createConfigurationContext(here).resources
            use(language) { id, args -> if (args.isEmpty()) resources.getString(id) else resources.getString(id, *args) }
        }

        fun use(language: Language, source: (Int, Array<out Any?>) -> String) {
            texts = source
            current = language
        }

        internal fun text(@StringRes id: Int, args: Array<out Any?>): String = texts(id, args)
    }
}

/**
 * Un texte de l'appli, dans la langue en cours. Utilisable partout, pas seulement dans un écran : les messages
 * naissent aussi dans le modèle, les demandes au serveur et les notifications.
 */
fun tr(@StringRes id: Int, vararg args: Any?): String = Language.text(id, args)

/** « 0.4 » devient « 0,4 » en français. */
fun decimal(number: String): String = if (Language.current == Language.French) number.replace('.', ',') else number
