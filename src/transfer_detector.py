"""Rule-based detection of inter-account transfers and non-expense transactions."""

from src.transaction import Transaction


def detect_transfers(transactions: list[Transaction]) -> None:
    """Flag inter-account transfers on Transaction objects in-place.

    Transfers are shown in the Excel but excluded from expense totals.
    Also flags income transactions (positive amounts from clients).
    """
    for txn in transactions:
        _check_transfer(txn)
        _check_income(txn)


def _check_transfer(txn: Transaction) -> None:
    """Check if a transaction is an inter-account transfer."""
    bd = txn.bank_description.lower()
    desc = txn.description.lower()

    # Internal Mercury account transfers
    if "transfer between your mercury accounts" in bd:
        txn.is_transfer = True
        if "income tax jar" in desc or "tax jar" in desc:
            txn.transfer_label = "Tax Jar"
        else:
            txn.transfer_label = "Internal Transfer"
        return

    # Mercury Send Money (salary, joint transfers)
    if "send money transaction initiated on mercury" in bd:
        # IBKR transactions flow to classifier as Investment > Stocks_DJ
        if "ibkr" in desc or "interactive" in desc:
            return
        txn.is_transfer = True
        if "joint" in desc.lower():
            txn.transfer_label = "Joint Transfer"
        elif "salary" in txn.note.lower() or "distribution" in txn.note.lower():
            txn.transfer_label = "Salary/Distribution"
        else:
            txn.transfer_label = "Mercury Send"
        return

    # Credit card autopay
    if "io autopay" in bd:
        txn.is_transfer = True
        txn.transfer_label = "Credit Card Autopay"
        return

    # Income Tax Jar (also check description directly)
    if "income tax jar" in desc:
        txn.is_transfer = True
        txn.transfer_label = "Tax Jar"
        return

    # Savings interest
    if "savings interest" in desc or "interest payment" in bd:
        txn.is_transfer = True
        txn.transfer_label = "Interest"
        return

    # Mercury cashback
    if "cashback" in desc.lower() or "mercury io cashback" in desc.lower():
        txn.is_transfer = True
        txn.transfer_label = "Cashback"
        return

    # Expense reimbursement from company to personal
    if "expense reimbursement" in bd.lower():
        txn.is_transfer = True
        txn.transfer_label = "Expense Reimbursement"
        return


def _check_income(txn: Transaction) -> None:
    """Flag positive amounts as income (if not already flagged as transfer)."""
    if txn.is_transfer:
        return
    if txn.amount > 0:
        txn.is_income = True
