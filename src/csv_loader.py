"""Load and parse Mercury Bank CSV exports into Transaction objects."""

import csv
import os
from datetime import datetime
from pathlib import Path

from src.config import ACCOUNTS, STATEMENTS_DIR
from src.pdf_loader import load_pdf_file
from src.transaction import Transaction


def parse_date(date_str: str) -> datetime:
    """Parse Mercury's MM-DD-YYYY date format."""
    return datetime.strptime(date_str.strip(), "%m-%d-%Y").date()


def parse_amount(amount_str: str) -> float:
    """Parse amount string, handling commas and whitespace."""
    return float(amount_str.strip().replace(",", ""))


def load_csv_file(filepath: str, account_key: str) -> list[Transaction]:
    """Load a single Mercury CSV file and return Transaction objects."""
    account_config = ACCOUNTS[account_key]
    transactions = []

    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Skip empty rows
            if not row.get("Date (UTC)", "").strip():
                continue

            txn = Transaction(
                date=parse_date(row["Date (UTC)"]),
                description=row.get("Description", "").strip(),
                amount=parse_amount(row["Amount"]),
                status=row.get("Status", "").strip(),
                source_account=row.get("Source Account", "").strip(),
                bank_description=row.get("Bank Description", "").strip(),
                reference=row.get("Reference", "").strip(),
                note=row.get("Note", "").strip(),
                last_four=row.get("Last Four Digits", "").strip(),
                name_on_card=row.get("Name On Card", "").strip(),
                mercury_category=row.get("Mercury Category", "").strip(),
                timestamp=row.get("Timestamp", "").strip(),
                original_currency=row.get("Original Currency", "").strip(),
                cardholder_email=row.get("Cardholder Email", "").strip(),
                account_label=account_key,
                account_display=account_config["label"],
            )
            transactions.append(txn)

    return transactions


def load_all_statements(project_root: str, month_filter: str = None) -> list[Transaction]:
    """Load all CSV files from all account directories.

    Args:
        project_root: Path to the project root directory.
        month_filter: Optional 'YYYY-MM' string to only load transactions from that month.

    Returns:
        List of Transaction objects sorted by date descending.
    """
    statements_dir = os.path.join(project_root, STATEMENTS_DIR)
    all_transactions = []

    for account_key in ACCOUNTS:
        account_dir = os.path.join(statements_dir, account_key)
        if not os.path.isdir(account_dir):
            continue

        for filename in sorted(os.listdir(account_dir)):
            filepath = os.path.join(account_dir, filename)
            if filename.endswith(".csv"):
                transactions = load_csv_file(filepath, account_key)
            elif filename.endswith(".pdf"):
                transactions = load_pdf_file(filepath, account_key)
            else:
                continue
            all_transactions.extend(transactions)

    # Filter by month if specified
    if month_filter:
        all_transactions = [t for t in all_transactions if t.month_key == month_filter]

    # Filter out failed transactions
    all_transactions = [t for t in all_transactions if t.status != "Failed"]

    # Sort by date descending (most recent first)
    all_transactions.sort(key=lambda t: t.date, reverse=True)

    return all_transactions
