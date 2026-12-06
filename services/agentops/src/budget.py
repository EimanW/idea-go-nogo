from pathlib import Path
from threading import Lock

from pydantic import BaseModel, Field


class Allowance(BaseModel):
    tokens: int = Field(default=0, ge=0)
    pages: int = Field(default=0, ge=0)
    steps: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0, ge=0, allow_inf_nan=False)

    def plus(self, other: "Allowance") -> "Allowance":
        return Allowance(
            tokens=self.tokens + other.tokens, pages=self.pages + other.pages,
            steps=self.steps + other.steps, cost_usd=self.cost_usd + other.cost_usd,
        )

    def permits(self, used: "Allowance") -> bool:
        return (
            used.tokens <= self.tokens and used.pages <= self.pages
            and used.steps <= self.steps and used.cost_usd <= self.cost_usd
        )


class RunLimits(BaseModel):
    base: Allowance
    extension: Allowance
    retries: int = Field(ge=0, le=2)
    tool_timeout_seconds: float = Field(gt=0, le=120)
    model_timeout_seconds: float = Field(gt=0, le=120)

    @classmethod
    def load(cls, path: Path) -> "RunLimits":
        return cls.model_validate_json(path.read_text())


class BudgetExceeded(RuntimeError):
    pass


class Budget:
    def __init__(self, limits: RunLimits) -> None:
        self.limits = limits
        self.used = Allowance()
        self.approved = False
        self.lock = Lock()

    def reserve(self, amount: Allowance) -> None:
        with self.lock:
            cap = self.limits.base.plus(self.limits.extension) if self.approved else self.limits.base
            proposed = self.used.plus(amount)
            if not cap.permits(proposed):
                raise BudgetExceeded("Run allowance exhausted")
            self.used = proposed

    def authorize_extension(self) -> None:
        with self.lock:
            self.approved = True
