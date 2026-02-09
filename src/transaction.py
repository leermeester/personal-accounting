"""Transaction data model."""

from dataclasses import dataclass, field
from datetime import date
from typing import Optional


@dataclass
class Transaction:
    date: date
    description: str
    amount: float
    status: str
    source_account: str
    bank_description: str
    reference: str
    note: str
    last_four: str
    name_on_card: str
    mercury_category: str
    timestamp: str
    original_currency: str
    cardholder_email: str

    # Derived fields
    account_label: str = ""       # "dj-personal", "laura-dj-joint", "dj-company"
    account_display: str = ""     # "DJ Personal", "Joint", "Company"
    is_transfer: bool = False
    transfer_label: str = ""      # e.g. "Joint Transfer", "Salary", "IBKR Investment"
    is_income: bool = False
    category: str = ""
    subcategory: str = ""
    override_source: str = ""     # "override", "cache", "llm"

    @property
    def is_expense(self) -> bool:
        return self.amount < 0 and not self.is_transfer

    @property
    def month_key(self) -> str:
        """Returns 'YYYY-MM' string for grouping."""
        return self.date.strftime("%Y-%m")

    @property
    def month_display(self) -> str:
        """Returns 'Jan 2026' style string for tab names."""
        return self.date.strftime("%b %Y")

    @property
    def abs_amount(self) -> float:
        return abs(self.amount)
