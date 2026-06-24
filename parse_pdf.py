"""
Parses a T-Mobile bill PDF using the "THIS BILL SUMMARY" table.

Returns a tuple:
  (
    per_line:  { "5133286311": { plan, equipment, services, one_time } },
    account:   { plan, equipment, services, one_time }   # shared account-level charges
  )

The summary table on page 2 has columns:
  Line | Type | Plans | Equipment | Services | One-time charges | Total
"""

import re
import pdfplumber
from pathlib import Path


_PHONE_RE = re.compile(r'\((\d{3})\)\s*(\d{3})-(\d{4})')
_AMOUNT_RE = re.compile(r'\$([\d,]+\.\d{2})')


def _normalize_phone(m: re.Match) -> str:
    return m.group(1) + m.group(2) + m.group(3)


def _parse_amount(text: str) -> float:
    m = _AMOUNT_RE.search(text)
    return float(m.group(1).replace(",", "")) if m else 0.0


def _empty_charges() -> dict[str, float]:
    return {"plan": 0.0, "equipment": 0.0, "services": 0.0, "one_time": 0.0}


def _parse_summary_line(line: str) -> dict[str, float] | None:
    """
    Parse a row from the bill summary table.
    Format (after stripping phone/account prefix):
      Voice $51.61 $32.30 - $11.71 $95.62
    Columns: Type | Plans | Equipment | Services | One-time | Total
    We capture all dollar amounts in order and map to categories.
    """
    amounts = _AMOUNT_RE.findall(line)
    if not amounts:
        return None

    values = [float(a.replace(",", "")) for a in amounts]

    # The last amount is the Total — skip it
    # Remaining amounts map to: plan, equipment, services, one_time
    # (dashes are omitted by the regex so missing columns just shift left)
    # We determine positions by counting non-dash tokens between Type and Total
    charges = _empty_charges()
    cats = ["plan", "equipment", "services", "one_time"]

    # Strip type word (Voice/Data/Account) and total (last amount) from line
    # then match amounts to categories in order
    # Since dashes ("-") don't appear as amounts, we need another approach:
    # split on whitespace, find tokens that are "$X.XX" or "-", map to columns
    tokens = line.split()
    col_tokens = []
    recording = False
    for tok in tokens:
        if re.match(r'^(Voice|Data|Account)$', tok, re.I):
            recording = True
            continue
        if recording:
            if re.match(r'^\$[\d,]+\.\d{2}$', tok) or tok == '-':
                col_tokens.append(tok)

    # col_tokens should be [plan, equipment, services, one_time, total]
    if len(col_tokens) < 1:
        return None

    data_tokens = col_tokens[:-1]  # drop the total
    for i, cat in enumerate(cats):
        if i < len(data_tokens) and data_tokens[i] != '-':
            charges[cat] = float(data_tokens[i].lstrip('$').replace(',', ''))

    return charges


def parse_bill(pdf_path: str | Path) -> tuple[dict, dict]:
    """
    Returns (per_line_charges, totals).
    per_line_charges: { phone_digits: { plan, equipment, services, one_time } }
    totals:           { plan, equipment, services, one_time } — whole-bill totals row
    """
    per_line: dict[str, dict] = {}
    account_charges = _empty_charges()
    totals = _empty_charges()

    with pdfplumber.open(pdf_path) as pdf:
        in_summary = False
        past_header = False

        for page in pdf.pages:
            text = page.extract_text() or ""
            for line in text.splitlines():
                stripped = line.strip()

                if "THIS BILL SUMMARY" in stripped:
                    in_summary = True
                    past_header = False
                    continue

                if not in_summary:
                    continue

                # Skip the header row
                if "Line" in stripped and "Type" in stripped and "Plans" in stripped:
                    past_header = True
                    continue

                if not past_header:
                    continue

                # Stop after the summary table (next major section)
                if stripped.startswith("DETAILED CHARGES"):
                    in_summary = False
                    break

                # Totals row — format: "Totals $345.16 $85.43 $0.00 $11.71 $442.30"
                if stripped.startswith("Totals"):
                    amounts = _AMOUNT_RE.findall(stripped)
                    if len(amounts) >= 5:
                        cats = ["plan", "equipment", "services", "one_time"]
                        for i, cat in enumerate(cats):
                            totals[cat] = float(amounts[i].replace(",", ""))
                    continue

                # Account-level row — skip, handled via totals
                if stripped.startswith("Account"):
                    continue

                # Per-line row
                phone_match = _PHONE_RE.search(stripped)
                if phone_match:
                    phone = _normalize_phone(phone_match)
                    charges = _parse_summary_line(stripped)
                    if charges:
                        per_line[phone] = charges

    return per_line, totals


def debug_print(pdf_path: str | Path) -> None:
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            print(f"\n{'='*60}\nPAGE {i + 1}\n{'='*60}")
            print(page.extract_text() or "(no text)")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python parse_pdf.py <bill.pdf> [--debug]")
        sys.exit(1)

    path = sys.argv[1]
    if "--debug" in sys.argv:
        debug_print(path)
    else:
        per_line, totals = parse_bill(path)
        n = len(per_line)
        equal_plan = totals["plan"] / n if n else 0
        print(f"\nBill totals: plan=${totals['plan']:.2f} equip=${totals['equipment']:.2f} "
              f"svc=${totals['services']:.2f} once={totals['one_time']:.2f}")
        print(f"Equal plan share per line (÷{n}): ${equal_plan:.2f}")
        print(f"\nPer-line charges (plan replaced with equal share):")
        for phone, charges in per_line.items():
            line_total = equal_plan + charges["equipment"] + charges["services"] + charges["one_time"]
            print(f"\n  {phone}:")
            print(f"    {'plan (equal)':14s}: ${equal_plan:.2f}")
            for cat in ["equipment", "services", "one_time"]:
                if charges[cat] > 0:
                    print(f"    {cat:14s}: ${charges[cat]:.2f}")
            print(f"    {'TOTAL':14s}: ${line_total:.2f}")
