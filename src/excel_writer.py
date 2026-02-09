"""Generate and update the rolling Excel output file."""

import os
from collections import defaultdict

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side, numbers
from openpyxl.utils import get_column_letter

from src.config import (
    ACCOUNTS,
    CATEGORY_STRUCTURE,
    COMPANY_TAX_RESERVE_RATE,
    MONTHLY_BUDGET,
    NO_BUDGET_CATEGORIES,
)
from src.transaction import Transaction

# Styles
TITLE_FONT = Font(bold=True, size=14)
SECTION_FONT = Font(bold=True, size=12)
SUBSECTION_FONT = Font(bold=True, size=10)
SUBTOTAL_FONT = Font(bold=True, size=10)
HEADER_FONT = Font(bold=True, size=10)
NORMAL_FONT = Font(size=10)

SUBTOTAL_FILL = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
SECTION_FILL = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_FONT_WHITE = Font(bold=True, size=10, color="FFFFFF")

CURRENCY_FORMAT = '#,##0.00;[Red]-#,##0.00'
THIN_BORDER_BOTTOM = Border(bottom=Side(style="thin"))
DOUBLE_BORDER = Border(top=Side(style="double"), bottom=Side(style="double"))

# Summary table layout
SUMMARY_ACCOUNTS = [(k, v["label"]) for k, v in ACCOUNTS.items()]
SUMMARY_COL_LABEL = 1  # Column A: category/subcategory labels
SUMMARY_COL_START = 2  # Column B: first account
SUMMARY_COL_BUDGET = 2 + len(SUMMARY_ACCOUNTS)      # Column E: Budget
SUMMARY_COL_ACTUAL = 2 + len(SUMMARY_ACCOUNTS) + 1  # Column F: Actual
SUMMARY_COL_DIFF = 2 + len(SUMMARY_ACCOUNTS) + 2    # Column G: Difference
SUMMARY_COL_LAST = SUMMARY_COL_DIFF

# Column layout
COLUMNS = ["Date", "Description", "Amount", "Account", "Category", "Subcategory", "Bank Description", "User Category Override"]
COL_WIDTHS = [12, 30, 14, 16, 16, 22, 30, 24]


def _write_summary_table(
    ws, start_row: int, expenses: list[Transaction], income: list[Transaction]
) -> int:
    """Write a category/subcategory x account pivot table with budget tracking.

    Returns the next available row after the summary.
    """
    row = start_row
    right_align = Alignment(horizontal="right")

    # Pre-compute: totals[category][subcategory][account_label] = sum of amounts
    totals = {}
    for cat, subs in CATEGORY_STRUCTURE.items():
        totals[cat] = {sub: defaultdict(float) for sub in subs}

    for txn in expenses:
        if txn.category in totals and txn.subcategory in totals.get(txn.category, {}):
            totals[txn.category][txn.subcategory][txn.account_label] += txn.amount

    # Summary title
    ws.cell(row=row, column=1, value="SPENDING SUMMARY").font = TITLE_FONT
    row += 1

    # Header row
    for i, (_, acct_name) in enumerate(SUMMARY_ACCOUNTS):
        cell = ws.cell(row=row, column=SUMMARY_COL_START + i, value=acct_name)
        cell.font = HEADER_FONT_WHITE
        cell.fill = HEADER_FILL
        cell.alignment = right_align
    for col, label in [
        (SUMMARY_COL_BUDGET, "Budget"),
        (SUMMARY_COL_ACTUAL, "Actual"),
        (SUMMARY_COL_DIFF, "Difference"),
    ]:
        cell = ws.cell(row=row, column=col, value=label)
        cell.font = HEADER_FONT_WHITE
        cell.fill = HEADER_FILL
        cell.alignment = right_align
    ws.cell(row=row, column=SUMMARY_COL_LABEL).fill = HEADER_FILL
    row += 1

    # Column letters for formula references
    first_acct_col = get_column_letter(SUMMARY_COL_START)
    last_acct_col = get_column_letter(SUMMARY_COL_START + len(SUMMARY_ACCOUNTS) - 1)
    budget_col_letter = get_column_letter(SUMMARY_COL_BUDGET)
    actual_col_letter = get_column_letter(SUMMARY_COL_ACTUAL)
    diff_col_letter = get_column_letter(SUMMARY_COL_DIFF)

    # Row tracking for formulas
    subtotal_rows = []       # category subtotal row numbers (for grand total)
    first_data_row = None    # first subcategory row (for conditional formatting range)

    for category, subcategories in CATEGORY_STRUCTURE.items():
        is_no_budget = category in NO_BUDGET_CATEGORIES

        # Category header
        ws.cell(row=row, column=SUMMARY_COL_LABEL, value=category.upper()).font = SECTION_FONT
        for col in range(SUMMARY_COL_LABEL, SUMMARY_COL_LAST + 1):
            ws.cell(row=row, column=col).fill = SECTION_FILL
        row += 1

        first_sub_row = row  # first subcategory row in this category

        for sub in subcategories:
            sub_data = totals[category][sub]

            # Always show the row (even if no spending)
            ws.cell(row=row, column=SUMMARY_COL_LABEL, value=f"  {sub}").font = NORMAL_FONT
            if first_data_row is None:
                first_data_row = row

            # Write raw per-account values
            for i, (acct_key, _) in enumerate(SUMMARY_ACCOUNTS):
                col = SUMMARY_COL_START + i
                val = sub_data.get(acct_key, 0.0)
                if val != 0.0:
                    cell = ws.cell(row=row, column=col, value=val)
                    cell.number_format = CURRENCY_FORMAT
                    cell.font = NORMAL_FONT
                    cell.alignment = right_align

            # Actual column: =SUM(B{row}:E{row})
            cell = ws.cell(
                row=row, column=SUMMARY_COL_ACTUAL,
                value=f"=SUM({first_acct_col}{row}:{last_acct_col}{row})",
            )
            cell.number_format = CURRENCY_FORMAT
            cell.font = NORMAL_FONT
            cell.alignment = right_align

            # Budget and Difference columns
            budget_val = MONTHLY_BUDGET.get((category, sub))
            if budget_val is not None and not is_no_budget:
                cell = ws.cell(row=row, column=SUMMARY_COL_BUDGET, value=budget_val)
                cell.number_format = CURRENCY_FORMAT
                cell.font = NORMAL_FONT
                cell.alignment = right_align

                # Difference: =Budget-ABS(Actual)
                cell = ws.cell(
                    row=row, column=SUMMARY_COL_DIFF,
                    value=f"={budget_col_letter}{row}-ABS({actual_col_letter}{row})",
                )
                cell.number_format = CURRENCY_FORMAT
                cell.font = NORMAL_FONT
                cell.alignment = right_align

            row += 1

        last_sub_row = row - 1  # last subcategory row in this category

        # Category subtotal row — all formulas
        ws.cell(row=row, column=SUMMARY_COL_LABEL, value="  Subtotal").font = SUBTOTAL_FONT

        for i in range(len(SUMMARY_ACCOUNTS)):
            col = SUMMARY_COL_START + i
            cl = get_column_letter(col)
            cell = ws.cell(
                row=row, column=col,
                value=f"=SUM({cl}{first_sub_row}:{cl}{last_sub_row})",
            )
            cell.number_format = CURRENCY_FORMAT
            cell.font = SUBTOTAL_FONT
            cell.alignment = right_align

        # Subtotal: Actual
        cell = ws.cell(
            row=row, column=SUMMARY_COL_ACTUAL,
            value=f"=SUM({actual_col_letter}{first_sub_row}:{actual_col_letter}{last_sub_row})",
        )
        cell.number_format = CURRENCY_FORMAT
        cell.font = SUBTOTAL_FONT
        cell.alignment = right_align

        # Subtotal: Budget and Difference
        if not is_no_budget:
            cell = ws.cell(
                row=row, column=SUMMARY_COL_BUDGET,
                value=f"=SUM({budget_col_letter}{first_sub_row}:{budget_col_letter}{last_sub_row})",
            )
            cell.number_format = CURRENCY_FORMAT
            cell.font = SUBTOTAL_FONT
            cell.alignment = right_align

            cell = ws.cell(
                row=row, column=SUMMARY_COL_DIFF,
                value=f"={budget_col_letter}{row}-ABS({actual_col_letter}{row})",
            )
            cell.number_format = CURRENCY_FORMAT
            cell.font = Font(bold=True, size=10)
            cell.alignment = right_align

        for col in range(SUMMARY_COL_LABEL, SUMMARY_COL_LAST + 1):
            ws.cell(row=row, column=col).fill = SUBTOTAL_FILL
        subtotal_rows.append(row)
        row += 2  # Blank row between categories

    # Grand total row — formulas referencing category subtotal rows
    grand_total_row = row
    ws.cell(row=row, column=SUMMARY_COL_LABEL, value="GRAND TOTAL").font = Font(bold=True, size=12)

    for i in range(len(SUMMARY_ACCOUNTS)):
        col = SUMMARY_COL_START + i
        cl = get_column_letter(col)
        refs = ",".join(f"{cl}{r}" for r in subtotal_rows)
        cell = ws.cell(row=row, column=col, value=f"=SUM({refs})")
        cell.number_format = CURRENCY_FORMAT
        cell.font = Font(bold=True, size=12)
        cell.alignment = right_align

    actual_refs = ",".join(f"{actual_col_letter}{r}" for r in subtotal_rows)
    cell = ws.cell(row=row, column=SUMMARY_COL_ACTUAL, value=f"=SUM({actual_refs})")
    cell.number_format = CURRENCY_FORMAT
    cell.font = Font(bold=True, size=12)
    cell.alignment = right_align

    budget_refs = ",".join(f"{budget_col_letter}{r}" for r in subtotal_rows)
    cell = ws.cell(row=row, column=SUMMARY_COL_BUDGET, value=f"=SUM({budget_refs})")
    cell.number_format = CURRENCY_FORMAT
    cell.font = Font(bold=True, size=12)
    cell.alignment = right_align

    cell = ws.cell(
        row=row, column=SUMMARY_COL_DIFF,
        value=f"={budget_col_letter}{row}-ABS({actual_col_letter}{row})",
    )
    cell.number_format = CURRENCY_FORMAT
    cell.font = Font(bold=True, size=12)
    cell.alignment = right_align

    for col in range(SUMMARY_COL_LABEL, SUMMARY_COL_LAST + 1):
        ws.cell(row=row, column=col).border = DOUBLE_BORDER
    row += 2

    # Company income & tax reserve in summary
    company_income = [t for t in income if t.account_label == "dj-company"]
    if company_income:
        company_col = SUMMARY_COL_START + next(
            i for i, (k, _) in enumerate(SUMMARY_ACCOUNTS) if k == "dj-company"
        )
        company_col_letter = get_column_letter(company_col)

        # Write individual income amounts
        income_start_row = row + 1  # first income txn row (after header)
        ws.cell(row=row, column=SUMMARY_COL_LABEL, value="COMPANY INCOME").font = SECTION_FONT
        row += 1
        for txn in company_income:
            cell = ws.cell(row=row, column=company_col, value=txn.amount)
            cell.number_format = CURRENCY_FORMAT
            cell.font = NORMAL_FONT
            cell.alignment = right_align
            ws.cell(row=row, column=SUMMARY_COL_LABEL, value=f"  {txn.description}").font = NORMAL_FONT
            row += 1
        income_end_row = row - 1

        # Income total formula
        income_total_row = row
        ws.cell(row=row, column=SUMMARY_COL_LABEL, value="  Total").font = SUBTOTAL_FONT
        cell = ws.cell(
            row=row, column=company_col,
            value=f"=SUM({company_col_letter}{income_start_row}:{company_col_letter}{income_end_row})",
        )
        cell.number_format = CURRENCY_FORMAT
        cell.font = SUBTOTAL_FONT
        cell.alignment = right_align
        cell = ws.cell(
            row=row, column=SUMMARY_COL_ACTUAL,
            value=f"={company_col_letter}{row}",
        )
        cell.number_format = CURRENCY_FORMAT
        cell.font = SUBTOTAL_FONT
        cell.alignment = right_align
        row += 1

        # Tax reserve formula
        ws.cell(row=row, column=SUMMARY_COL_LABEL, value="  40% Tax Reserve").font = SUBTOTAL_FONT
        cell = ws.cell(
            row=row, column=company_col,
            value=f"={company_col_letter}{income_total_row}*{COMPANY_TAX_RESERVE_RATE}",
        )
        cell.number_format = CURRENCY_FORMAT
        cell.font = SUBTOTAL_FONT
        cell.alignment = right_align
        cell = ws.cell(
            row=row, column=SUMMARY_COL_ACTUAL,
            value=f"={actual_col_letter}{income_total_row}*{COMPANY_TAX_RESERVE_RATE}",
        )
        cell.number_format = CURRENCY_FORMAT
        cell.font = SUBTOTAL_FONT
        cell.alignment = right_align
        row += 2

    # Conditional formatting for Difference column (green >= 0, red < 0)
    if first_data_row:
        diff_range = f"{diff_col_letter}{first_data_row}:{diff_col_letter}{grand_total_row}"
        ws.conditional_formatting.add(
            diff_range,
            CellIsRule(operator="greaterThanOrEqual", formula=["0"], font=Font(color="006100")),
        )
        ws.conditional_formatting.add(
            diff_range,
            CellIsRule(operator="lessThan", formula=["0"], font=Font(color="9C0006")),
        )

    row += 1  # Extra blank row before detail view
    return row


def generate_excel(
    transactions: list[Transaction],
    output_path: str,
) -> None:
    """Generate or update the rolling Excel file.

    Creates/overwrites tabs for each month present in transactions.
    Preserves tabs for months not in the current batch.
    """
    # Group transactions by month
    by_month = defaultdict(list)
    for txn in transactions:
        by_month[txn.month_display].append(txn)

    # Load existing workbook or create new one
    if os.path.exists(output_path):
        wb = load_workbook(output_path)
    else:
        wb = Workbook()
        # Remove default sheet
        if "Sheet" in wb.sheetnames:
            del wb["Sheet"]

    # Process each month
    for month_display, month_txns in sorted(by_month.items(), key=lambda x: x[1][0].date):
        # Remove existing tab for this month if present
        if month_display in wb.sheetnames:
            del wb[month_display]

        ws = wb.create_sheet(title=month_display)
        _write_month_tab(ws, month_display, month_txns)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    wb.save(output_path)


def _write_month_tab(ws, month_display: str, transactions: list[Transaction]) -> None:
    """Write a single monthly tab with combined + per-account views."""
    row = 1

    # Set column widths
    for i, width in enumerate(COL_WIDTHS, 1):
        ws.column_dimensions[get_column_letter(i)].width = width

    # Separate expenses, transfers, income (used by both summary and detail views)
    expenses = [t for t in transactions if t.is_expense and t.category]
    transfers = [t for t in transactions if t.is_transfer]
    income = [t for t in transactions if t.is_income]

    # Title
    ws.cell(row=row, column=1, value=month_display).font = TITLE_FONT
    row += 2

    # === SUMMARY TABLE ===
    row = _write_summary_table(ws, row, expenses, income)

    # === COMBINED HOUSEHOLD VIEW ===
    ws.cell(row=row, column=1, value="COMBINED HOUSEHOLD VIEW").font = SECTION_FONT
    row += 1

    row = _write_headers(ws, row)
    row += 1

    # Write categorized expenses with formula-based subtotals
    section_subtotal_rows = []  # for grand total formula

    for category, subcategories in CATEGORY_STRUCTURE.items():
        cat_txns = [t for t in expenses if t.category == category]
        if not cat_txns:
            continue

        # Section header
        ws.cell(row=row, column=1, value=category.upper()).font = SECTION_FONT
        for col in range(1, len(COLUMNS) + 1):
            ws.cell(row=row, column=col).fill = SECTION_FILL
        row += 1

        sub_subtotal_rows = []  # for section subtotal formula

        for sub in subcategories:
            sub_txns = [t for t in cat_txns if t.subcategory == sub]
            if not sub_txns:
                continue

            # Write transactions for this subcategory
            txn_start_row = row
            for txn in sorted(sub_txns, key=lambda t: t.date):
                _write_txn_row(ws, row, txn)
                row += 1
            txn_end_row = row - 1

            # Subcategory subtotal — always shown, formula-based
            ws.cell(row=row, column=2, value=f"  {sub} subtotal").font = SUBTOTAL_FONT
            ws.cell(row=row, column=3, value=f"=SUM(C{txn_start_row}:C{txn_end_row})").font = SUBTOTAL_FONT
            ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
            for col in range(1, len(COLUMNS) + 1):
                ws.cell(row=row, column=col).fill = SUBTOTAL_FILL
            sub_subtotal_rows.append(row)
            row += 1

        # Section subtotal — formula referencing subcategory subtotals
        refs = ",".join(f"C{r}" for r in sub_subtotal_rows)
        ws.cell(row=row, column=2, value=f"{category} SUBTOTAL").font = Font(bold=True, size=11)
        ws.cell(row=row, column=3, value=f"=SUM({refs})").font = Font(bold=True, size=11)
        ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
        for col in range(1, len(COLUMNS) + 1):
            ws.cell(row=row, column=col).fill = SUBTOTAL_FILL
            ws.cell(row=row, column=col).border = THIN_BORDER_BOTTOM
        section_subtotal_rows.append(row)
        row += 1
        row += 1  # Blank row between sections

    # Uncategorized expenses
    uncategorized = [t for t in expenses if not t.category or t.category == "?"]
    if uncategorized:
        ws.cell(row=row, column=1, value="UNCATEGORIZED").font = SECTION_FONT
        for col in range(1, len(COLUMNS) + 1):
            ws.cell(row=row, column=col).fill = SECTION_FILL
        row += 1
        uncat_start_row = row
        for txn in sorted(uncategorized, key=lambda t: t.date):
            _write_txn_row(ws, row, txn)
            row += 1
        uncat_end_row = row - 1

        # Uncategorized subtotal
        ws.cell(row=row, column=2, value="UNCATEGORIZED SUBTOTAL").font = SUBTOTAL_FONT
        ws.cell(row=row, column=3, value=f"=SUM(C{uncat_start_row}:C{uncat_end_row})").font = SUBTOTAL_FONT
        ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
        for col in range(1, len(COLUMNS) + 1):
            ws.cell(row=row, column=col).fill = SUBTOTAL_FILL
        section_subtotal_rows.append(row)
        row += 1
        row += 1

    # Grand total — formula referencing section subtotals
    row += 1
    ws.cell(row=row, column=2, value="GRAND TOTAL").font = Font(bold=True, size=12)
    if section_subtotal_rows:
        refs = ",".join(f"C{r}" for r in section_subtotal_rows)
        ws.cell(row=row, column=3, value=f"=SUM({refs})").font = Font(bold=True, size=12)
    ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
    for col in range(1, len(COLUMNS) + 1):
        ws.cell(row=row, column=col).border = Border(
            top=Side(style="double"), bottom=Side(style="double")
        )
    row += 2

    # === TRANSFERS SECTION ===
    if transfers:
        ws.cell(row=row, column=1, value="INTER-ACCOUNT TRANSFERS (not counted in totals)").font = SECTION_FONT
        row += 1
        row = _write_headers(ws, row)
        row += 1
        for txn in sorted(transfers, key=lambda t: t.date, reverse=True):
            ws.cell(row=row, column=1, value=txn.date.strftime("%m/%d"))
            ws.cell(row=row, column=2, value=txn.description).font = NORMAL_FONT
            ws.cell(row=row, column=3, value=txn.amount).number_format = CURRENCY_FORMAT
            ws.cell(row=row, column=4, value=txn.account_display).font = NORMAL_FONT
            ws.cell(row=row, column=5, value=txn.transfer_label).font = NORMAL_FONT
            ws.cell(row=row, column=7, value=txn.bank_description).font = NORMAL_FONT
            row += 1
        row += 1

    # === COMPANY INCOME & TAX RESERVE ===
    company_income = [t for t in income if t.account_label == "dj-company"]
    if company_income:
        ws.cell(row=row, column=1, value="COMPANY INCOME & TAX RESERVE").font = SECTION_FONT
        row += 1
        income_start_row = row
        for txn in company_income:
            ws.cell(row=row, column=1, value=txn.date.strftime("%m/%d"))
            ws.cell(row=row, column=2, value=txn.description).font = NORMAL_FONT
            ws.cell(row=row, column=3, value=txn.amount).number_format = CURRENCY_FORMAT
            ws.cell(row=row, column=7, value=txn.bank_description).font = NORMAL_FONT
            row += 1
        income_end_row = row - 1

        row += 1
        income_total_row = row
        ws.cell(row=row, column=2, value="Total Company Income").font = SUBTOTAL_FONT
        ws.cell(row=row, column=3, value=f"=SUM(C{income_start_row}:C{income_end_row})").font = SUBTOTAL_FONT
        ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
        row += 1

        ws.cell(row=row, column=2, value="40% Tax Reserve").font = SUBTOTAL_FONT
        ws.cell(row=row, column=3, value=f"=C{income_total_row}*{COMPANY_TAX_RESERVE_RATE}").font = SUBTOTAL_FONT
        ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
        row += 2

    # === PER-ACCOUNT BREAKDOWNS ===
    account_labels = list(ACCOUNTS.keys())
    account_names = {k: v["label"].upper() for k, v in ACCOUNTS.items()}

    for acct_key in account_labels:
        acct_expenses = [t for t in expenses if t.account_label == acct_key]
        if not acct_expenses:
            continue

        acct_name = account_names[acct_key]
        ws.cell(row=row, column=1, value=f"— {acct_name} BREAKDOWN —").font = SECTION_FONT
        row += 1
        row = _write_headers(ws, row)
        row += 1

        cat_subtotal_rows = []  # for account total formula

        for category, subcategories in CATEGORY_STRUCTURE.items():
            cat_txns = [t for t in acct_expenses if t.category == category]
            if not cat_txns:
                continue

            ws.cell(row=row, column=1, value=category).font = SUBSECTION_FONT
            row += 1

            cat_txn_start_row = row
            for sub in subcategories:
                sub_txns = [t for t in cat_txns if t.subcategory == sub]
                if not sub_txns:
                    continue
                for txn in sorted(sub_txns, key=lambda t: t.date):
                    _write_txn_row(ws, row, txn)
                    row += 1
            cat_txn_end_row = row - 1

            # Category subtotal for this account — formula
            ws.cell(row=row, column=2, value=f"{category} subtotal").font = SUBTOTAL_FONT
            ws.cell(row=row, column=3, value=f"=SUM(C{cat_txn_start_row}:C{cat_txn_end_row})").font = SUBTOTAL_FONT
            ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
            for col in range(1, len(COLUMNS) + 1):
                ws.cell(row=row, column=col).fill = SUBTOTAL_FILL
            cat_subtotal_rows.append(row)
            row += 1

        # Account total — formula referencing category subtotals
        ws.cell(row=row, column=2, value=f"{acct_name} TOTAL").font = Font(bold=True, size=11)
        if cat_subtotal_rows:
            refs = ",".join(f"C{r}" for r in cat_subtotal_rows)
            ws.cell(row=row, column=3, value=f"=SUM({refs})").font = Font(bold=True, size=11)
        ws.cell(row=row, column=3).number_format = CURRENCY_FORMAT
        for col in range(1, len(COLUMNS) + 1):
            ws.cell(row=row, column=col).border = THIN_BORDER_BOTTOM
        row += 2

    # Freeze panes at top-left (no fixed freeze since summary length varies)
    ws.freeze_panes = "A2"


def _write_headers(ws, row: int) -> int:
    """Write column headers at the given row. Returns the row number used."""
    for col, header in enumerate(COLUMNS, 1):
        cell = ws.cell(row=row, column=col, value=header)
        cell.font = HEADER_FONT_WHITE
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center")
    return row


def _write_txn_row(ws, row: int, txn: Transaction) -> None:
    """Write a single transaction row."""
    ws.cell(row=row, column=1, value=txn.date.strftime("%m/%d")).font = NORMAL_FONT
    ws.cell(row=row, column=2, value=txn.description).font = NORMAL_FONT
    ws.cell(row=row, column=3, value=txn.amount).number_format = CURRENCY_FORMAT
    ws.cell(row=row, column=3).font = NORMAL_FONT
    ws.cell(row=row, column=4, value=txn.account_display).font = NORMAL_FONT
    ws.cell(row=row, column=5, value=txn.category).font = NORMAL_FONT
    ws.cell(row=row, column=6, value=txn.subcategory).font = NORMAL_FONT
    ws.cell(row=row, column=7, value=txn.bank_description).font = NORMAL_FONT
    # Column 8 (User Category Override) is left blank for user input
