from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

Tier = Literal["T1", "T2", "T3"]
DataClass = Literal["public", "internal", "private"]

TIER_RANK: dict[str, int] = {"T1": 3, "T2": 2, "T3": 1}
PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODELS_CONFIG_PATH = PROJECT_ROOT / "config" / "models.yaml"


class AliasConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_tier: Tier
    candidates: list[str] = Field(default_factory=list)


class ProviderConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: str
    model: str
    base_url: str
    tier: Tier
    data_classes: list[DataClass] = Field(default_factory=list)
    enabled: bool = False


class ModelsConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aliases: dict[str, AliasConfig] = Field(default_factory=dict)
    providers: dict[str, ProviderConfig] = Field(default_factory=dict)


def load_models_config(path: Path = MODELS_CONFIG_PATH) -> ModelsConfig:
    with path.open(encoding="utf-8") as config_file:
        raw_config = yaml.safe_load(config_file)
    return ModelsConfig.model_validate(raw_config)
