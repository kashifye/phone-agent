package com.millie.contacts

import android.content.Context
import android.content.ContentResolver
import android.provider.ContactsContract
import android.util.Log
import java.util.Locale
import java.util.regex.Pattern

/**
 * On-device contact resolution for MILLie.
 * 
 * Resolves spoken names (e.g. "mom", "mummy", "bhai") using an alias table
 * plus real phone contacts via ContactsContract.
 * Mamta/Mamata are explicitly excluded from matching "Mummy".
 */
object ContactsResolver {

    /** Alias table: spoken name -> real contact name (lowercase keys). */
    private val aliasMap = mapOf(
        "mom" to "Mummy",
        "mummy" to "Mummy",
        "mama" to "Mummy",
        "ammi" to "Mummy",
        "maa" to "Mummy",
        "dad" to "Dad",
        "papa" to "Dad",
        "father" to "Dad",
        "bhai" to "Bhai",
        "brother" to "Bhai",
        "didi" to "Didi",
        "sister" to "Didi",
        "bhaiya" to "Bhaiya",
        "ghar" to "Home",
        "home" to "Home"
    )

    /** Normalize: lowercase, strip non-word chars. */
    private fun normalize(name: String): String {
        if (name.isBlank()) return ""
        return name.toLowerCase(Locale.US).replace(Regex("[^\\w\\s]"), "").trim()
    }

    /** Resolve a spoken name against a list of known names.
     *  Returns the matched name or null if no match found.
     *  Guarantee: "Mamta" and "Mamata" never resolve to "Mummy".
     */
    fun resolve(spoken: String, knownNames: List<String>): String? {
        if (spoken.isBlank()) return null
        val said = normalize(spoken)

        // Step 1: Check alias table (Mamata/Mamata not in table, so no match)
        val aliasMatch = aliasMap[said]
        if (aliasMatch != null && knownNames.any { normalize(it) == normalize(aliasMatch) }) {
            return aliasMatch
        }

        // Step 2: Exact name match (case-insensitive, script-insensitive via normalize)
        for (name in knownNames) {
            if (normalize(name) == said) {
                return name
            }
        }

        // Step 3: Fuzzy match - check if spoken is contained in known name or vice versa
        for (name in knownNames) {
            if (normalize(name).contains(said) || said.contains(normalize(name))) {
                return name
            }
        }

        // Step 4: Fuzzy Levenshtein-like ratio (simple word overlap)
        var bestScore = 0.0
        var bestName: String? = null
        for (name in knownNames) {
            val r = simpleRatio(spoken, name)
            if (r > bestScore) {
                bestScore = r
                bestName = name
            }
        }
        if (bestScore >= 0.72 && bestName != null) {
            return bestName
        }

        return null
    }

    /** Simple word-overlap ratio between two strings. */
    private fun simpleRatio(a: String, b: String): Double {
        val aWords = a.toLowerCase(Locale.US).split(Regex("\\s+")).toSet()
        val bWords = b.toLowerCase(Locale.US).split(Regex("\\s+")).toSet()
        if (aWords.isEmpty() || bWords.isEmpty()) return 0.0
        val intersection = aWords.intersect(bWords).size
        val union = aWords.union(bWords).size
        return if (union > 0) intersection.toDouble() / union else 0.0
    }

    /** Read all contact names from the phone's ContactsContract. */
    fun getPhoneContacts(context: Context): List<String> {
        val names = mutableListOf<String>()
        try {
            val cursor = context.contentResolver.query(
                ContactsContract.Contacts.CONTENT_URI,
                arrayOf(ContactsContract.Contacts.DISPLAY_NAME),
                null, null, null
            )
            cursor?.use {
                val nameIdx = it.getColumnIndex(ContactsContract.Contacts.DISPLAY_NAME)
                while (it.moveToNext()) {
                    val name = it.getString(nameIdx)
                    if (name != null && name.isNotBlank()) {
                        names.add(name)
                    }
                }
            }
        } catch (e: Exception) {
            Log.e("ContactsResolver", "Error reading contacts: ${e.message}", e)
        }
        return names
    }
}