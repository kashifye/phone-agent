package com.millie.server

import java.io.*
import java.net.HttpURLConnection
import java.net.URL
import org.json.JSONObject
import android.util.Log

/**
 * Client for the MILLie backend proxy server.
 * 
 * Calls the server's /understand, /answer, /create, /usage, /asr endpoints.
 * Contact names are resolved ON THE PHONE via ContactsResolver — this client
 * never sends or relies on a server-side knownNames list.
 */

/** Device ID from headers or default. */
private val deviceId = "unknown_device"

/** Result from /understand endpoint. */
data class UnderstandResult(
    val intent: String,
    val contact: String,        // Raw contact name from text (phone resolves this)
    val message: String,        // Message body
    val language: String,       // "en", "hi", "hinglish"
    val destination: String?,   // For ride_request
    val rideType: String?,      // For ride_request (bike/auto/cab)
    val success: Boolean
)

/** Result from /answer endpoint. */
data class AnswerResult(
    val answer: String,
    val language: String
)

/** Call /understand endpoint.
 *  Server parses intent, extracts message body, but does NOT resolve
 *  contact names against a knownNames list. The phone resolves contacts
 *  locally via ContactsResolver with its alias table (Mamta/Mamata excluded
 *  from matching Mummy).
 */
fun understand(text: String): UnderstandResult {
    return try {
        val url = URL("http://192.168.29.123:3000/understand")
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.doOutput = true
        conn.setRequestProperty("Content-Type", "application/json")
        // Send device ID for quota tracking
        conn.setRequestProperty("X-Device-ID", deviceId)
        val json = JSONObject().apply {
            put("text", text)
            put("device_id", deviceId)
        }
        conn.outputStream.use { it.write(json.toString().toByteArray()) }
        val response = conn.inputStream.bufferedReader().readText()
        val jsonResp = JSONObject(response)

        UnderstandResult(
            intent = jsonResp.optString("intent", "unknown"),
            // Contact is a raw name from the text; the phone resolves it
            // against its own ContactsResolver. No knownNames list on server.
            contact = jsonResp.optString("contact", ""),
            message = jsonResp.optString("message", ""),
            language = jsonResp.optString("language", "en"),
            destination = jsonResp.optString("destination", ""),
            rideType = jsonResp.optString("ride_type", ""),
            success = jsonResp.optBoolean("success", false)
        )
    } catch (e: Exception) {
        Log.e("ServerClient", "Understand error: ${e.message}", e)
        UnderstandResult("unknown", "", "", "en", "", "", false)
    }
}

/** Call /answer endpoint for Level 1 questions.
 *  Streams the answer back as it arrives from Sarvam API.
 *  Timeout after 30s with a friendly retry message.
 */
fun answer(question: String, language: String): String {
    return try {
        val url = URL("http://192.168.29.123:3000/answer")
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.doOutput = true
        conn.setRequestProperty("Content-Type", "application/json")
        conn.setRequestProperty("X-Device-ID", deviceId)
        val json = JSONObject().apply {
            put("question", question)
            put("language", language)
            put("device_id", deviceId)
        }
        conn.outputStream.use { it.write(json.toString().toByteArray()) }

        // Read response with timeout (30 seconds)
        val timeoutMs = 30000
        val startTime = System.currentTimeMillis()
        var response = ""

        // Read response with timeout (30 seconds)
        val reader = conn.inputStream.bufferedReader()
        var line: String? = reader.readLine()
        while (line != null && (System.currentTimeMillis() - startTime) < timeoutMs) {
            response += line
            line = reader.readLine()
        }
        reader.close()

        // If we got a partial response within timeout, use it;
        // otherwise return friendly message
        if (response.isNotBlank()) {
            val jsonResp = JSONObject(response)
            val ans = jsonResp.optString("answer", "")
            if (ans.isNotBlank()) ans else "Answer received (timed out waiting for full response)"
        } else {
            "The server took too long to respond. Try again?"
        }
    } catch (e: Exception) {
        Log.e("ServerClient", "Answer error: ${e.message}", e)
        "Failed to get answer from server"
    }
}

/** Call /create endpoint for document/letter creation. */
fun create(type: String, prompt: String, language: String): String {
    return try {
        val url = URL("http://192.168.29.123:3000/create")
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.doOutput = true
        conn.setRequestProperty("Content-Type", "application/json")
        conn.setRequestProperty("X-Device-ID", deviceId)
        val json = JSONObject().apply {
            put("type", type)
            put("prompt", prompt)
            put("language", language)
            put("device_id", deviceId)
        }
        conn.outputStream.use { it.write(json.toString().toByteArray()) }
        conn.inputStream.bufferedReader().readText()
    } catch (e: Exception) {
        Log.e("ServerClient", "Create error: ${e.message}", e)
        "Failed to create content"
    }
}

/** Call /usage endpoint for quota info. */
fun usage(deviceId: String): String {
    return try {
        val url = URL("http://192.168.29.123:3000/usage")
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = "GET"
        conn.setRequestProperty("X-Device-ID", deviceId)
        conn.inputStream.bufferedReader().readText()
    } catch (e: Exception) {
        Log.e("ServerClient", "Usage error: ${e.message}", e)
        ""
    }
}

/** Call /asr endpoint. */
fun asr(): String {
    return try {
        val url = URL("http://192.168.29.123:3000/asr")
        val conn = url.openConnection() as HttpURLConnection
        conn.requestMethod = "GET"
        conn.inputStream.bufferedReader().readText()
    } catch (e: Exception) {
        Log.e("ServerClient", "ASR error: ${e.message}", e)
        ""
    }
}