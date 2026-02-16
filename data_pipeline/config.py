from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

_DEFAULT_TOKEN_URL = "https://www.warcraftlogs.com/oauth/token"
_DEFAULT_API_URL = "https://www.warcraftlogs.com/api/v2/client"
_DEFAULT_RAID_ZONE_ID = 44  # Manaforge Omega
_DEFAULT_MPLUS_ZONE_ID = 45  # Mythic+ Season 3
_DEFAULT_TOP_N = 20


def _default_output_path() -> Path:
    return Path(__file__).resolve().parent.parent / "AzerothsGotTalent" / "TalentData.lua"


@dataclass(frozen=True)
class PipelineConfig:
    client_id: str
    client_secret: str
    token_url: str = _DEFAULT_TOKEN_URL
    api_url: str = _DEFAULT_API_URL
    raid_zone_id: int = _DEFAULT_RAID_ZONE_ID
    mplus_zone_id: int = _DEFAULT_MPLUS_ZONE_ID
    top_n_players: int = _DEFAULT_TOP_N
    output_path: Path = field(default_factory=_default_output_path)

    @classmethod
    def from_env(cls, dotenv_path: str | Path | None = None) -> PipelineConfig:
        load_dotenv(dotenv_path)
        client_id = os.environ.get("WCL_CLIENT_ID", "")
        client_secret = os.environ.get("WCL_CLIENT_SECRET", "")
        if not client_id or not client_secret:
            raise ValueError("WCL_CLIENT_ID and WCL_CLIENT_SECRET must be set")
        output_env = os.environ.get("WCL_OUTPUT_PATH")
        return cls(
            client_id=client_id,
            client_secret=client_secret,
            token_url=os.environ.get("WCL_TOKEN_URL", _DEFAULT_TOKEN_URL),
            api_url=os.environ.get("WCL_API_URL", _DEFAULT_API_URL),
            raid_zone_id=int(os.environ.get("WCL_RAID_ZONE_ID", _DEFAULT_RAID_ZONE_ID)),
            mplus_zone_id=int(os.environ.get("WCL_MPLUS_ZONE_ID", _DEFAULT_MPLUS_ZONE_ID)),
            top_n_players=int(os.environ.get("WCL_TOP_N_PLAYERS", _DEFAULT_TOP_N)),
            output_path=Path(output_env) if output_env else _default_output_path(),
        )
