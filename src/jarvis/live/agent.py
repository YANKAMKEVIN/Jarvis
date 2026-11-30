from jarvis.live.config import (
    LiveConfig,
    debug_live,
    get_live_config,
)
from jarvis.live.confirmation import note_user_turn_from_text
from jarvis.live.factory import create_assistant_class, create_realtime_model
from jarvis.live.logging import install_livekit_pii_log_filter
from jarvis.live.prompts import LIVE_SESSION_GREETING

LIVEKIT_RECORDING_OPTIONS = {
    "redaction": True,
}


def build_live_server(config: LiveConfig | None = None):
    install_livekit_pii_log_filter()

    try:
        from livekit.agents import (
            Agent,
            AgentServer,
            AgentSession,
            JobContext,
        )
        from livekit.plugins import google
    except ImportError as error:
        raise RuntimeError(
            "Le POC LiveKit/Gemini Live nécessite les dépendances "
            "LiveKit. Installe-les avec : "
            "python -m pip install -r requirements-live.txt"
        ) from error

    config = config or get_live_config()
    assistant_class = create_assistant_class(Agent)
    server = AgentServer()

    @server.rtc_session(agent_name=config.agent_name)
    async def jarvis_live_agent(ctx: JobContext):
        debug_live(
            "session_starting",
            agent_name=config.agent_name,
            model=config.model,
        )
        session = AgentSession(
            llm=create_realtime_model(google, config),
        )

        assistant = assistant_class()
        # confirm_action only runs an action once the user has spoken (or
        # typed in the room) after its preparation.
        session.on(
            "user_input_transcribed",
            lambda event: note_user_turn_from_text(
                assistant.registry, getattr(event, "transcript", "")
            ),
        )
        session.on(
            "conversation_item_added",
            lambda event: (
                getattr(event.item, "role", None) == "user"
                and note_user_turn_from_text(
                    assistant.registry, getattr(event.item, "text_content", "")
                )
            ),
        )

        await session.start(
            agent=assistant,
            room=ctx.room,
            record=LIVEKIT_RECORDING_OPTIONS,
        )
        debug_live("session_started", agent_name=config.agent_name)

        await session.generate_reply(
            instructions=LIVE_SESSION_GREETING,
        )
        debug_live("initial_reply_requested", agent_name=config.agent_name)

    return server


def main() -> None:
    try:
        from livekit.agents import cli
    except ImportError as error:
        raise RuntimeError(
            "Le POC LiveKit/Gemini Live nécessite les dépendances "
            "LiveKit. Installe-les avec : "
            "python -m pip install -r requirements-live.txt"
        ) from error

    config = get_live_config()
    debug_live(
        "server_boot",
        agent_name=config.agent_name,
        model=config.model,
    )
    cli.run_app(server)


server = build_live_server()


if __name__ == "__main__":
    main()
