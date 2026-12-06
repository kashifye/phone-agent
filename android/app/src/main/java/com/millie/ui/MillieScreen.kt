package com.millie.ui

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.interaction.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.millie.contacts.ContactsResolver
import com.millie.intent.IntentParser
import com.millie.server.ServerClient

enum class AppLanguage {
    ENGLISH, HINGLISH, HINDI
}

@Composable
fun MillieScreen() {
    var language by remember { mutableStateOf(AppLanguage.ENGLISH) }
    var firstLaunch by remember { mutableStateOf(true) }
    var inputText by remember { mutableStateOf("") }
    var showingConfirmation by remember { mutableStateOf(false) }
    var confirmedContact by remember { mutableStateOf("") }
    var confirmedMessage by remember { mutableStateOf("") }
    var messages by remember { mutableStateOf<List<String>>(emptyList()) }

    if (firstLaunch) {
        LanguagePicker(onSelect = { language = it; firstLaunch = false })
        return
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(16.dp)
    ) {
        Text(
            text = "MILLie",
            style = MaterialTheme.typography.headlineSmall,
            modifier = Modifier.fillMaxWidth(),
            color = MaterialTheme.colorScheme.primary
        )

        Divider(modifier = Modifier.fillMaxWidth())

        Spacer(modifier = Modifier.height(8.dp))

        if (messages.isNotEmpty()) {
            Column(
                verticalArrangement = Arrangement.spacedBy(4.dp)
            ) {
                messages.forEach { msg ->
                    ChatBubble(msg)
                }
            }
        }

        Spacer(modifier = Modifier.weight(1f))

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { inputText = it },
                modifier = Modifier.weight(1f),
                placeholder = { Text("Type command...") },
                singleLine = true
            )

            Spacer(modifier = Modifier.width(8.dp))

            Button(
                onClick = {
                    if (inputText.isNotBlank()) {
                        messages = messages + "You: $inputText"
                        val parsed = IntentParser(resolver = ContactsResolver(), server = ServerClient()).parse(inputText)
                        messages = messages + "MILLie: ${parsed.intent}"
                        when (parsed.intent) {
                            "whatsapp_message" -> {
                                showingConfirmation = true
                                confirmedContact = parsed.contact
                                confirmedMessage = parsed.message
                            }
                            "ride_request" -> {
                                messages = messages + "MILLie: Ride request to ${parsed.destination}"
                            }
                            else -> {
                                messages = messages + "MILLie: I didn't understand that."
                            }
                        }
                        inputText = ""
                    }
                },
                enabled = inputText.isNotBlank()
            ) {
                Text("Send")
            }
        }

        if (showingConfirmation) {
            ConfirmationCard(
                confirmedContact = confirmedContact,
                confirmedMessage = confirmedMessage,
                onConfirm = {
                    showingConfirmation = false
                    messages = messages + "MILLie: Sending to $confirmedContact..."
                },
                onCancel = {
                    showingConfirmation = false
                    messages = messages + "MILLie: Cancelled"
                }
            )
        }
    }
}

@Composable
fun LanguagePicker(onSelect: (AppLanguage) -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(32.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(
            text = "Choose your language",
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.primary
        )

        Spacer(modifier = Modifier.height(32.dp))

        Button(
            onClick = { onSelect(AppLanguage.ENGLISH) },
            modifier = Modifier.fillMaxWidth(0.6f)
        ) {
            Text("English")
        }

        Spacer(modifier = Modifier.height(16.dp))

        Button(
            onClick = { onSelect(AppLanguage.HINGLISH) },
            modifier = Modifier.fillMaxWidth(0.6f)
        ) {
            Text("Hinglish")
        }

        Spacer(modifier = Modifier.height(16.dp))

        Button(
            onClick = { onSelect(AppLanguage.HINDI) },
            modifier = Modifier.fillMaxWidth(0.6f)
        ) {
            Text("हिंदी")
        }
    }
}

@Composable
fun ChatBubble(text: String) {
    val isUser = text.startsWith("You:")
    val backgroundColor = if (isUser) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant
    val textColor = if (isUser) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant

    Card(
        modifier = Modifier.fillMaxWidth().padding(4.dp),
        colors = CardDefaults.cardColors(containerColor = backgroundColor)
    ) {
        Text(
            text = text,
            style = MaterialTheme.typography.bodyMedium,
            modifier = Modifier.padding(8.dp),
            color = textColor
        )
    }
}

@Composable
fun ConfirmationCard(
    confirmedContact: String,
    confirmedMessage: String,
    onConfirm: () -> Unit,
    onCancel: () -> Unit
) {
    Card(
        modifier = Modifier.fillMaxWidth().padding(16.dp),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceVariant
        )
    ) {
        Column(
            modifier = Modifier.padding(24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            Text(
                text = "Confirm",
                style = MaterialTheme.typography.titleMedium,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                modifier = Modifier.fillMaxWidth()
            )
            Text(
                text = "Send \"$confirmedMessage\" to $confirmedContact?",
                style = MaterialTheme.typography.bodyMedium,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center,
                modifier = Modifier.fillMaxWidth()
            )
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.Center
            ) {
                Button(onClick = onConfirm) {
                    Text("Yes")
                }
                Spacer(modifier = Modifier.width(24.dp))
                Button(onClick = onCancel) {
                    Text("Cancel")
                }
            }
        }
    }
}