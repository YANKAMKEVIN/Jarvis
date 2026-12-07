package com.jarvis.mobile.domain.model

/** What the QR code shown on the Mac carries. */
data class PairingLink(
    val hosts: List<String>,
    val port: Int,
    val fingerprint: String,
    val code: String,
    val name: String,
)
