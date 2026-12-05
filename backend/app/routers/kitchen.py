from typing import Annotated, Literal

from fastapi import APIRouter, Header
from fastapi.responses import StreamingResponse

from app.core.deps import Kitchen
from app.core.security import verify_sse_access
from app.db import transaction
from app.schemas.contracts import Action
from app.services import events, orders, staff

router = APIRouter(prefix="/kitchen", tags=["后厨"])


@router.get("/queue")
def kitchen_queue(_actor: Kitchen):
    with transaction() as db:
        return staff.kitchen_rows(db)


@router.get("/events")
def kitchen_events(ticket: str | None = None, authorization: Annotated[str | None, Header()] = None):
    verify_sse_access("KITCHEN", ticket=ticket, authorization=authorization)
    return StreamingResponse(events.stream(None), media_type="text/event-stream", headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"})


@router.post("/items/{item_id}/{action}")
def kitchen_update(item_id: int, action: Literal["cook", "ready"], body: Action, actor: Kitchen):
    with transaction() as db:
        result = orders.change_item(db, item_id, action, body.expected_version, body.reason, actor)
    events.publish("kitchen")
    return result
