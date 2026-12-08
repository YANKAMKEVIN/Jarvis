package com.jarvis.mobile.data.remote

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

/** [hosts] lists the Mac's current addresses, only for a paired phone (empty otherwise). */
@Serializable
data class HelloDto(val protocol: Int, val name: String = "", val hosts: List<String> = emptyList())

@Serializable
data class PairRequestDto(val code: String, @SerialName("device_name") val deviceName: String)

@Serializable
data class PairedDto(val token: String, val name: String = "", val protocol: Int = 1)

@Serializable
data class TextRequestDto(val text: String)

@Serializable
data class ConfirmationDto(
    val tool: String = "",
    val app: String? = null,
    val recipient: String? = null,
    val text: String? = null,
)

@Serializable
data class ExchangeDto(
    val id: String,
    val seq: Long = 0,
    val text: String = "",
    @SerialName("created_at") val createdAt: Double = 0.0,
    val state: String = "",
    val reply: String? = null,
    @SerialName("step_count") val stepCount: Int = 0,
    @SerialName("current_step") val currentStep: String? = null,
    val confirmation: ConfirmationDto? = null,
    val question: String? = null,
)

@Serializable
data class ExchangeListDto(
    val exchanges: List<ExchangeDto> = emptyList(),
    @SerialName("last_seq") val lastSeq: Long = 0,
)

/** One WebSocket frame: an exchange update (seq + payload) or a resync order (last_seq). */
@Serializable
data class EventDto(
    val type: String = "",
    val seq: Long? = null,
    @SerialName("last_seq") val lastSeq: Long? = null,
    val payload: JsonObject? = null,
)

@Serializable
data class ErrorBodyDto(val error: ErrorDto? = null)

@Serializable
data class ErrorDto(val code: String = "", val message: String = "")
