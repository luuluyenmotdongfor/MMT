"""WebSocket invalidation channel; durable state remains in SQLite/HTTP."""

import asyncio
import json
import time
from starlette.websockets import WebSocketDisconnect


class PushHub:
    def __init__(self):
        self.loop = asyncio.get_running_loop()
        self.events = {}
        self.urgent_queue = {}

    def subscribe(self, device_id):
        group = self.events.setdefault(device_id, set())
        if len(group) >= 2:
            return None
        event = asyncio.Event()
        group.add(event)
        return event

    def remove(self, device_id, event):
        group = self.events.get(device_id, set())
        group.discard(event)
        if not group:
            self.events.pop(device_id, None)

    def notify(self):
        for group in list(self.events.values()):
            for event in list(group):
                event.set()

    def urgent(self, device_id, item):
        if not self.events.get(device_id):
            return False
        self.urgent_queue.setdefault(device_id, []).append(item)
        self.loop.call_soon_threadsafe(self.notify)
        return True

    def take_urgent(self, device_id):
        return self.urgent_queue.pop(device_id, [])


async def serve(websocket, device_id, hub, authorized=lambda: True, on_ack=None):
    event = hub.subscribe(device_id)
    if event is None:
        await websocket.close(code=1008)
        return
    try:
        await websocket.accept()
        await websocket.send_json({"type": "sync"})
        last_keepalive = time.monotonic()
        while True:
            if not authorized():
                await websocket.close(code=1008)
                return
            received = asyncio.create_task(websocket.receive())
            changed = asyncio.create_task(event.wait())
            try:
                done, _ = await asyncio.wait(
                    [received, changed], timeout=1, return_when=asyncio.FIRST_COMPLETED
                )
                if received in done:
                    message = received.result()
                    if message["type"] == "websocket.disconnect":
                        return
                    if len(message.get("text") or message.get("bytes") or b"") > 128:
                        await websocket.close(code=1009)
                        return
                    if message.get('text') and on_ack:
                        try:
                            data=json.loads(message['text'])
                            if data.get('type') == 'ack' and isinstance(data.get('id'),str) and type(data.get('ok')) is bool:
                                on_ack(data['id'],data['ok'])
                        except (ValueError,TypeError):
                            pass
                if changed in done:
                    event.clear()
                    for item in hub.take_urgent(device_id):
                        await websocket.send_json({'type':'urgent', **item})
                    await websocket.send_json({"type": "sync"})
                elif not done and time.monotonic() - last_keepalive >= 20:
                    await websocket.send_json({"type": "keepalive"})
                    last_keepalive = time.monotonic()
            finally:
                for task in (received, changed):
                    if not task.done():
                        task.cancel()
                await asyncio.gather(received, changed, return_exceptions=True)
    except (OSError, RuntimeError, WebSocketDisconnect):
        pass
    finally:
        hub.remove(device_id, event)
