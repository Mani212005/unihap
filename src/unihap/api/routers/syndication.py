"""
==============================================================================
FILE: src/unihap/api/routers/syndication.py
MODULE: REST API — Omnichannel Content Syndication
PURPOSE:
    GET /api/v1/syndication/{product_id} and /{product_id}/{channel}: wraps
    `ChannelSyndicator.to_all_channels` / `to_<channel>_payload`, mirroring Streamlit's
    Omnichannel Content Syndication tab (`app.py:618-701`). The prior deep-audit's P1-D
    (fabricated UNSPSC/compliance claims) was already fixed in `ChannelSyndicator` -
    current output reports unknown/empty instead of asserting fake certifications, so
    this exposes it directly with no further changes needed there.

    Payloads are plain dicts (no Pydantic response_model): they are heterogeneous,
    server-computed display data derived entirely from `EnrichedProductRecord` - there
    is no untrusted input to validate on the way out, and modeling each channel's exact
    shape would just duplicate `ChannelSyndicator`'s own docstrings.
==============================================================================
"""

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, Request

from unihap.api import schemas
from unihap.core.models import EnrichedProductRecord
from unihap.core.syndication import ChannelSyndicator

router = APIRouter(prefix="/api/v1/syndication", tags=["syndication"])

_CHANNEL_FNS = {
    schemas.SyndicationChannel.amazon: ChannelSyndicator.to_amazon_payload,
    schemas.SyndicationChannel.quick_commerce: ChannelSyndicator.to_quick_commerce_payload,
    schemas.SyndicationChannel.b2b_industrial: ChannelSyndicator.to_b2b_industrial_payload,
    schemas.SyndicationChannel.d2c_shopify: ChannelSyndicator.to_d2c_shopify_payload,
}


def _get_record(request: Request, product_id: str) -> EnrichedProductRecord:
    rec = request.app.state.store.get(product_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found")
    return rec


@router.get("/{product_id}")
def get_all_channels(product_id: str, request: Request) -> Dict[str, Any]:
    rec = _get_record(request, product_id)
    return ChannelSyndicator.to_all_channels(rec)


@router.get("/{product_id}/{channel}")
def get_channel(product_id: str, channel: schemas.SyndicationChannel, request: Request) -> Dict[str, Any]:
    rec = _get_record(request, product_id)
    return _CHANNEL_FNS[channel](rec)
