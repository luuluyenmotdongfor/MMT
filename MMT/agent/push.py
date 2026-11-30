"""Reconnectable WebSocket wakeup; HTTP heartbeat is the reliable fallback."""

import asyncio
import json
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException
from agent.tls import pinned_websocket_connection


async def watch(agent, wake):
    delay = 1
    while True:
        if getattr(agent, 'gate', None) and not agent.gate.ready():
            await asyncio.sleep(1)
            continue
        try:
            identity = await asyncio.to_thread(agent.access_identity)
        except Exception:
            await asyncio.sleep(5)
            continue
        if not identity.get("device_id"):
            await asyncio.sleep(1)
            continue
        uri = (
            agent.server_url.replace("https://", "wss://", 1).replace(
                "http://", "ws://", 1
            )
            + "/ws/agent"
        )
        options = ({"ssl": agent.ssl_context,
                    "create_connection": pinned_websocket_connection(agent.cert_pin)}
                   if uri.startswith("wss:") else {})
        try:
            async with connect(
                uri,
                additional_headers={
                    "Authorization": "Bearer " + identity["access_token"]
                },
                proxy=None,
                open_timeout=3,
                close_timeout=1,
                max_size=4096,
                ping_interval=20,
                ping_timeout=20,
                **options,
            ) as websocket:
                agent.transport = "websocket"
                delay = 1
                async for raw in websocket:
                    message = json.loads(raw)
                    if message.get("type") == "sync":
                        wake.set()
        except (OSError, WebSocketException, ValueError, TimeoutError):
            pass
        finally:
            agent.transport = "heartbeat"
        await asyncio.sleep(delay)
        delay = min(30, delay * 2)
