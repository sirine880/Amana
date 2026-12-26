"""Read a receipt with fixed rules. Free, works offline, but only on PDFs with text."""

import re
from datetime import date

AMOUNT = re.compile(r"\btotal(?:\s+ttc)?\b\D{0,12}(\d[\d ]*(?:[.,]\d{1,3})?)", re.IGNORECASE)
DAY = re.compile(r"\b(?:(\d{4})-(\d{2})-(\d{2})|(\d{2})/(\d{2})/(\d{4}))\b")
VENDOR = re.compile(r"^\s*(?:vendor|fournisseur|seller)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
NUMBER = re.compile(r"\b(?:receipt|invoice|facture|re[cç]u)\s*(?:no|n°|num)\.?\s*:?\s*([\w/-]+)", re.IGNORECASE)


def read(text):
    """Find the total, date, vendor and number. A missing value is left out."""
    found = {}
    # The last total on a receipt is the one after tax and discounts.
    if amounts := AMOUNT.findall(text):
        dinars, _, decimals = amounts[-1].replace(" ", "").replace(",", ".").partition(".")
        found["amount_millimes"] = int(dinars) * 1000 + int(decimals.ljust(3, "0") or 0)
    if match := DAY.search(text):
        year, month, day, day_fr, month_fr, year_fr = match.groups()
        try:
            found["receipt_date"] = date(
                int(year or year_fr), int(month or month_fr), int(day or day_fr)
            ).isoformat()
        except ValueError:
            pass  # an impossible date is treated as not legible
    if match := VENDOR.search(text):
        found["vendor"] = match[1].strip()[:160]
    if match := NUMBER.search(text):
        found["receipt_number"] = match[1][:60]
    return found
