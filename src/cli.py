"""CLI entry point for the personal finance dashboard."""

import argparse
import os
import sys

from src.config import MERCHANT_OVERRIDES_FILE, OUTPUT_EXCEL_FILE
from src.correction_detector import learn_from_corrections
from src.csv_loader import load_all_statements
from src.transfer_detector import detect_transfers
from src.classifier import classify_transactions
from src.excel_writer import generate_excel
from src.merchant_overrides import load_overrides


def get_project_root():
    """Get the project root directory."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def cmd_process(args):
    """Process CSVs and generate/update the Excel output."""
    project_root = get_project_root()
    month_filter = args.month if hasattr(args, "month") else None

    print("Loading transactions...")
    transactions = load_all_statements(project_root, month_filter=month_filter)
    print(f"  Loaded {len(transactions)} transactions")

    print("Detecting transfers...")
    detect_transfers(transactions)
    transfers = [t for t in transactions if t.is_transfer]
    income = [t for t in transactions if t.is_income]
    expenses = [t for t in transactions if t.is_expense]
    print(f"  {len(expenses)} expenses, {len(transfers)} transfers, {len(income)} income")

    print("Classifying transactions...")
    classify_transactions(
        transactions,
        project_root,
        dry_run=args.dry_run,
        force_reclassify=args.force_reclassify,
    )

    classified = [t for t in expenses if t.category and t.category != "?"]
    unclassified = [t for t in expenses if not t.category or t.category == "?"]
    print(f"  {len(classified)} classified, {len(unclassified)} unclassified")

    if unclassified and args.dry_run:
        print("\n  Unclassified (would need Claude CLI):")
        for t in unclassified[:10]:
            print(f"    {t.date} | {t.description} | ${t.abs_amount:.2f} | {t.bank_description}")
        if len(unclassified) > 10:
            print(f"    ... and {len(unclassified) - 10} more")

    output_path = os.path.join(project_root, OUTPUT_EXCEL_FILE)
    print(f"\nGenerating Excel: {output_path}")
    generate_excel(transactions, output_path)
    print("Done!")


def cmd_learn(args):
    """Detect corrections from the Excel and update overrides, then reprocess."""
    project_root = get_project_root()

    excel_path = os.path.join(project_root, OUTPUT_EXCEL_FILE)
    if not os.path.exists(excel_path):
        print(f"Error: No Excel file found at {excel_path}")
        print("Run 'process' first to generate the initial output.")
        sys.exit(1)

    print("Scanning for corrections in Excel...")
    count = learn_from_corrections(project_root, excel_path)

    if count == 0:
        print("  No corrections found. Fill in the 'User Category Override' column")
        print("  with 'Category > Subcategory' (e.g., 'Food > Coffee') and re-run.")
        return

    print(f"\n  Applied {count} correction(s). Reprocessing...")

    # Reprocess with updated overrides
    args.dry_run = False
    args.force_reclassify = False
    args.month = None
    cmd_process(args)


def cmd_status(args):
    """Show status of overrides, cache, and months processed."""
    project_root = get_project_root()

    overrides_path = os.path.join(project_root, MERCHANT_OVERRIDES_FILE)
    overrides_data = load_overrides(overrides_path)
    overrides_count = len(overrides_data.get("overrides", {}))

    excel_path = os.path.join(project_root, OUTPUT_EXCEL_FILE)
    months = []
    if os.path.exists(excel_path):
        from openpyxl import load_workbook
        wb = load_workbook(excel_path, read_only=True)
        months = wb.sheetnames
        wb.close()

    print(f"Merchant overrides: {overrides_count}")
    print(f"Months processed: {', '.join(months) if months else 'none'}")

    if overrides_count > 0:
        print("\nOverrides:")
        for key, entry in overrides_data["overrides"].items():
            print(f"  {key}: {entry['category']} > {entry['subcategory']}")


def main():
    parser = argparse.ArgumentParser(
        description="Personal Finance Dashboard — Process Mercury Bank CSV exports"
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # process command
    process_parser = subparsers.add_parser("process", help="Process CSVs and generate Excel")
    process_parser.add_argument("--month", help="Process only this month (YYYY-MM format)")
    process_parser.add_argument("--dry-run", action="store_true",
                                help="Show classifications without calling Claude")
    process_parser.add_argument("--force-reclassify", action="store_true",
                                help="Ignore cache and re-classify all transactions")

    # learn command
    subparsers.add_parser("learn", help="Learn from Excel corrections and reprocess")

    # status command
    subparsers.add_parser("status", help="Show status of overrides and processed months")

    args = parser.parse_args()

    if args.command == "process":
        cmd_process(args)
    elif args.command == "learn":
        cmd_learn(args)
    elif args.command == "status":
        cmd_status(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
