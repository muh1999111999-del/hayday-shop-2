"""نماذج الطلبات والتحقق من المدخلات."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class OrderItem(BaseModel):
    id: str = Field(min_length=1, max_length=60)
    quantity: int = Field(ge=1, le=999)


class OrderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    contact: str = Field(min_length=3, max_length=150)
    notes: str = Field(default="", max_length=500)
    items: list[OrderItem] = Field(min_length=1, max_length=100)
    # حقل مصيدة للبوتات: يجب أن يبقى فارغاً
    website: str = Field(default="", max_length=100)

    @field_validator("name", "contact", "notes", "website", mode="before")
    @classmethod
    def _strip_whitespace(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value
