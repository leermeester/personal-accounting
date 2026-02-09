"""Normalize merchant names using Claude CLI for fuzzy matching."""

import json
import re
import subprocess

# Simple rule-based normalization for common patterns before hitting the API
NORMALIZATION_RULES = [
    # Trader Joe's variants
    (r"TRADER JOE.?S?\s*#?\d*", "trader_joes"),
    # 99 Ranch variants
    (r"99 RANCH\s*#?\d*", "99_ranch"),
    # Amazon variants
    (r"AMAZON\.COM", "amazon"),
    (r"AMAZON MKTPLACE PMTS", "amazon"),
    (r"AMAZON PRIME PMTS", "amazon"),
    (r"Prime Video Channels", "amazon"),
    # Apple
    (r"APPLE\.COM/BILL", "apple"),
    # Lyft Baywheels (must be before general Lyft)
    (r"LYFT\s+\*BAYWHEELS", "lyft_baywheels"),
    # Lyft Cash
    (r"LYFT\s+\*CASH", "lyft"),
    # Lyft general
    (r"LYFT\s+\*TEMP AUTH", "lyft"),
    # Lyft rides (UOB format: LYFT *2 RIDES 01-05)
    (r"LYFT\s+\*\d+\s+RIDE", "lyft"),
    # Waymo
    (r"WAYMO", "waymo"),
    # Clipper
    (r"CLIPPER", "clipper"),
    # Tesla
    (r"^TESLA$", "tesla"),
    # PG&E
    (r"PG&E", "pge"),
    # Dadson Laundry
    (r"DADSON LAUNDRY", "dadson_laundry"),
    # Lemonade Insurance
    (r"LEMONADE INSURANCE", "lemonade_insurance"),
    # F45 Training
    (r"F45 TRAINING", "f45_training"),
    # Chipotle
    (r"CHIPOTLE\s*\d*", "chipotle"),
    # Chevron
    (r"CHEVRON\s*\d*", "chevron"),
    # Target
    (r"TARGET\s+T-\d+", "target"),
    # Visible (phone)
    (r"^VISIBLE$", "visible"),
    # Glow Yoga
    (r"GLOW YOGA", "glow_yoga"),
    # Caffe Capriccio
    (r"CAFFE CAPRICCIO", "caffe_capriccio"),
    # SQ * Cafe Francisco
    (r"SQ \*CAFE FRANCISCO", "cafe_francisco"),
    # Walgreens
    (r"WALGREENS", "walgreens"),
    # Northpoint Investo (rent)
    (r"YSI\*NORTHPOINT", "northpoint_investo"),
    # xAI
    (r"XAI\s+LLC", "xai"),
    # Canva
    (r"CANVA", "canva"),
    # Warp Inc (not Warp Payroll)
    (r"^WARP INC", "warp"),
    # OpenAI
    (r"OPENAI", "openai"),
    # Gamma
    (r"GAMMA\.APP", "gamma"),
    # Timingapp
    (r"TIMINGAPP", "timingapp"),
    # Inkle
    (r"INKLE", "inkle"),
    # NextPlay
    (r"NEXT PLAY", "nextplay"),
    # HQ Fuels
    (r"HQ FUELS", "hq_fuels"),
    # ParkMobile
    (r"PARKMOBILE", "parkmobile"),
    # SQ * prefix (generic Square merchants — normalize by stripping SQ *)
    # These will get handled by the LLM normalizer for unique keys
    # Freddie's Sandwiches
    (r"SQ \*FREDDIE.?S SANDWICH", "freddies_sandwiches"),
    # Starbucks (various UOB formats)
    (r"STARBUCKS", "starbucks"),
    # DoorDash (UOB format: DD *DOORDASH)
    (r"DD \*DOORDASH", "doordash"),
    # Andytown Coffee
    (r"ANDYTOWN COFFEE", "andytown_coffee"),
    # El Favorito
    (r"EL FAVORITO", "el_favorito"),
    # Tacos El Gordo
    (r"TACOS EL GORDO", "tacos_el_gordo"),
    # Burger King
    (r"BURGER KING", "burger_king"),
    # Egg Slut
    (r"EGG SLUT", "egg_slut"),
    # Rio Hotel
    (r"RIO HOTEL", "rio_hotel"),
    # SFO Manufactory Bar
    (r"SFO MANUFACTORY", "sfo_manufactory"),
    # China Live Marketplace
    (r"SPO\*CHINALIVE", "chinalive_marketplace"),
    # PY * SFO-A Black Point (cafe)
    (r"PY \*SFO-A BLACK POINT", "black_point_cafe"),
    # Clipper Transit Fare (UOB format — already covered by CLIPPER rule above)
]


def normalize_merchant_rule_based(bank_description: str) -> str | None:
    """Try to normalize a merchant name using regex rules.

    Returns normalized key if a rule matches, None otherwise.
    """
    bd = bank_description.strip().upper()
    for pattern, key in NORMALIZATION_RULES:
        if re.search(pattern, bd, re.IGNORECASE):
            return key
    return None


def normalize_merchants_batch(bank_descriptions: list[str]) -> dict[str, str]:
    """Normalize a batch of merchant names using Claude CLI.

    Args:
        bank_descriptions: List of raw bank description strings.

    Returns:
        Dict mapping raw bank description -> normalized key.
    """
    result = {}

    # First pass: use rule-based normalization
    remaining = []
    for bd in bank_descriptions:
        key = normalize_merchant_rule_based(bd)
        if key:
            result[bd] = key
        else:
            remaining.append(bd)

    if not remaining:
        return result

    # Second pass: use Claude CLI for remaining
    prompt = (
        "Given these merchant descriptions from bank transactions, produce a single "
        "canonical merchant name key for each. Use lowercase with underscores, no spaces. "
        "Strip store numbers, locations, Square prefixes (SQ *), Snack prefixes (SNACK*), "
        "and other noise.\n\n"
        "Examples:\n"
        '- "SQ *FREDDIE\'S SANDWICH" -> "freddies_sandwiches"\n'
        '- "SQ *CAFE FRANCISCO" -> "cafe_francisco"\n'
        '- "BOUDIN BAKERY BAKERS H" -> "boudin_bakery"\n'
        '- "SQ *GURU CURRY HOUSE" -> "guru_curry_house"\n'
        '- "SNACK* GOLD BEAN CAFE" -> "gold_bean_cafe"\n'
        '- "SQ *BAKE SUM" -> "bake_sum"\n'
        '- "HANBANG BOYANGTANG" -> "hanbang_boyangtang"\n\n'
        "Descriptions to normalize:\n"
    )

    for i, bd in enumerate(remaining):
        prompt += f'{i+1}. "{bd}"\n'

    prompt += "\nReturn ONLY a JSON object mapping each input string to its normalized key."

    proc = subprocess.run(
        ["claude", "-p", prompt, "--output-format", "text"],
        capture_output=True, text=True, timeout=120,
    )

    text = proc.stdout
    # Extract JSON from response (handle markdown code blocks)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        llm_result = json.loads(text[start : end + 1])
        result.update(llm_result)
    else:
        # Fallback: create simple keys from the descriptions
        for bd in remaining:
            key = re.sub(r"[^a-zA-Z\s]", "", bd).strip().lower()
            key = re.sub(r"\s+", "_", key)
            result[bd] = key

    return result
