from typing import Literal
from uuid import UUID
from pydantic import BaseModel, AwareDatetime, Field, ConfigDict, field_validator, model_validator

class Measurement(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    device_id: str = Field(min_length=1, max_length=128)
    voltage: float = Field(ge=0, strict=True)
    current: float = Field(ge=0, strict=True)
    power: float = Field(ge=0, strict=True, description="Measured active power in W; do not replace with V*I")
    measured_at: AwareDatetime | None = None
    measurement_id: UUID | None = None
    source: Literal["simulator", "device"] | None = None
    power_factor: float | None = Field(default=None, strict=True, ge=0, le=1)
    energy_wh: float | None = Field(default=None, strict=True, ge=0)
    frequency_hz: float | None = Field(default=None, strict=True, ge=0)

    @field_validator("measured_at", mode="before")
    @classmethod
    def require_iso_time(cls, value):
        from datetime import datetime
        if value is None:
            return value
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError as error:
                raise ValueError("measured_at: ISO tarih gerekli") from error
        if not isinstance(value, datetime) or value.utcoffset() is None:
            raise ValueError("measured_at: saat dilimli ISO tarih gerekli")
        return value

    @model_validator(mode="after")
    def separate_reserved_dc_stream(self):
        if self.device_id == "sim-dc-01" and any(
            value is not None for value in (self.power_factor, self.energy_wh, self.frequency_hz)
        ):
            raise ValueError("sim-dc-01 AC alanları için kullanılamaz; ayrı AC cihaz kimliği gerekli")
        return self
