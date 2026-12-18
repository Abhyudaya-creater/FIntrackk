"""
core/schema.py

Pydantic schema enforced on every parsed invoice record before it is allowed
to reach the database. Acts as a hard gate against malformed or incomplete
extractions (e.g. a regex that failed to find a field) ever silently
corrupting the invoice register.

Two fields are treated as critical and therefore required: Tax Invoice ID
(the unique key the whole app dedups and reports on) and Total Paid Amount
(the figure every dashboard/export financial total is summed from). Every
other field is optional but still type-checked, so a field that came out as
the wrong type (e.g. a non-numeric Impressions value) is also caught here
rather than silently inserted.
"""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

_NOT_FOUND_SENTINELS = {"", "not found"}


class InvoiceRecord(BaseModel):
    """Validated shape of one invoice (or credit memo) before DB insertion."""

    model_config = ConfigDict(str_strip_whitespace=True)

    @model_validator(mode="before")
    @classmethod
    def normalize_not_found(cls, data: dict) -> dict:
        """Treat InvoiceParser's 'Not Found' sentinel (and blank strings) as
        a genuinely absent value, so required-field checks below trigger
        correctly instead of accepting the literal text 'Not Found'."""
        if not isinstance(data, dict):
            return data
        cleaned = dict(data)
        for key, value in cleaned.items():
            if isinstance(value, str) and value.strip().lower() in _NOT_FOUND_SENTINELS:
                cleaned[key] = None
        return cleaned

    account_name: Optional[str] = None
    account_id: Optional[str] = None
    customer_gstin: Optional[str] = None
    customer_pan: Optional[str] = None
    place_of_supply: Optional[str] = None
    state_code: Optional[str] = None
    customer_state: Optional[str] = None

    # Critical — without a real Tax Invoice ID there is nothing to key the
    # invoice (or its dedup) on.
    tax_invoice_id: str = Field(..., min_length=1)

    document_date: Optional[str] = None
    transaction_id: Optional[str] = None
    payment_method: Optional[str] = None
    payment_status: Optional[str] = None
    biller_entity: Optional[str] = None
    biller_gstin: Optional[str] = None
    biller_pan: Optional[str] = None
    biller_address: Optional[str] = None
    product_type: Optional[str] = None
    hsn_sac_code: Optional[str] = None
    campaign_name: Optional[str] = None
    ad_set_details: Optional[str] = None
    campaign_date_range: Optional[str] = None
    impressions: Optional[float] = None
    subtotal_amount: Optional[float] = None
    igst_amount: Optional[float] = None

    # Critical — every dashboard/export total is a SUM() over this column;
    # a missing or non-positive value would silently understate every
    # financial report the CA relies on.
    total_paid_amount: float = Field(..., gt=0)

    document_type: str = "invoice"
    month_name: Optional[str] = None
    year: Optional[int] = None
