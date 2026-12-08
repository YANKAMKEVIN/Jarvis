package com.jarvis.mobile.domain.repository

import com.jarvis.mobile.domain.model.AppResult
import com.jarvis.mobile.domain.model.PairedGateway
import com.jarvis.mobile.domain.model.PairingLink
import kotlinx.coroutines.flow.StateFlow

interface PairingRepository {
    /** The paired Mac, or null. Meaningful once [load] has returned. */
    val gateway: StateFlow<PairedGateway?>

    /** Reads the stored pairing, once at start-up. */
    suspend fun load(): PairedGateway?

    suspend fun pair(link: PairingLink, deviceName: String): AppResult<PairedGateway>

    /** Keeps the Mac's current addresses after it announced new ones; ignored when not paired. */
    suspend fun updateHosts(hosts: List<String>)

    /** Forgets the Mac on this phone, and tells the Mac when it can be reached. */
    suspend fun unpair()
}
