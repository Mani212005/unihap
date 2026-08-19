"""
==============================================================================
FILE: src/unihap/api/routers/sync.py
MODULE: REST API — Live Sheets/Excel/Webhook Sync
PURPOSE:
    Mirrors Streamlit's Live Google Sheets & Microsoft Excel Sync panel
    (`app.py:554-606`): API key display/generation, the two code generators, and a
    webhook push button, all wrapping the same `SheetsSyncManager` the Streamlit UI
    uses.

    IMPORTANT (prior deep-audit finding, still open -
    `unihap-deep-audit-decision-sheets-sync-real-implementation`): `SheetsSyncManager`
    is a known demo stub - `generate_google_apps_script()`'s "Sync" button writes 3
    hardcoded sample rows into the user's real spreadsheet rather than pulling live
    catalog data, and the webhook push below genuinely POSTs the current catalog as
    JSON but is not a spreadsheet integration either. This router ports that existing,
    known-limited behavior faithfully - it does not implement the real integration,
    which is a separate, unresolved captain decision.
==============================================================================
"""

from fastapi import APIRouter, HTTPException, Request

from unihap.api import schemas
from unihap.core.sheets_sync import SheetsSyncManager

router = APIRouter(prefix="/api/v1/sync", tags=["sync"])


def _get_sync_manager(request: Request) -> SheetsSyncManager:
    if not hasattr(request.app.state, "sync_manager"):
        request.app.state.sync_manager = SheetsSyncManager()
    return request.app.state.sync_manager


@router.get("/api-key", response_model=schemas.SyncApiKeyResponse)
def get_api_key(request: Request) -> schemas.SyncApiKeyResponse:
    mgr = _get_sync_manager(request)
    return schemas.SyncApiKeyResponse(api_key=mgr.get_or_create_default_key())


@router.post("/api-key/generate", response_model=schemas.SyncApiKeyResponse)
def generate_api_key(request: Request) -> schemas.SyncApiKeyResponse:
    mgr = _get_sync_manager(request)
    return schemas.SyncApiKeyResponse(api_key=mgr.generate_api_key("Generated via UniHAP Dashboard"))


@router.get("/snippets", response_model=schemas.SyncSnippetsResponse)
def get_snippets(request: Request) -> schemas.SyncSnippetsResponse:
    mgr = _get_sync_manager(request)
    key = mgr.get_or_create_default_key()
    return schemas.SyncSnippetsResponse(
        api_key=key,
        google_apps_script=mgr.generate_google_apps_script(api_key=key),
        excel_power_query=mgr.generate_excel_power_query(api_key=key),
    )


@router.post("/webhook", response_model=schemas.WebhookPushResponse)
async def push_webhook(body: schemas.WebhookPushRequest, request: Request) -> schemas.WebhookPushResponse:
    store = request.app.state.store
    records = store.all()
    if not records:
        raise HTTPException(status_code=400, detail="No catalog records available to push.")
    try:
        result = await SheetsSyncManager.push_to_google_sheet_webhook(body.webhook_url, records)
    except Exception as e:
        # A network/DNS/timeout failure pushing to an external webhook is an expected
        # operational outcome, not a server bug - report it as a structured failure
        # rather than a 500.
        return schemas.WebhookPushResponse(status_code=0, success=False, response_text=str(e)[:200])
    return schemas.WebhookPushResponse(**result)
