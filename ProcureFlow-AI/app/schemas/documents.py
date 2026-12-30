from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]
Money = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=4)]
Quantity = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=4)]
Currency = Annotated[str, Field(pattern=r"^[A-Z]{3}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ParsedDocument(Strict):
    filename: str
    file_type: Literal["pdf", "docx", "xlsx"]
    text: str
    page_count: int | None  # PDF pages or XLSX sheets; DOCX has no fixed pages
    metadata: dict[str, Any] = Field(default_factory=dict)


class LineItem(Strict):
    sku: Text
    description: str = ""
    quantity: Quantity
    unit_price: Money
    line_total: Money | None = None


class PurchaseOrder(Strict):
    po_number: Text
    vendor: Text
    order_date: date
    currency: Currency
    total: Money  # assumed to be pre-tax
    line_items: list[LineItem] = Field(min_length=1)


class Invoice(Strict):
    invoice_number: Text
    po_number: Text
    vendor: Text
    invoice_date: date
    due_date: date | None = None
    currency: Currency
    subtotal: Money
    tax: Money
    total: Money
    line_items: list[LineItem] = Field(min_length=1)

    @model_validator(mode="after")
    def dates_ordered(self):
        if self.due_date and self.due_date < self.invoice_date:
            raise ValueError("due_date is before invoice_date")
        return self
