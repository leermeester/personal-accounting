"""Classify transactions using merchant overrides, cache, and Claude CLI."""

import hashlib
import json
import os
import re
import subprocess

from src.config import (
    CATEGORY_STRUCTURE,
    CLASSIFICATION_CACHE_FILE,
    MERCHANT_OVERRIDES_FILE,
    VALID_CLASSIFICATIONS,
)
from src.merchant_normalizer import normalize_merchant_rule_based, normalize_merchants_batch
from src.merchant_overrides import load_overrides, lookup_override
from src.transaction import Transaction

SYSTEM_PROMPT = """You are a personal finance transaction classifier for a household in San Francisco.

Classify each transaction into exactly one category and subcategory from the allowed list below.

## Category Structure (category -> allowed subcategories):

Monthly Fixed: Rent, PGE, Conservice, Wifi, Phone bill_Laura, Phone bill_DJ, Gym_DJ, Gym_Laura, Laundry, Insurance, Apple, Netflix
Transportation: Bike, Blueberry, Lyft/Waymo, Clipper
Food: Groceries, Eating out, Coffee
Fun: Travel_Hotel, Travel_Flight, Self care, Shopping, Fun activity, Fun event
Investment: Pension_DJ, Pension_Laura, Stocks_DJ, Stocks_Laura, Other
Savings: Wedding_Koh Samui, Wedding_China, Wedding_Holland, Honeymoon_Bhutan, House
Business: Legal, Accounting, Software/SaaS, Professional Services, Payroll, Home Office Reimbursement, Other Business

## Special Rules:
- Tesla charges on the company account are Robotaxi rides -> Transportation > Lyft/Waymo
- F45 Training (company card) is DJ's personal gym -> Monthly Fixed > Gym_DJ
- Glow Yoga & Wellness is Laura's gym -> Monthly Fixed > Gym_Laura
- Lyft BAYWHEELS BIKE charges are bike rides -> Transportation > Bike
- Lyft TEMP AUTH HOLD with amount <= $5 are usually bike rides -> Transportation > Bike
- Lyft TEMP AUTH HOLD with amount > $5 are ride shares -> Transportation > Lyft/Waymo
- Lyft CASH charges are Lyft account top-ups -> Transportation > Lyft/Waymo
- DADSON LAUNDRY = Laundry -> Monthly Fixed > Laundry
- Coffee shops (Caffe Capriccio, Artly Coffee, Gold Bean, Spro, Blue Bottle, Red Bay Coffee, Pyramid Cafe, Souvenir Coffee, VIP Coffee, etc.) -> Food > Coffee
- Restaurants and food establishments -> Food > Eating out
- Grocery stores (Trader Joe's, 99 Ranch, Goodview Trading, R J's Market) -> Food > Groceries
- LEMONADE INSURANCE -> Monthly Fixed > Insurance
- IBKR / Interactive Brokers transfers -> Investment > Stocks_DJ
- CLIPPER SYSTEMS -> Transportation > Clipper
- PG&E -> Monthly Fixed > PGE
- Walgreens -> Fun > Self care
- YSI*NORTHPOINT INVESTO -> Monthly Fixed > Rent
- All Amazon charges (marketplace + Prime) -> Fun > Shopping
- APPLE.COM/BILL -> Monthly Fixed > Apple
- SaaS products (OpenAI, xAI, Canva, Warp, Gamma, Timingapp) -> Business > Software/SaaS
- Inkle -> Business > Accounting
- NextPlay -> Business > Professional Services
- Warp Payroll -> Business > Payroll
- VISIBLE (phone carrier) -> Monthly Fixed > Phone bill_DJ
- SQ *CAFE FRANCISCO = a coffee shop (not SF Fencing) -> Food > Coffee
- Target, Ace Hardware -> Fun > Shopping
- Bars (The Lark, etc.) -> Food > Eating out
- Gas stations (Chevron, HQ Fuels) -> Transportation > Blueberry
- Parking (ParkMobile) -> Transportation > Blueberry

## Account Context:
- "dj-personal": Personal checking for DJ
- "laura-dj-joint": Joint household account for DJ and Laura
- "dj-company": Query Vary Inc S-corp business account (some charges are personal expenses paid via company card)
- "laura-uob": Laura's personal UOB Singapore debit account (USD transactions only)

Respond with ONLY a JSON array of objects, one per transaction, in the same order.
Each object must have: {"index": N, "category": "...", "subcategory": "..."}"""


def _cache_key(bank_description: str, amount: float, account_label: str) -> str:
    """Generate a deterministic cache key for a transaction."""
    raw = f"{bank_description}|{amount:.2f}|{account_label}"
    return hashlib.md5(raw.encode()).hexdigest()


def _load_cache(project_root: str) -> dict:
    path = os.path.join(project_root, CLASSIFICATION_CACHE_FILE)
    if os.path.exists(path):
        with open(path, "r") as f:
            return json.load(f)
    return {}


def _save_cache(project_root: str, cache: dict) -> None:
    path = os.path.join(project_root, CLASSIFICATION_CACHE_FILE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(cache, f, indent=2)


def classify_transactions(
    transactions: list[Transaction],
    project_root: str,
    dry_run: bool = False,
    force_reclassify: bool = False,
) -> None:
    """Classify all non-transfer transactions in-place.

    Priority: merchant overrides -> classification cache -> Claude CLI.
    """
    overrides_data = load_overrides(os.path.join(project_root, MERCHANT_OVERRIDES_FILE))
    cache = {} if force_reclassify else _load_cache(project_root)

    # Collect non-transfer, non-income transactions
    to_classify = [t for t in transactions if not t.is_transfer and not t.is_income]

    # Pre-classify based on description (for txns with generic bank_description)
    description_rules = [
        (["ibkr", "interactive brokers"], "Investment", "Stocks_DJ"),
    ]
    remaining = []
    for txn in to_classify:
        desc_lower = txn.description.lower()
        matched = False
        for keywords, cat, sub in description_rules:
            if any(kw in desc_lower for kw in keywords):
                txn.category = cat
                txn.subcategory = sub
                txn.override_source = "description_rule"
                matched = True
                break
        if not matched:
            remaining.append(txn)
    to_classify = remaining

    unique_descriptions = list(set(t.bank_description for t in to_classify if t.bank_description))

    # Normalize all merchant names (rule-based first, then LLM for remainder)
    if not dry_run:
        norm_map = normalize_merchants_batch(unique_descriptions)
    else:
        # In dry-run, only use rule-based normalization
        norm_map = {}
        for bd in unique_descriptions:
            key = normalize_merchant_rule_based(bd)
            if key:
                norm_map[bd] = key

    # Phase 1: Apply overrides and cache
    needs_llm = []
    for txn in to_classify:
        # Try merchant override
        normalized_key = norm_map.get(txn.bank_description)
        if normalized_key:
            result = lookup_override(overrides_data, normalized_key, txn.account_label)
            if result:
                txn.category, txn.subcategory = result
                txn.override_source = "override"
                continue

        # Try cache (validate against current categories in case of renames)
        ck = _cache_key(txn.bank_description, txn.amount, txn.account_label)
        if ck in cache:
            cached_cat = cache[ck]["category"]
            cached_sub = cache[ck]["subcategory"]
            if (cached_cat, cached_sub) in VALID_CLASSIFICATIONS:
                txn.category = cached_cat
                txn.subcategory = cached_sub
                txn.override_source = "cache"
                continue

        needs_llm.append(txn)

    if not needs_llm or dry_run:
        if dry_run:
            for txn in needs_llm:
                txn.category = "?"
                txn.subcategory = "?"
                txn.override_source = "unclassified"
        return

    # Phase 2: Batch classify with Claude CLI
    batch_size = 20

    for i in range(0, len(needs_llm), batch_size):
        batch = needs_llm[i : i + batch_size]
        user_content = "Classify these transactions:\n\n"

        for j, txn in enumerate(batch):
            user_content += (
                f'{j}. Merchant: "{txn.description}" | '
                f'Bank Desc: "{txn.bank_description}" | '
                f"Amount: ${txn.abs_amount:.2f} | "
                f'Account: {txn.account_label} | '
                f"Date: {txn.date}\n"
            )

        full_prompt = SYSTEM_PROMPT + "\n\n" + user_content

        proc = subprocess.run(
            ["claude", "-p", full_prompt, "--output-format", "text"],
            capture_output=True, text=True, timeout=120,
        )

        text = proc.stdout

        # Parse JSON array from response
        json_match = re.search(r"\[.*\]", text, re.DOTALL)
        if json_match:
            classifications = json.loads(json_match.group())
            for item in classifications:
                idx = item["index"]
                if idx < len(batch):
                    txn = batch[idx]
                    cat = item["category"]
                    sub = item["subcategory"]

                    # Validate classification
                    if (cat, sub) in VALID_CLASSIFICATIONS:
                        txn.category = cat
                        txn.subcategory = sub
                    else:
                        # Try to find closest valid match
                        txn.category = cat if cat in CATEGORY_STRUCTURE else "Fun"
                        txn.subcategory = sub if (cat, sub) in VALID_CLASSIFICATIONS else "Shopping"

                    txn.override_source = "llm"

                    # Cache the result
                    ck = _cache_key(txn.bank_description, txn.amount, txn.account_label)
                    cache[ck] = {"category": txn.category, "subcategory": txn.subcategory}

    _save_cache(project_root, cache)
