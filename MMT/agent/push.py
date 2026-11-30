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
        was_connected = False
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
                was_connected = True
                agent.transport = "websocket"
                delay = 1
                async for raw in websocket:
                    message = json.loads(raw)
                    if message.get("type") == "sync":
                        wake.set()
                    elif message.get('type') == 'urgent':
                        action = message.get('action')
                        ok = False
                        if action == 'lock' and agent.enforcer:
                            ok = await asyncio.to_thread(agent.enforcer.urgent, message)
                        elif action in ('unlock','add_time') and (not agent.gate or agent.gate.ready()):
                            try:
                                await asyncio.wait_for(asyncio.to_thread(agent.sync), timeout=4)
                                ok = not bool(agent.error)
                            except (TimeoutError, OSError):
                                pass
                        await websocket.send(json.dumps({'type':'ack','id':message.get('id'),'ok':ok}))
        except (OSError, WebSocketException, ValueError, TimeoutError):
            pass
        finally:
            agent.transport = "heartbeat"
            if was_connected:
                wake.set()  # One immediate HTTP check on lost push transport.
        await asyncio.sleep(delay)
        delay = min(30, delay * 2)
