package com.millie.server

import java.io.*
import java.net.HttpURLConnection
import java.net.URL
import org.json.JSONObject

/** Client for the MILLie backend proxy server. */
class ServerClient {

    private val baseUrl = "http://localhost:3000"
    private val deviceId = "unknown_device"

    data class UnderstandResult(
        val intent: String,
        val contact: String,
        val message: String,
        val language: String,
        val destination: String,
        val rideType: String,
        val success: Boolean
    )

    /** Call /understand endpoint. */
    fun understand(text: String): UnderstandResult {
        return try {
            val url = URL("$baseUrl/understand")
            val conn = url.openConnection() as HttpURLConnection
            conn.requestMethod = "POST"
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            val json = JSONObject().apply {
                put("text", text)
                put("device_id", deviceId)
            }
            conn.outputStream.use { it.write(json.toString().toByteArray()) }
            val response = conn.inputStream.bufferedReader().readText()
            val jsonResp = JSONObject(response)
            UnderstandResult(
                intent = jsonResp.optString("intent", "unknown"),
                contact = jsonResp.optString("contact", ""),
                message = jsonResp.optString("message", ""),
                language = jsonResp.optString("language", "en"),
                destination = jsonResp.optString("destination", ""),
                rideType = jsonResp.optString("ride_type", ""),
                success = jsonResp.optBoolean("success", false)
            )
        } catch (e: Exception) {
            """Understand error: ${e.message}"""
            UnderstandResult("unknown", "", "", "en", "", "", false)
        }
    }

    /** Call /answer endpoint for Level 1 questions. */
    fun answer(question: String, language: String): String {
        return try {
            val url = URL("$baseUrl/answer")
            val conn = url.openConnection() as HttpURLConnection
            conn.requestMethod = "POST"
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            val json = JSONObject().apply {
                put("question", question)
                put("language", language)
                put("device_id", deviceId)
            }
            conn.outputStream.use { it.write(json.toString().toByteArray()) }
            conn.inputStream.bufferedReader().readText()
        } catch (e: Exception) {
            """Answer error: ${e.message}"""
            ""
        }
    }
}