package com.jarvis.mobile.di

import com.jarvis.mobile.data.local.GatewayStore
import com.jarvis.mobile.data.remote.GatewayApi
import com.jarvis.mobile.data.remote.KtorGatewayApi
import com.jarvis.mobile.data.remote.PinnedClientFactory
import com.jarvis.mobile.data.remote.platformPinnedClientFactory
import com.jarvis.mobile.data.repository.ConversationRepositoryImpl
import com.jarvis.mobile.data.repository.EndpointProber
import com.jarvis.mobile.data.repository.GatewaySession
import com.jarvis.mobile.data.repository.PairingRepositoryImpl
import com.jarvis.mobile.domain.repository.ConversationRepository
import com.jarvis.mobile.domain.repository.PairingRepository
import com.jarvis.mobile.domain.usecase.AnswerQuestionUseCase
import com.jarvis.mobile.domain.usecase.CancelRequestUseCase
import com.jarvis.mobile.domain.usecase.ConfirmActionUseCase
import com.jarvis.mobile.domain.usecase.LoadPairedGatewayUseCase
import com.jarvis.mobile.domain.usecase.ObserveConnectionUseCase
import com.jarvis.mobile.domain.usecase.ObserveExchangesUseCase
import com.jarvis.mobile.domain.usecase.ObservePairedGatewayUseCase
import com.jarvis.mobile.domain.usecase.PairDeviceUseCase
import com.jarvis.mobile.domain.usecase.ParsePairingLinkUseCase
import com.jarvis.mobile.domain.usecase.RejectActionUseCase
import com.jarvis.mobile.domain.usecase.SendRequestUseCase
import com.jarvis.mobile.domain.usecase.SyncConversationUseCase
import com.jarvis.mobile.domain.usecase.UnpairUseCase
import com.jarvis.mobile.platform.IncomingLinks
import com.jarvis.mobile.platform.platformModule
import com.jarvis.mobile.presentation.app.AppViewModel
import com.jarvis.mobile.presentation.conversation.ConversationUseCases
import com.jarvis.mobile.presentation.conversation.ConversationViewModel
import com.jarvis.mobile.presentation.pairing.PairingViewModel
import org.koin.core.context.startKoin
import org.koin.core.module.dsl.factoryOf
import org.koin.core.module.dsl.viewModel
import org.koin.core.module.dsl.viewModelOf
import org.koin.dsl.KoinAppDeclaration
import org.koin.dsl.module

private val dataModule = module {
    single<PinnedClientFactory> { platformPinnedClientFactory() }
    single<GatewayApi> { KtorGatewayApi(get()) }
    single { GatewayStore(get()) }
    single { EndpointProber(get()) }
    single<PairingRepository> { PairingRepositoryImpl(get(), get(), get()) }
    single {
        val pairing = get<PairingRepository>()
        GatewaySession(get(), pairing::updateHosts) { pairing.gateway.value }
    }
    single<ConversationRepository> { ConversationRepositoryImpl(get(), get()) }
}

/**
 * Everything above the repositories. Also loaded by the UI tests over fake repositories, so a use
 * case or a ViewModel added here cannot be forgotten in the test graph.
 */
internal val appModule = module {
    factoryOf(::ParsePairingLinkUseCase)
    factoryOf(::PairDeviceUseCase)
    factoryOf(::LoadPairedGatewayUseCase)
    factoryOf(::ObservePairedGatewayUseCase)
    factoryOf(::UnpairUseCase)
    factoryOf(::ObserveExchangesUseCase)
    factoryOf(::ObserveConnectionUseCase)
    factoryOf(::SyncConversationUseCase)
    factoryOf(::SendRequestUseCase)
    factoryOf(::AnswerQuestionUseCase)
    factoryOf(::ConfirmActionUseCase)
    factoryOf(::RejectActionUseCase)
    factoryOf(::CancelRequestUseCase)
    factoryOf(::ConversationUseCases)
    single { IncomingLinks() }
    viewModelOf(::AppViewModel)
    viewModelOf(::PairingViewModel)
    viewModel { ConversationViewModel(get()) }
}

/** Called once by each host app at startup. */
fun initKoin(platform: KoinAppDeclaration = {}) {
    startKoin {
        platform()
        modules(dataModule, platformModule, appModule)
    }
}
