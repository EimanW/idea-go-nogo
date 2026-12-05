import os
from pathlib import Path
from typing import cast

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from schemas import Dimension

DEFAULT_CONFIG_PATH = Path(__file__).parents[1] / "config" / "verdict.yaml"
GOALS = ("startup", "portfolio", "course_project")


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    T_go: float
    T_no: float
    floor: float
    min_confidence: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def validate_order(self) -> "Thresholds":
        if self.T_no >= self.T_go:
            raise ValueError("T_no must be less than T_go")
        return self


class VerdictConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    thresholds: Thresholds
    weights: dict[str, dict[Dimension, float]]
    engine_version: str
    weights_version: str

    @model_validator(mode="after")
    def validate_weights(self) -> "VerdictConfig":
        if set(self.weights) != set(GOALS):
            raise ValueError(f"weights must define exactly: {', '.join(GOALS)}")
        expected = set(Dimension)
        for goal, preset in self.weights.items():
            if set(preset) != expected:
                raise ValueError(f"{goal} must define every dimension exactly once")
            if abs(sum(preset.values()) - 100) > 1e-9:
                raise ValueError(f"{goal} weights must sum to 100")
            if any(weight < 0 for weight in preset.values()):
                raise ValueError(f"{goal} weights cannot be negative")
        return self


def load_config(path: Path | None = None) -> VerdictConfig:
    config_path = path or Path(os.environ.get("VERDICT_CONFIG_PATH", DEFAULT_CONFIG_PATH))
    with config_path.open(encoding="utf-8") as file:
        raw_config = yaml.safe_load(file)
    if not isinstance(raw_config, dict):
        raise ValueError("verdict config must contain a YAML mapping")
    return VerdictConfig.model_validate(cast(dict[str, object], raw_config))
