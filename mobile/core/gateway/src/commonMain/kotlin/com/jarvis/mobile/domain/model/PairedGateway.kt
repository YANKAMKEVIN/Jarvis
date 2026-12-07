package com.jarvis.mobile.domain.model

/** The Mac this phone is paired with, and the secret that proves it. */
data class PairedGateway(
    val name: String,
    val hosts: List<String>,
    val port: Int,
    val fingerprint: String,
    val token: String,
)
