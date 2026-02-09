"""Central configuration: category definitions, account mappings, constants."""

from collections import OrderedDict

# Account directory -> configuration mapping
ACCOUNTS = {
    "dj-personal": {
        "label": "DJ Personal",
        "source_accounts": ["Mercury Checking xx5837"],
    },
    "laura-dj-joint": {
        "label": "Joint",
        "source_accounts": ["Mercury Checking xx0301", "Mercury Savings xx6299"],
    },
    "dj-company": {
        "label": "Company",
        "source_accounts": [
            "Mercury Checking xx6598",
            "Mercury Credit",
            "Mercury Savings xx2768",
        ],
    },
    "laura-uob": {
        "label": "Laura UOB",
        "source_accounts": ["UOB FX+ 779-973-010-7"],
    },
}

# Ordered category structure — order determines Excel layout
CATEGORY_STRUCTURE = OrderedDict([
    ("Monthly Fixed", [
        "Rent",
        "PGE",
        "Conservice",
        "Wifi",
        "Phone bill_Laura",
        "Phone bill_DJ",
        "Gym_DJ",
        "Gym_Laura",
        "Laundry",
        "Insurance",
        "Apple",
        "Netflix",
    ]),
    ("Transportation", [
        "Bike",
        "Blueberry",
        "Lyft/Waymo",
        "Clipper",
    ]),
    ("Food", [
        "Groceries",
        "Eating out",
        "Coffee",
    ]),
    ("Fun", [
        "Travel_Hotel",
        "Travel_Flight",
        "Self care",
        "Shopping",
        "Fun activity",
        "Fun event",
    ]),
    ("Investment", [
        "Pension_DJ",
        "Pension_Laura",
        "Stocks_DJ",
        "Stocks_Laura",
        "Other",
    ]),
    ("Savings", [
        "Wedding_Koh Samui",
        "Wedding_China",
        "Wedding_Holland",
        "Honeymoon_Bhutan",
        "House",
    ]),
    ("Business", [
        "Legal",
        "Accounting",
        "Software/SaaS",
        "Professional Services",
        "Payroll",
        "Home Office Reimbursement",
        "Other Business",
    ]),
])

# Flat set of all valid (category, subcategory) pairs for validation
VALID_CLASSIFICATIONS = set()
for cat, subs in CATEGORY_STRUCTURE.items():
    for sub in subs:
        VALID_CLASSIFICATIONS.add((cat, sub))

# Monthly budget amounts per subcategory
MONTHLY_BUDGET = {
    ("Monthly Fixed", "Rent"): 2400,
    ("Monthly Fixed", "PGE"): 70,
    ("Monthly Fixed", "Conservice"): 200,
    ("Monthly Fixed", "Wifi"): 35,
    ("Monthly Fixed", "Phone bill_DJ"): 155,
    ("Monthly Fixed", "Phone bill_Laura"): 40,
    ("Monthly Fixed", "Gym_DJ"): 230,
    ("Monthly Fixed", "Gym_Laura"): 85,
    ("Monthly Fixed", "Insurance"): 750,
    ("Transportation", "Bike"): 30,
    ("Transportation", "Blueberry"): 120,
    ("Transportation", "Lyft/Waymo"): 150,
    ("Food", "Groceries"): 500,
    ("Food", "Eating out"): 800,
    ("Food", "Coffee"): 200,
    ("Fun", "Travel_Hotel"): 600,
    ("Fun", "Travel_Flight"): 600,
    ("Fun", "Self care"): 200,
    ("Fun", "Shopping"): 500,
    ("Fun", "Fun activity"): 200,
    ("Fun", "Fun event"): 200,
    ("Investment", "Pension_DJ"): 3000,
    ("Investment", "Pension_Laura"): 1500,
    ("Investment", "Stocks_DJ"): 1500,
    ("Investment", "Stocks_Laura"): 1000,
    ("Investment", "Other"): 800,
    ("Savings", "Wedding_Koh Samui"): 1000,
    ("Savings", "Wedding_China"): 1000,
    ("Savings", "Wedding_Holland"): 1000,
    ("Savings", "Honeymoon_Bhutan"): 1000,
    ("Savings", "House"): 1000,
}

# Categories that show actual only (no budget columns)
NO_BUDGET_CATEGORIES = {"Business"}

# Tax reserve rate for company income
COMPANY_TAX_RESERVE_RATE = 0.40

# Paths (relative to project root)
DATA_DIR = "data"
OUTPUT_DIR = "output"
STATEMENTS_DIR = "monthly-statements"
MERCHANT_OVERRIDES_FILE = "data/merchant_overrides.json"
CLASSIFICATION_CACHE_FILE = "data/classification_cache.json"
OUTPUT_EXCEL_FILE = "output/personal_finance.xlsx"
