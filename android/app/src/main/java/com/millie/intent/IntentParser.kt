package com.millie.intent

import com.millie.contacts.ContactsResolver
import com.millie.server.ServerClient

class IntentParser(
    private val resolver: ContactsResolver,
    private val server: ServerClient
) {

    data class ParsedIntent(
        val intent: String,
        val contact: String,
        val message: String,
        val language: String,
        val destination: String,
        val rideType: String,
        val success: Boolean
    )

    fun parse(transcript: String): ParsedIntent {
        val normalized = transcript.trim().lowercase()
        if (normalized.contains("whatsapp") || normalized.contains("message") ||
            normalized.contains("bhejo") || normalized.contains("send")) {
            val contact = extractContact(normalized)
            val message = extractMessage(transcript, contact)
            return ParsedIntent(
                intent = "whatsapp_message",
                contact = contact,
                message = message,
                language = "en",
                destination = "",
                rideType = "",
                success = contact.isNotEmpty() && message.isNotEmpty()
            )
        }
        if (normalized.contains("ride") || normalized.contains("bike") ||
            normalized.contains("auto") || normalized.contains("cab") ||
            normalized.contains("uber") || normalized.contains("ola") ||
            normalized.contains("rapido")) {
            val dest = extractDestination(normalized)
            val type = extractRideType(normalized)
            return ParsedIntent(
                intent = "ride_request",
                contact = "",
                message = "",
                language = "en",
                destination = dest,
                rideType = type,
                success = dest.isNotEmpty()
            )
        }
        return ParsedIntent(
            intent = "unknown",
            contact = "",
            message = "",
            language = "en",
            destination = "",
            rideType = "",
            success = false
        )
    }

    private fun extractContact(normalized: String): String {
        val words = normalized.split(" ")
        val grammarWords = setOf("ko", "se", "message", "bolo", "bhejo", "send", "theek", "hain", "hai")
        for (word in words) {
            if (!grammarWords.contains(word) && word.length > 1) {
                return word
            }
        }
        return ""
    }

    private fun extractMessage(transcript: String, contact: String): String {
        var body = transcript.replace(Regex("\\b" + contact + "\\b", RegexOption.IGNORE_CASE), " ")
        val grammarWords = setOf("ko", "se", "please", "bolo", "batao", "bhejo", "send", "theek", "hain", "hai")
        for (word in grammarWords) {
            body = body.replace(Regex("\\b" + word + "\\b", RegexOption.IGNORE_CASE), " ")
        }
        return body.trim()
    }

    private fun extractDestination(normalized: String): String {
        val words = normalized.split(" ")
        if (words.size > 3) {
            return words.takeLast(3).joinToString(" ")
        }
        return normalized.trim()
    }

    private fun extractRideType(normalized: String): String {
        if (normalized.contains("bike")) return "bike"
        if (normalized.contains("auto")) return "auto"
        if (normalized.contains("cab") || normalized.contains("car")) return "cab"
        return ""
    }
}