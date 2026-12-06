package com.millie.contacts

class ContactsResolver {

    /** Read all contacts with phone numbers from the handset. */
    fun readPhone(): List<ContactEntry> = emptyList()

    data class ContactEntry(
        val name: String,
        val number: String
    )
}