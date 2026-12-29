#!/usr/bin/env python3
"""Prepare Nubank credit-card statement CSVs for Securo."""

from __future__ import annotations

import argparse
import csv
import hashlib
from collections import Counter
from decimal import Decimal
from pathlib import Path


def parse_amount(value: str) -> Decimal:
    value = value.strip().replace("R$", "").replace(" ", "")
    if "," in value and "." in value:
        value = value.replace(".", "").replace(",", ".")
    else:
        value = value.replace(",", ".")
    return Decimal(value).quantize(Decimal("0.01"))


def external_id(source_file: str, row_number: int, date: str, title: str, amount: str) -> str:
    raw = f"nubank|{source_file}|{row_number}|{date}|{title}|{amount}".encode()
    return "nubank-" + hashlib.sha256(raw).hexdigest()[:24]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=Path("migration/nubank_fatura"))
    parser.add_argument("--output-dir", type=Path, default=Path("migration/prepared/nubank"))
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    files = sorted(args.input_dir.glob("*.csv"))
    for path in files:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            for row_number, row in enumerate(reader, start=2):
                source_amount = parse_amount(row["amount"])
                # Nubank statement: positive = card purchase, negative =
                # payment/refund. Securo: negative = debit, positive = credit.
                securo_amount = -source_amount
                rows.append({
                    "date": row["date"].strip(),
                    "description": row["title"].strip().replace('"', "'"),
                    "amount": f"{securo_amount:.2f}",
                    "external_id": external_id(path.name, row_number, row["date"], row["title"], row["amount"]),
                    "source_file": path.name,
                    "source_row": str(row_number),
                    "source_amount": f"{source_amount:.2f}",
                })

    rows.sort(key=lambda row: (row["date"], row["source_file"], int(row["source_row"])))
    output = args.output_dir / "nubank_cartao_ciclos_2026.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["date", "description", "amount", "external_id"])
        writer.writeheader()
        writer.writerows({key: row[key] for key in writer.fieldnames} for row in rows)

    audit = args.output_dir / "nubank_cartao_ciclos_2026_audit.csv"
    with audit.open("w", encoding="utf-8", newline="") as file:
        fields = ["date", "description", "amount", "external_id", "source_file", "source_row", "source_amount"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    # Create one import-ready file per calendar month. The transaction date is
    # the statement date supplied by Nubank, so this keeps each upload small
    # without changing values, descriptions, or external IDs.
    monthly: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        month = row["date"][:7]
        monthly.setdefault(month, []).append(row)

    monthly_dir = args.output_dir / "by_month"
    monthly_dir.mkdir(parents=True, exist_ok=True)
    for month, month_rows in sorted(monthly.items()):
        month_output = monthly_dir / f"nubank_cartao_{month}.csv"
        with month_output.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=["date", "description", "amount", "external_id"])
            writer.writeheader()
            writer.writerows({key: row[key] for key in writer.fieldnames} for row in month_rows)

        month_audit = monthly_dir / f"nubank_cartao_{month}_audit.csv"
        with month_audit.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(month_rows)

    print(f"Files processed: {len(files)}")
    print(f"Rows written: {len(rows)}")
    print(f"Date range: {rows[0]['date']} to {rows[-1]['date']}")
    print(f"Purchases/debits: {sum(Decimal(r['amount']) < 0 for r in rows)}")
    print(f"Credits/refunds/payments: {sum(Decimal(r['amount']) > 0 for r in rows)}")
    print(f"Output: {output}")
    print(f"Audit: {audit}")
    print(f"Monthly files: {len(monthly)} in {monthly_dir}")
    for month, month_rows in sorted(monthly.items()):
        print(f"  {month}: {len(month_rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
