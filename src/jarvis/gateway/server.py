"""HTTP and WebSocket surface of the gateway (aiohttp, protocol version 1).

Every route except /v1/hello and /v1/pair requires a paired device's bearer
token. Bodies are small JSON objects; nothing a phone sends is logged.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from aiohttp import WSMsgType, web

from jarvis.gateway.devices import Device, DeviceLimitReached, DeviceStore
from jarvis.gateway.events import Event
from jarvis.gateway.network import AddressBook
from jarvis.gateway.pairing import PairingCodes
from jarvis.gateway.protocol import PROTOCOL_VERSION
from jarvis.gateway.ratelimit import FailureLimiter
from jarvis.gateway.service import GatewayError, GatewayService

MAX_BODY_BYTES = 16 * 1024
WS_HEARTBEAT_SECONDS = 30.0
PUBLIC_PATHS = frozenset({"/v1/hello", "/v1/pair"})

SERVICE = web.AppKey("service", GatewayService)
DEVICES = web.AppKey("devices", DeviceStore)
PAIRING = web.AppKey("pairing", PairingCodes)
LIMITER = web.AppKey("limiter", FailureLimiter)
SERVER_NAME = web.AppKey("server_name", str)
ADDRESSES = web.AppKey("addresses", AddressBook)
DEVICE = web.RequestKey("device", Device)

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def error_response(code: str, message: str, status: int) -> web.Response:
    return web.json_response({"error": {"code": code, "message": message}}, status=status)


def client_key(request: web.Request) -> str:
    return request.remote or "unknown"


def bearer_token(request: web.Request) -> str | None:
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def current_device(request: web.Request) -> Device:
    return request[DEVICE]


async def read_object(request: web.Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise GatewayError("invalid_json", "Corps de requete invalide.") from error
    if not isinstance(body, dict):
        raise GatewayError("invalid_json", "Corps de requete invalide.")
    return body


@web.middleware
async def guard(request: web.Request, handler: Handler) -> web.StreamResponse:
    """Authentication, attempt limiting and uniform JSON errors."""
    limiter = request.app[LIMITER]
    key = client_key(request)
    if limiter.blocked(key):
        return error_response("too_many_attempts", "Trop de tentatives, reessayez.", 429)
    if request.path not in PUBLIC_PATHS:
        device = request.app[DEVICES].authenticate(bearer_token(request))
        if device is None:
            limiter.record_failure(key)
            return error_response("unauthorized", "Appareil non appaire.", 401)
        request[DEVICE] = device
    try:
        return await handler(request)
    except GatewayError as error:
        return error_response(error.code, error.message, error.status)
    except web.HTTPException as error:
        return error_response("http_error", error.reason or "Erreur.", error.status)


async def hello(request: web.Request) -> web.Response:
    payload: dict[str, Any] = {"protocol": PROTOCOL_VERSION, "name": request.app[SERVER_NAME]}
    # Only a paired phone learns where else to find the Mac; a stranger gets nothing more.
    if request.app[DEVICES].authenticate(bearer_token(request)) is not None:
        payload["hosts"] = await request.app[ADDRESSES].current()
    return web.json_response(payload)


async def pair(request: web.Request) -> web.Response:
    body = await read_object(request)
    if not request.app[PAIRING].redeem(body.get("code")):
        request.app[LIMITER].record_failure(client_key(request))
        raise GatewayError("invalid_code", "Code d'appairage invalide ou expire.", 403)
    try:
        device, token = request.app[DEVICES].add(body.get("device_name"))
    except DeviceLimitReached as error:
        raise GatewayError(
            "too_many_devices", "Trop d'appareils appaires : revoquez-en un.", 409
        ) from error
    return web.json_response(
        {
            "token": token,
            "device": device.to_public(),
            "protocol": PROTOCOL_VERSION,
            "name": request.app[SERVER_NAME],
        }
    )


async def unpair(request: web.Request) -> web.Response:
    request.app[DEVICES].revoke(current_device(request).id)
    return web.json_response({"ok": True})


async def status(request: web.Request) -> web.Response:
    payload = request.app[SERVICE].status()
    payload.update(protocol=PROTOCOL_VERSION, name=request.app[SERVER_NAME])
    return web.json_response(payload)


async def list_exchanges(request: web.Request) -> web.Response:
    service = request.app[SERVICE]
    return web.json_response(
        {
            "exchanges": [item.to_wire() for item in service.exchanges()],
            "last_seq": service.events.last_seq,
        }
    )


async def create_exchange(request: web.Request) -> web.Response:
    body = await read_object(request)
    exchange = request.app[SERVICE].send(current_device(request).id, body.get("text"))
    return web.json_response(exchange.to_wire(), status=201)


async def get_exchange(request: web.Request) -> web.Response:
    return web.json_response(request.app[SERVICE].exchange(request.match_info["id"]).to_wire())


async def cancel_exchange(request: web.Request) -> web.Response:
    return web.json_response(request.app[SERVICE].cancel(request.match_info["id"]).to_wire())


async def confirm_exchange(request: web.Request) -> web.Response:
    exchange = await request.app[SERVICE].decide(request.match_info["id"], confirm=True)
    return web.json_response(exchange.to_wire())


async def reject_exchange(request: web.Request) -> web.Response:
    exchange = await request.app[SERVICE].decide(request.match_info["id"], confirm=False)
    return web.json_response(exchange.to_wire())


async def answer_exchange(request: web.Request) -> web.Response:
    body = await read_object(request)
    exchange = request.app[SERVICE].answer(
        current_device(request).id, request.match_info["id"], body.get("text")
    )
    return web.json_response(exchange.to_wire(), status=201)


def parse_since(request: web.Request) -> int:
    try:
        return max(0, int(request.query.get("since", "0")))
    except ValueError as error:
        raise GatewayError("invalid_since", "Parametre since invalide.") from error


async def events(request: web.Request) -> web.StreamResponse:
    """Stream events after `since`; tells the phone to resync if it lagged."""
    log = request.app[SERVICE].events
    since = parse_since(request)
    socket = web.WebSocketResponse(heartbeat=WS_HEARTBEAT_SECONDS)
    await socket.prepare(request)
    queue = log.subscribe()
    try:
        if log.truncated_before(since) or since > log.last_seq:
            await socket.send_json({"type": "resync", "last_seq": log.last_seq})
            since = log.last_seq
        for event in log.since(since):
            await socket.send_json(event.to_wire())
            since = event.seq
        await _pump(socket, queue, since)
    finally:
        log.unsubscribe(queue)
        await socket.close()
    return socket


async def _pump(
    socket: web.WebSocketResponse, queue: asyncio.Queue[Event | None], since: int
) -> None:
    reader = asyncio.ensure_future(_until_closed(socket))
    try:
        while True:
            getter = asyncio.ensure_future(queue.get())
            done, _ = await asyncio.wait({reader, getter}, return_when=asyncio.FIRST_COMPLETED)
            if getter not in done:
                getter.cancel()
                return
            event = getter.result()
            if event is None:
                return
            if event.seq > since:  # already sent from the backlog otherwise
                await socket.send_json(event.to_wire())
    finally:
        reader.cancel()


async def _until_closed(socket: web.WebSocketResponse) -> None:
    async for message in socket:
        if message.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
            return


def create_app(
    service: GatewayService,
    devices: DeviceStore,
    pairing: PairingCodes,
    server_name: str = "Jarvis",
    limiter: FailureLimiter | None = None,
    addresses: AddressBook | None = None,
) -> web.Application:
    app = web.Application(middlewares=[guard], client_max_size=MAX_BODY_BYTES)
    app[SERVICE] = service
    app[DEVICES] = devices
    app[PAIRING] = pairing
    app[LIMITER] = limiter if limiter is not None else FailureLimiter()
    app[SERVER_NAME] = server_name
    app[ADDRESSES] = addresses if addresses is not None else AddressBook(lookup=list)
    app.add_routes(
        [
            web.get("/v1/hello", hello),
            web.post("/v1/pair", pair),
            web.delete("/v1/device", unpair),
            web.get("/v1/status", status),
            web.get("/v1/exchanges", list_exchanges),
            web.post("/v1/exchanges", create_exchange),
            web.get("/v1/exchanges/{id}", get_exchange),
            web.post("/v1/exchanges/{id}/cancel", cancel_exchange),
            web.post("/v1/exchanges/{id}/confirm", confirm_exchange),
            web.post("/v1/exchanges/{id}/reject", reject_exchange),
            web.post("/v1/exchanges/{id}/answer", answer_exchange),
            web.get("/v1/events", events),
        ]
    )
    return app
