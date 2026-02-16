from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from .config import PipelineConfig

log = logging.getLogger(__name__)

_TOKEN_TIMEOUT = 30.0


@dataclass(frozen=True)
class TokenResponse:
    access_token: str
    token_type: str
    expires_in: int


def authenticate(config: PipelineConfig) -> str:
    log.info("Authenticating with WarcraftLogs API …")
    response = httpx.post(
        config.token_url,
        auth=(config.client_id, config.client_secret),
        data={"grant_type": "client_credentials"},
        timeout=_TOKEN_TIMEOUT,
    )
    response.raise_for_status()
    body = response.json()
    token = TokenResponse(
        access_token=body["access_token"],
        token_type=body.get("token_type", "bearer"),
        expires_in=body.get("expires_in", 0),
    )
    log.info("Authenticated — token expires in %d seconds", token.expires_in)
    return token.access_token
