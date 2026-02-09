"""Load, save, and query the merchant_overrides.json file."""

import json
import os
from datetime import datetime


def load_overrides(filepath: str) -> dict:
    """Load merchant overrides from JSON file. Returns empty structure if file doesn't exist."""
    if not os.path.exists(filepath):
        return {"_metadata": {"last_updated": None, "version": 1}, "overrides": {}}

    with open(filepath, "r") as f:
        return json.load(f)


def save_overrides(filepath: str, data: dict) -> None:
    """Save merchant overrides to JSON file."""
    data["_metadata"]["last_updated"] = datetime.now().isoformat()
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def lookup_override(overrides_data: dict, normalized_key: str, account_label: str = None) -> tuple[str, str] | None:
    """Look up a merchant override.

    Returns (category, subcategory) tuple if found, None otherwise.
    Checks account-specific overrides first if account_label is provided.
    """
    entry = overrides_data.get("overrides", {}).get(normalized_key)
    if not entry:
        return None

    # Check account-specific override first
    if account_label and "account_specific" in entry:
        acct_override = entry["account_specific"].get(account_label)
        if acct_override:
            return (acct_override["category"], acct_override["subcategory"])

    return (entry["category"], entry["subcategory"])


def add_override(
    overrides_data: dict,
    normalized_key: str,
    category: str,
    subcategory: str,
    raw_example: str = None,
    account_label: str = None,
) -> None:
    """Add or update a merchant override.

    If account_label is provided, adds an account-specific override.
    """
    overrides = overrides_data.setdefault("overrides", {})

    if normalized_key not in overrides:
        overrides[normalized_key] = {
            "category": category,
            "subcategory": subcategory,
            "raw_examples": [],
            "last_updated": datetime.now().strftime("%Y-%m-%d"),
        }

    entry = overrides[normalized_key]

    if account_label:
        acct_specific = entry.setdefault("account_specific", {})
        acct_specific[account_label] = {
            "category": category,
            "subcategory": subcategory,
        }
    else:
        entry["category"] = category
        entry["subcategory"] = subcategory

    entry["last_updated"] = datetime.now().strftime("%Y-%m-%d")

    if raw_example and raw_example not in entry["raw_examples"]:
        entry["raw_examples"].append(raw_example)
