"""Parse UOB Singapore PDF bank statements into Transaction objects."""

import re
from datetime import datetime

import pdfplumber

from src.config import ACCOUNTS
from src.transaction import Transaction

USD_ACCOUNT_ID = "779-973-010-7"

# Transaction start: date + description type + amount + balance
TXN_START = re.compile(
    r"^(\d{2}\s+\w{3})\s+"    # date (DD Mon)
    r"(.+?)\s+"                # description type (non-greedy)
    r"([\d,]+\.\d{2})\s+"     # transaction amount
    r"([\d,]+\.\d{2})$"       # balance
)

# Lines to skip inside the USD section (headers/footers)
SKIP_LINE = re.compile(
    r"^(?:Page\s+\d|Account Transaction|FX\+|Date\s+Description|"
    r"\s*USD\s+USD|Please\s*note|omissions|claim\s+against|"
    r"United\s+Overseas|[\u4e00-\u9fff])"
)

# Location suffixes appended by UOB (city + country code)
LOCATION_SUFFIXES = [
    r"\s+SAN\s+FRANCISCOUS",
    r"\s+San\s*FranciscoUS",
    r"\s+LAS\s+VEGAS\s+US",
    r"\s+MIAMI\s+US",
    r"\s+\d{7,}\s+US",       # phone number + US (e.g. VISIBLE, WAYMO)
    r"\s+US",                 # generic trailing US
]


def _clean_merchant_name(raw_name: str) -> str:
    """Strip location suffixes appended by UOB to merchant names."""
    name = raw_name.strip()
    for pat in LOCATION_SUFFIXES:
        name = re.sub(pat + "$", "", name, flags=re.IGNORECASE)
    return name.strip()


def _extract_year(pdf) -> int:
    """Extract statement year from the first page."""
    text = pdf.pages[0].extract_text()
    match = re.search(r"Period:.*?(\d{4})", text)
    if match:
        return int(match.group(1))
    return datetime.now().year


def load_pdf_file(filepath: str, account_key: str) -> list[Transaction]:
    """Load a UOB Singapore PDF statement and return USD Transaction objects."""
    account_config = ACCOUNTS[account_key]
    transactions = []

    with pdfplumber.open(filepath) as pdf:
        year = _extract_year(pdf)

        # Collect lines from the USD section across all pages
        usd_lines = []
        in_usd = False
        done = False

        for page in pdf.pages:
            if done:
                break

            text = page.extract_text()
            if not text:
                continue

            for line in text.split("\n"):
                line = line.strip()
                if not line:
                    continue

                # Detect USD section start (or continuation on subsequent pages)
                if USD_ACCOUNT_ID in line and "FX+" in line:
                    in_usd = True
                    continue

                if not in_usd:
                    continue

                # Detect end of all transaction details
                if "End of Transaction Details" in line:
                    done = True
                    break

                # Detect switch to a different FX account
                if (
                    re.match(r"^FX\+\s+\d{3}-\d{3}-\d{3}-\d", line)
                    and USD_ACCOUNT_ID not in line
                ):
                    in_usd = False
                    continue

                # Skip page headers/footers
                if SKIP_LINE.match(line):
                    continue

                usd_lines.append(line)

        # Parse transaction blocks from collected lines
        blocks = []
        current = None

        for line in usd_lines:
            if "BALANCE B/F" in line:
                continue
            if line.startswith("Total"):
                break

            match = TXN_START.match(line)
            if match:
                if current:
                    blocks.append(current)
                current = {
                    "date": match.group(1),
                    "desc_type": match.group(2),
                    "amount_str": match.group(3),
                    "continuation": [],
                }
            elif current:
                current["continuation"].append(line)

        if current:
            blocks.append(current)

        # Convert blocks to Transaction objects
        for block in blocks:
            desc_type = block["desc_type"]
            amount = float(block["amount_str"].replace(",", ""))

            # Debits are negative (expenses), credits are positive (income)
            if "DR" in desc_type or "Debit" in desc_type:
                amount = -amount

            # Extract merchant name from continuation lines
            merchant_lines = []
            reference = ""
            for cont_line in block["continuation"]:
                # Skip SGD equivalent amount
                if re.match(r"^SGD\s+[\d,.]+", cont_line):
                    continue
                # Skip reference line (DD MON NNNN NNNNNNN)
                ref_match = re.match(r"^(\d{2}\s+\w{3}\s+\d{4}\s+\d+)", cont_line)
                if ref_match:
                    reference = ref_match.group(1)
                    continue
                merchant_lines.append(cont_line)

            raw_merchant = " ".join(merchant_lines)
            merchant = _clean_merchant_name(raw_merchant)

            # For entries without merchant lines (e.g. Interest Credit)
            if not merchant:
                merchant = desc_type

            parsed_date = datetime.strptime(
                f"{block['date'].strip()} {year}", "%d %b %Y"
            ).date()

            txn = Transaction(
                date=parsed_date,
                description=merchant,
                amount=amount,
                status="Sent",
                source_account="UOB FX+ 779-973-010-7",
                bank_description=merchant,
                reference=reference,
                note="",
                last_four="",
                name_on_card="",
                mercury_category="",
                timestamp="",
                original_currency="USD",
                cardholder_email="",
                account_label=account_key,
                account_display=account_config["label"],
            )
            transactions.append(txn)

    return transactions
