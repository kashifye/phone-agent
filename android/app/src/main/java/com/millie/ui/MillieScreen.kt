package com.millie.ui

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.util.Log
import androidx.annotation.RequiresApi
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowForward
import androidx.compose.ui.text.style.TextAlign
import com.millie.contacts.ContactsResolver
import com.millie.server.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class AppLanguage {
    ENGLISH, HINGLISH, HINDI
}

val ACCENT_COLOR = Color(0xFFB886CB)
val ACCENT_GLOW_COLOR = Color(0xFFD6BCFF)
val PANEL_HEIGHT_RATIO = 0.6f
val CORNER_RADIUS = 28.dp

@Composable
fun MillieScreen() {
    val context = LocalContext.current
    var language by remember { mutableStateOf(AppLanguage.ENGLISH) }
    var firstLaunch by remember { mutableStateOf(true) }
    var inputText by remember { mutableStateOf("") }
    var showingConfirmation by remember { mutableStateOf(false) }
    var confirmedContact by remember { mutableStateOf("") }
    var confirmedMessage by remember { mutableStateOf("") }
    var messages by remember { mutableStateOf<List<String>>(emptyList()) }
    var isLoading by remember { mutableStateOf(false) }
    var loadingStatus by remember { mutableStateOf("") }
    var showThinking by remember { mutableStateOf(false) }

    val coroutineScope = rememberCoroutineScope()

    if (firstLaunch) {
        LanguagePicker(onSelect = { language = it; firstLaunch = false })
        return
    }

    val handleSendClicked = {
        if (inputText.isNotBlank() && !isLoading) {
            isLoading = true
            showThinking = true
            loadingStatus = when (language) {
                AppLanguage.ENGLISH -> "Finding contact..."
                AppLanguage.HINGLISH -> "Contact dhundh raha hoon..."
                AppLanguage.HINDI -> "संपर्क खोज रही हूं..."
            }

            coroutineScope.launch {
                try {
                    val result = withContext(Dispatchers.IO) {
                        understand(inputText)
                    }

                    when (result.intent) {
                        "whatsapp_message" -> {
                            showingConfirmation = true
                            confirmedContact = result.contact
                            confirmedMessage = result.message
                            loadingStatus = when (language) {
                                AppLanguage.ENGLISH -> "Opening WhatsApp..."
                                AppLanguage.HINGLISH -> "WhatsApp khol raha hoon..."
                                AppLanguage.HINDI -> "WhatsApp खोल रही हूं..."
                            }
                            showThinking = false
                        }
                        "call" -> {
                            showingConfirmation = true
                            confirmedContact = result.contact
                            confirmedMessage = ""
                            loadingStatus = when (language) {
                                AppLanguage.ENGLISH -> "Opening phone..."
                                AppLanguage.HINGLISH -> "Phone khol raha hoon..."
                                AppLanguage.HINDI -> "Phone khol rahi hoon..."
                            }
                            showThinking = false
                        }
                        "timer" -> {
                            messages = messages + "MILLie: Setting timer for ${result.message}"
                            isLoading = false
                            showThinking = false
                        }
                        "alarm" -> {
                            messages = messages + "MILLie: Setting alarm for ${result.message}"
                            isLoading = false
                            showThinking = false
                        }
                        "maps" -> {
                            if (result.destination?.isNotBlank() == true) {
                                val mapIntent = Intent(Intent.ACTION_VIEW).apply {
                                    data = Uri.parse("geo:0,0?q=${result.destination}")
                                }
                                context.startActivity(mapIntent)
                            }
                            messages = messages + "MILLie: Opening Maps to ${result.destination}"
                            isLoading = false
                            showThinking = false
                        }
                        "upi" -> {
                            openWhatsApp(result.message, context)
                            messages = messages + "MILLie: Opening UPI payment"
                            isLoading = false
                            showThinking = false
                        }
                        "ride_request" -> {
                            messages = messages + "MILLie: Ride request to ${result.destination} (${result.rideType})"
                            isLoading = false
                            showThinking = false
                        }
                        "answer.question" -> {
                            showThinking = true
                            loadingStatus = when (language) {
                                AppLanguage.ENGLISH -> "Thinking..."
                                AppLanguage.HINGLISH -> "Soch raha hoon..."
                                AppLanguage.HINDI -> "सोच रही हूं..."
                            }
                            coroutineScope.launch {
                                try {
                                    val answer = withContext(Dispatchers.IO) {
                                        answer(result.message, result.language)
                                    }
                                    messages = messages + "MILLie: $answer"
                                } catch (e: Exception) {
                                    messages = messages + "MILLie: Error getting answer"
                                } finally {
                                    isLoading = false
                                    showThinking = false
                                    loadingStatus = ""
                                }
                            }
                        }
                        else -> {
                            messages = messages + "MILLie: I didn't understand that."
                            isLoading = false
                            showThinking = false
                        }
                    }
                } catch (e: Exception) {
                    Log.e("MillieScreen", "Error in handleSendClicked", e)
                    messages = messages + "MILLie: Error: ${e.message}"
                    isLoading = false
                    showThinking = false
                    loadingStatus = ""
                }
            }
        }
    }

    val handleConfirmClicked = {
        showingConfirmation = false
        if (confirmedContact.isNotBlank() && confirmedMessage.isNotBlank()) {
            isLoading = true
            loadingStatus = when (language) {
                AppLanguage.ENGLISH -> "Sending to ${confirmedContact}..."
                AppLanguage.HINGLISH -> "${confirmedMessage} ko ${confirmedContact} bhej raha hoon..."
                AppLanguage.HINDI -> "${confirmedMessage} को ${confirmedContact} बेज रही हूं..."
            }

            coroutineScope.launch {
                try {
                    openWhatsApp(confirmedMessage, context)
                    confirmedContact = ""
                    confirmedMessage = ""
                    isLoading = false
                    loadingStatus = ""
                    showThinking = false
                } catch (e: Exception) {
                    Log.e("MillieScreen", "Error opening WhatsApp", e)
                    confirmedContact = ""
                    confirmedMessage = ""
                    isLoading = false
                    loadingStatus = ""
                    showThinking = false
                }
            }
        }
    }

    val handleCancelClicked = {
        showingConfirmation = false
        messages = messages + "MILLie: Cancelled"
        isLoading = false
        loadingStatus = ""
        showThinking = false
    }

    // --- Glass panel: bottom sheet, 60% height, rounded top corners ---
    // Dark see-through tint (75% black) as fallback for blur
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0x44FFFFFF))
            .fillMaxHeight(PANEL_HEIGHT_RATIO)
            .clip(RoundedCornerShape(CORNER_RADIUS, CORNER_RADIUS))
    ) {
        // --- Confirmation card ---
        if (showingConfirmation) {
            ConfirmationCard(
                confirmedContact = confirmedContact,
                confirmedMessage = confirmedMessage,
                onConfirm = handleConfirmClicked,
                onCancel = handleCancelClicked
            )
        }

        // --- Message display area ---
        if (messages.isNotEmpty()) {
            Column(
                modifier = Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.SpaceBetween,
                horizontalAlignment = Alignment.Start
            ) {
                messages.forEach { msg ->
                    ChatBubble(text = msg, isUser = msg.startsWith("You:"))
                }
            }
        }

        // --- Thinking animation while loading ---
        if (isLoading && showThinking) {
            ThinkingAnimation(loadingStatus)
        }

        // --- Input row at bottom ---
        if (!showingConfirmation) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp, bottom = 16.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                // Text box with glass look
                OutlinedTextField(
                    value = inputText,
                    onValueChange = { newValue -> inputText = newValue },
                    modifier = Modifier
                        .weight(1f)
                        .padding(end = 8.dp),
                        placeholder = { Text("Type command...", color = Color(0x88FFFFFF)) },
                        singleLine = true,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedTextColor = Color(0xFFFFFFFF),
                            unfocusedTextColor = Color(0xFFFFFFFF),
                            focusedContainerColor = Color(0x44FFFFFF),
                            unfocusedContainerColor = Color(0x44FFFFFF),
                            focusedBorderColor = Color(0x88FFFFFF),
                            unfocusedBorderColor = Color(0x44FFFFFF)
                        )
                    )

                // Send button
                Button(
                    onClick = handleSendClicked,
                    modifier = Modifier.size(48.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (inputText.isNotBlank() && !isLoading) {
                            ACCENT_COLOR
                        } else {
                            Color(0x44FFFFFF)
                        }
                    )
                ) {
                    Icon(
                        imageVector = Icons.Filled.ArrowForward,
                        contentDescription = "Send",
                        tint = Color(0xFFFFFFFF)
                    )
                }
            }
        }
    }
}

// Language picker - centered modal
@Composable
fun LanguagePicker(onSelect: (AppLanguage) -> Unit) {
    val context = LocalContext.current
    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0x88000000))
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .height(280.dp)
                .align(Alignment.Center)
                .clip(RoundedCornerShape(32.dp))
                .background(Color(0x44FFFFFF))
                .padding(horizontal = 32.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text(
                text = "Choose your language",
                style = MaterialTheme.typography.headlineMedium,
                color = Color(0xFFFFFFFF)
            )

            Spacer(modifier = Modifier.height(32.dp))

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.Center
            ) {
                Button(
                    onClick = { onSelect(AppLanguage.ENGLISH) },
                    modifier = Modifier.weight(1f)
                ) {
                    Text("English")
                }

                Spacer(modifier = Modifier.width(16.dp))

                Button(
                    onClick = { onSelect(AppLanguage.HINGLISH) },
                    modifier = Modifier.weight(1f)
                ) {
                    Text("Hinglish")
                }

                Spacer(modifier = Modifier.width(16.dp))

                Button(
                    onClick = { onSelect(AppLanguage.HINDI) },
                    modifier = Modifier.weight(1f)
                ) {
                    Text("हिंदी")
                }
            }
        }
    }
}

// Chat bubble - right for user, left for MILLie
@Composable
fun ChatBubble(text: String, isUser: Boolean) {
    val bubbleBg = if (isUser) {
        ACCENT_COLOR.copy(alpha = 0.9f)
    } else {
        Color(0x44FFFFFF).copy(alpha = 0.6f)
    }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 4.dp, vertical = 2.dp)
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodySmall,
            color = Color(0xFFFFFFFF),
            modifier = Modifier.padding(8.dp)
        )
    }
}

// Confirmation card with localized labels - Send / Change / Cancel
@Composable
fun ConfirmationCard(
    confirmedContact: String,
    confirmedMessage: String,
    onConfirm: () -> Unit,
    onCancel: () -> Unit
) {
    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(16.dp),
        colors = CardDefaults.cardColors(
            containerColor = Color(0x44FFFFFF).copy(alpha = 0.6f)
        )
    ) {
        Column(
            modifier = Modifier.padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text(
                text = "Send '${confirmedMessage}' to ${confirmedContact}?",
                style = MaterialTheme.typography.titleMedium,
                textAlign = TextAlign.Center,
                modifier = Modifier.fillMaxWidth(),
                color = Color(0xFFFFFFFF)
            )

            Spacer(modifier = Modifier.height(24.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Button(
                    modifier = Modifier.padding(4.dp),
                    onClick = onConfirm,
                    colors = ButtonDefaults.buttonColors(containerColor = ACCENT_COLOR)
                ) {
                    Text("Send", color = Color(0xFFFFFFFF))
                }

                Spacer(modifier = Modifier.width(24.dp))

                Button(
                    modifier = Modifier.padding(4.dp),
                    onClick = onCancel,
                    colors = ButtonDefaults.buttonColors(containerColor = Color(0x88FFFFFF))
                ) {
                    Text("Cancel", color = Color(0xFFFFFFFF))
                }

                Spacer(modifier = Modifier.width(24.dp))

                Button(
                    modifier = Modifier.padding(4.dp),
                    onClick = { /* TODO: open contact picker */ },
                    colors = ButtonDefaults.buttonColors(containerColor = ACCENT_COLOR.copy(alpha = 0.7f))
                ) {
                    Text("Change", color = Color(0xFFFFFFFF))
                }
            }
        }
    }
}

// Thinking animation: glowing rotating ring/orb
@Composable
fun ThinkingAnimation(status: String) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
        modifier = Modifier.padding(vertical = 16.dp)
    ) {
        // Glowing sweep-gradient ring
        Box(
            modifier = Modifier.size(80.dp)
        ) {
            // Outer glow ring
            Box(
                modifier = Modifier.size(80.dp)
                    .background(
                        brush = Brush.sweepGradient(
                            colors = listOf(
                                ACCENT_GLOW_COLOR,
                                Color(0x00D6BCFF),
                                ACCENT_GLOW_COLOR
                            )
                        )
                    )
            )

            // Inner orb
            Box(
                modifier = Modifier.size(64.dp)
                    .background(
                        brush = Brush.radialGradient(
                            colors = listOf(
                                ACCENT_COLOR,
                                Color(0x88B886CB)
                            )
                        )
                    )
            )
        }

        Spacer(modifier = Modifier.height(12.dp))

        Text(
            text = status,
            style = MaterialTheme.typography.bodyMedium,
            color = ACCENT_COLOR
        )
    }
}

// Helper: open WhatsApp with pre-filled message
@RequiresApi(Build.VERSION_CODES.LOLLIPOP)
fun openWhatsApp(message: String, context: Context) {
    val whatsappPackage = "com.whatsapp"
    val whatsappW4bPackage = "com.whatsapp.w4b"
    val pm = context.packageManager

    if (isPackageInstalled(whatsappPackage, pm)) {
        val intent = Intent(Intent.ACTION_SEND).apply {
            putExtra(Intent.EXTRA_TEXT, message)
            setType("text/plain")
            setPackage(whatsappPackage)
        }
        context.startActivity(intent)
    } else if (isPackageInstalled(whatsappW4bPackage, pm)) {
        val intent = Intent(Intent.ACTION_SEND).apply {
            putExtra(Intent.EXTRA_TEXT, message)
            setType("text/plain")
            setPackage(whatsappW4bPackage)
        }
        context.startActivity(intent)
    } else {
        val shareIntent = Intent(Intent.ACTION_SEND).apply {
            putExtra(Intent.EXTRA_TEXT, message)
            setType("text/plain")
        }
        val resolved = pm.queryIntentActivities(shareIntent, 0)
            .any { it.activityInfo.packageName.startsWith("com.whatsapp") }
        if (resolved) {
            context.startActivity(shareIntent)
        }
    }
}

@RequiresApi(Build.VERSION_CODES.LOLLIPOP)
fun isPackageInstalled(pkg: String, pm: PackageManager): Boolean {
    try {
        pm.getPackageInfo(pkg, PackageManager.GET_ACTIVITIES)
        return true
    } catch (e: PackageManager.NameNotFoundException) {
        return false
    }
}