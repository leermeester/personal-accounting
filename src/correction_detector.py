"""Detect user corrections from Excel and update merchant overrides."""

import os

from src.config import ACCOUNTS, MERCHANT_OVERRIDES_FILE, VALID_CLASSIFICATIONS
from src.excel_reader import read_corrections
from src.merchant_normalizer import normalize_merchants_batch
from src.merchant_overrides import add_override, load_overrides, save_overrides


# Reverse lookup: account display name -> account key
_DISPLAY_TO_KEY = {}
for key, cfg in ACCOUNTS.items():
    _DISPLAY_TO_KEY[cfg["label"]] = key


def learn_from_corrections(project_root: str, excel_path: str) -> int:
    """Read corrections from Excel and update merchant_overrides.json.

    Returns the number of corrections applied.
    """
    corrections = read_corrections(excel_path)
    if not corrections:
        return 0

    # Validate corrections
    valid_corrections = []
    for corr in corrections:
        if (corr["category"], corr["subcategory"]) in VALID_CLASSIFICATIONS:
            valid_corrections.append(corr)
        else:
            print(f"  Warning: Invalid category '{corr['category']} > {corr['subcategory']}' "
                  f"for '{corr['bank_description']}' — skipping")

    if not valid_corrections:
        return 0

    # Normalize merchant names
    bank_descriptions = list(set(c["bank_description"] for c in valid_corrections))
    norm_map = normalize_merchants_batch(bank_descriptions)

    # Load and update overrides
    overrides_path = os.path.join(project_root, MERCHANT_OVERRIDES_FILE)
    overrides_data = load_overrides(overrides_path)

    applied = 0
    for corr in valid_corrections:
        normalized_key = norm_map.get(corr["bank_description"])
        if not normalized_key:
            continue

        account_key = _DISPLAY_TO_KEY.get(corr["account_display"])

        add_override(
            overrides_data,
            normalized_key=normalized_key,
            category=corr["category"],
            subcategory=corr["subcategory"],
            raw_example=corr["bank_description"],
            account_label=account_key,
        )
        applied += 1
        print(f"  Learned: '{corr['bank_description']}' -> {corr['category']} > {corr['subcategory']}")

    save_overrides(overrides_path, overrides_data)
    return applied
