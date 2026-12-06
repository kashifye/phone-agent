package com.millie.ui
import androidx.annotation.RequiresApi
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material3.CardDefaults

import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.util.Log
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.text.input.KeyboardType
import com.millie.contacts.ContactsResolver
import com.millie.server.*
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class AppLanguage {
    ENGLISH, HINGLISH, HINDI
}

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

    val coroutineScope = rememberCoroutineScope()

    // Language picker on first launch
    if (firstLaunch) {
        LanguagePicker(onSelect = { language = it; firstLaunch = false })
        return
    }

    // --- Handle Send clicked ---
    val handleSendClicked = {
        if (inputText.isNotBlank()) {
            isLoading = true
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
                        }
                        "ride_request" -> {
                            messages = messages + "MILLie: Ride request to ${result.destination} (${result.rideType})"
                        }
                        "answer.question" -> {
                            loadingStatus = when (language) {
                                AppLanguage.ENGLISH -> "Thinking..."
                                AppLanguage.HINGLISH -> "Soch raha hoon..."
                                AppLanguage.HINDI -> "सोच रही हूं..."
                            }
                            val answer = withContext(Dispatchers.IO) {
                                answer(result.message, result.language)
                            }
                            messages = messages + "MILLie: $answer"
                        }
                        else -> {
                            messages = messages + "MILLie: I didn't understand that."
                        }
                    }
                } catch (e: Exception) {
                    Log.e("MillieScreen", "Error in handleSendClicked", e)
                    messages = messages + "MILLie: Error: ${e.message}"
                } finally {
                    inputText = ""
                    isLoading = false
                    loadingStatus = ""
                }
            }
        }
    }

    // --- Handle Confirm clicked ---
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
                    showingConfirmation = false
                    confirmedContact = ""
                    confirmedMessage = ""
                    isLoading = false
                    loadingStatus = ""
                } catch (e: Exception) {
                    Log.e("MillieScreen", "Error opening WhatsApp", e)
                    showingConfirmation = false
                    confirmedContact = ""
                    confirmedMessage = ""
                    isLoading = false
                    loadingStatus = ""
                }
            }
        }
    }

    // --- Handle Cancel clicked ---
    val handleCancelClicked = {
        showingConfirmation = false
        messages = messages + "MILLie: Cancelled"
        isLoading = false
        loadingStatus = ""
    }

    // --- Main UI ---
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // Header with language selector
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "MILLie",
                style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.primary
            )

            Spacer(modifier = Modifier.width(8.dp))

            // Language mode buttons
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.End
            ) {
                Button(
                    onClick = { language = AppLanguage.ENGLISH },
                    enabled = language != AppLanguage.ENGLISH,
                    modifier = Modifier.padding(end = 4.dp)
                ) {
                    Text("EN")
                }
                Button(
                    onClick = { language = AppLanguage.HINGLISH },
                    enabled = language != AppLanguage.HINGLISH,
                    modifier = Modifier.padding(end = 4.dp)
                ) {
                    Text("HI")
                }
                Button(
                    onClick = { language = AppLanguage.HINDI },
                    enabled = language != AppLanguage.HINDI
                ) {
                    Text("हिंदी")
                }
            }
        }

        // Chat area
        if (messages.isNotEmpty()) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
            ) {
                messages.forEach { msg ->
                    val isUserMsg = msg.startsWith("You:")
                    val content = if (msg.startsWith("MILLie:")) {
                        msg.substring("MILLie:".length).trim()
                    } else if (msg.startsWith("MILLie ")) {
                        msg.substring("MILLie ".length).trim()
                    } else {
                        msg
                    }

                    ChatBubble(
                        text = content,
                        isUser = isUserMsg
                    )
                }
            }
        } else {
            Text(
                text = "Type a command below",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .wrapContentHeight(Alignment.CenterVertically)
            )
        }

        // Thinking indicator when loading
        if (isLoading) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center
            ) {
                CircularProgressIndicator(
                    modifier = Modifier.size(24.dp),
                    color = MaterialTheme.colorScheme.primary
                )
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = loadingStatus,
                    style = MaterialTheme.typography.bodyMedium
                )
            }
        }

        // Input row at bottom
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { newValue -> inputText = newValue },
                modifier = Modifier.weight(1f),
                placeholder = { Text("Type command...") },
                singleLine = true
            )

            Spacer(modifier = Modifier.width(8.dp))

            Button(
                onClick = handleSendClicked,
                enabled = inputText.isNotBlank() && !isLoading
            ) {
                Text("Send")
            }
        }

        // Confirmation card
        if (showingConfirmation) {
            ConfirmationCard(
                confirmedContact = confirmedContact,
                confirmedMessage = confirmedMessage,
                onConfirm = handleConfirmClicked,
                onCancel = handleCancelClicked
            )
        }
    }
}

// Language picker
@Composable
fun LanguagePicker(onSelect: (AppLanguage) -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(64.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(
            text = "Choose your language",
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.primary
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

// Chat bubble
@Composable
fun ChatBubble(text: String, isUser: Boolean) {
    val bg = if (isUser) {
        Color(0xFF1E88E5)
    } else {
        Color(0xFFFFFFFF)
    }
    val tc = if (isUser) {
        Color(0xFFFFFFFF)
    } else {
        Color(0xFF212121)
    }

    Card(
        modifier = Modifier
            .fillMaxWidth()
            .padding(4.dp)
            .clip(RoundedCornerShape(16.dp)),
        colors = CardDefaults.cardColors(containerColor = bg)
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodyMedium,
            color = tc,
            modifier = Modifier.padding(8.dp)
        )
    }
}

// Confirmation card with localized labels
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
        elevation = CardDefaults.cardElevation(defaultElevation = 8.dp),
        colors = CardDefaults.cardColors(
            containerColor = Color(0xAAFFFFFF)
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
                color = MaterialTheme.colorScheme.onSurface
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Button(
                    modifier = Modifier.padding(4.dp),
                    onClick = onConfirm
                ) {
                    Text("Send")
                }

                Spacer(modifier = Modifier.width(24.dp))

                Button(
                    modifier = Modifier.padding(4.dp),
                    onClick = onCancel
                ) {
                    Text("Cancel")
                }

                Spacer(modifier = Modifier.width(24.dp))

                Button(
                    modifier = Modifier.padding(4.dp),
                    onClick = { /* TODO: open contact picker */ }
                ) {
                    Text("Change")
                }
            }
        }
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