"""DELETE /api/data: disconnect the account and erase everything recorded."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends

from fair_shuffler.api import get_ctx
from fair_shuffler.context import AppContext
from fair_shuffler.db import wipe

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["data"])


# DELETE, not POST: another website can't send it without a CORS preflight, which fails.
@router.delete("/data")
async def delete_data(ctx: AppContext = Depends(get_ctx)) -> dict[str, bool]:
    # Disconnect first, so a library sync in progress stops at its next request.
    ctx.store.clear()
    # Wait for the current poll and sync to end, so neither writes after the deletion.
    async with ctx.monitor.lock, ctx.library.lock:
        ctx.store.clear()  # a token refresh that was in flight may have saved new ones
        ctx.login_states.clear()
        ctx.monitor.reset()
        ctx.library.reset()
        wipe.delete_all(ctx.conn)
        _delete_recordings(ctx)
    log.info("All data deleted and account disconnected")
    return {"deleted": True}


def _delete_recordings(ctx: AppContext) -> None:
    folder = ctx.settings.record_dir
    if folder is None:
        return
    for pattern in ("player-*.jsonl", "queue-*.jsonl"):
        for path in folder.glob(pattern):
            path.unlink(missing_ok=True)
