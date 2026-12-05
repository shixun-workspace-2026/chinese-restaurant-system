import asyncio
import json
from itertools import count
from threading import Lock

_LOCK = Lock()
_IDS = count(1)
_SUBSCRIBERS: dict[int, tuple[asyncio.AbstractEventLoop, asyncio.Queue[str], int | None]] = {}


def _push(queue: asyncio.Queue[str], payload: str) -> None:
    try:
        queue.put_nowait(payload)
    except asyncio.QueueFull:
        pass


def publish(topic: str = "sync", session_id: int | None = None) -> None:
    payload = json.dumps({"topic": topic, "session_id": session_id}, ensure_ascii=False)
    with _LOCK:
        targets = list(_SUBSCRIBERS.values())
    for loop, queue, target_sid in targets:
        if target_sid is not None and session_id is not None and target_sid != session_id:
            continue
        try:
            if not loop.is_closed():
                loop.call_soon_threadsafe(_push, queue, payload)
        except RuntimeError:
            pass


async def stream(session_id: int | None = None):
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=24)
    sub_id = next(_IDS)
    with _LOCK:
        _SUBSCRIBERS[sub_id] = (loop, queue, session_id)
    try:
        yield "retry: 3000\n\n"
        while True:
            try:
                payload = await asyncio.wait_for(queue.get(), timeout=15)
                yield f"event: sync\ndata: {payload}\n\n"
            except TimeoutError:
                yield ": keepalive\n\n"
    finally:
        with _LOCK:
            _SUBSCRIBERS.pop(sub_id, None)
