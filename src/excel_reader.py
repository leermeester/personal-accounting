"""Read back existing Excel file for correction detection."""

import os

from openpyxl import load_workbook


def read_corrections(excel_path: str) -> list[dict]:
    """Read user corrections from the 'User Category Override' column.

    Scans all monthly tabs for rows where column H (User Category Override) is non-empty.

    Returns:
        List of dicts with keys: bank_description, category, subcategory, account_display
    """
    if not os.path.exists(excel_path):
        return []

    wb = load_workbook(excel_path, read_only=True)
    corrections = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]

        for row in ws.iter_rows(min_row=1, max_row=ws.max_row, values_only=False):
            # Find rows with an override in column H (index 7)
            if len(row) < 8:
                continue

            override_cell = row[7]  # Column H = User Category Override
            if not override_cell.value or not isinstance(override_cell.value, str):
                continue

            override_value = override_cell.value.strip()
            if not override_value or ">" not in override_value:
                continue

            # Parse "Category > Subcategory"
            parts = override_value.split(">", 1)
            if len(parts) != 2:
                continue

            category = parts[0].strip()
            subcategory = parts[1].strip()

            # Get the bank description from column G (index 6)
            bank_desc_cell = row[6]
            bank_description = bank_desc_cell.value if bank_desc_cell.value else ""

            # Get account from column D (index 3)
            account_cell = row[3]
            account_display = account_cell.value if account_cell.value else ""

            if bank_description:
                corrections.append({
                    "bank_description": str(bank_description).strip(),
                    "category": category,
                    "subcategory": subcategory,
                    "account_display": str(account_display).strip(),
                })

    wb.close()
    return corrections
