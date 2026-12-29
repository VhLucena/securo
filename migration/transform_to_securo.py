#!/usr/bin/env python3
"""Convert the personal budget workbooks in this directory to Securo CSV.

The source workbooks use a sheet named ``Dados`` with these columns:
Mes, Data, Descrição, Categoria, Valor

The generated ``securo_transactions.csv`` contains the fields understood by
Securo's CSV importer: date, description, amount, category.

Exact duplicate rows are treated as overlapping source records and are kept
only once. The removed rows are written to ``duplicate_candidates.csv``.
Because the source has no account column, all rows stay in one recommended
consolidated import file. Account markers and likely transfers/investment
movements are written to ``review_transactions.csv`` rather than being split
automatically.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import sys
import unicodedata
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET


NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkgrel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def normalize_key(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", value.strip().casefold())


def cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    value = cell.find("main:v", NS)
    text = "" if value is None or value.text is None else value.text
    if cell.attrib.get("t") == "s" and text:
        return shared_strings[int(text)]
    if cell.attrib.get("t") == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//main:t", NS))
    return text


def column_index(cell_reference: str) -> int:
    """Convert an Excel cell reference such as C23 to a zero-based column."""
    letters = re.match(r"[A-Z]+", cell_reference.upper())
    if not letters:
        raise ValueError(f"invalid cell reference {cell_reference!r}")
    index = 0
    for letter in letters.group(0):
        index = index * 26 + ord(letter) - ord("A") + 1
    return index - 1


def worksheet_target(workbook: ET.Element, rels: dict[str, str], name: str) -> str:
    for sheet in workbook.findall("main:sheets/main:sheet", NS):
        if sheet.attrib.get("name") != name:
            continue
        rel_id = sheet.attrib["{" + NS["rel"] + "}id"]
        target = rels[rel_id]
        return target if target.startswith("xl/") else "xl/" + target
    raise KeyError(f"sheet {name!r} not found")


def read_dados(path: Path) -> list[tuple[int, list[str]]]:
    with zipfile.ZipFile(path) as workbook_zip:
        workbook = ET.fromstring(workbook_zip.read("xl/workbook.xml"))
        relationships = ET.fromstring(workbook_zip.read("xl/_rels/workbook.xml.rels"))
        rels = {node.attrib["Id"]: node.attrib["Target"] for node in relationships}

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in workbook_zip.namelist():
            shared = ET.fromstring(workbook_zip.read("xl/sharedStrings.xml"))
            shared_strings = [
                "".join(node.text or "" for node in item.findall(".//main:t", NS))
                for item in shared.findall("main:si", NS)
            ]

        sheet_path = worksheet_target(workbook, rels, "Dados")
        sheet = ET.fromstring(workbook_zip.read(sheet_path))
        result = []
        for row in sheet.findall(".//main:sheetData/main:row", NS):
            cells = row.findall("main:c", NS)
            width = max((column_index(cell.attrib.get("r", "A")) for cell in cells), default=0) + 1
            values = [""] * width
            for cell in cells:
                values[column_index(cell.attrib.get("r", "A"))] = cell_value(cell, shared_strings)
            result.append((int(row.attrib.get("r", "0")), values))
        return result


def parse_date(raw: str) -> date:
    raw = raw.strip()
    if not raw:
        raise ValueError("empty date")
    try:
        return (datetime(1899, 12, 30) + timedelta(days=float(raw))).date()
    except ValueError:
        pass
    for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    # Some older workbooks contain Portuguese month names, e.g. 11-mai-20.
    months = {
        "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
        "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
    }
    match = re.fullmatch(r"(\d{1,2})-([a-zç]+)-(\d{2,4})", raw.casefold())
    if match and match.group(2) in months:
        year = int(match.group(3))
        year += 2000 if year < 100 else 0
        return date(year, months[match.group(2)], int(match.group(1)))
    raise ValueError(f"unsupported date {raw!r}")


def parse_month_start(raw: str, year: int) -> date:
    """Parse the workbook's Mes value when Data has no exact day."""
    months = {
        "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
        "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
    }
    match = re.fullmatch(r"0?(\d{1,2})-([a-zç]+)", raw.strip().casefold())
    if not match or match.group(2) not in months:
        raise ValueError(f"unsupported month {raw!r}")
    return date(year, months[match.group(2)], 1)


def parse_amount(raw: str) -> Decimal:
    value = raw.strip().replace("R$", "").replace(" ", "")
    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")
    elif "," in value:
        value = value.replace(",", ".")
    return Decimal(value).quantize(Decimal("0.01"))


def stable_hash(*values: str) -> str:
    raw = "|".join(values).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


DEFAULT_CATEGORY_TARGETS = {
    # These are the system category names that already exist in the current
    # workspace. Keep the mapping workspace-compatible so the import preview
    # can assign categories immediately without creating duplicates.
    "moradia": "Housing",
    "transporte": "Transport",
    "mercado": "Groceries",
    "educacao": "Education",
    "outros": "Other",
    "comer fora": "Food & Dining",
    "assinaturas de servicos": "Subscriptions",
    "compras pessoais": "Shopping",
    "compras casa": "Shopping",
    "saude e bem estar": "Health",
    "terapia": "Health",
    "lazer e hobbies": "Leisure",
    "casa": "Housing",
    "taxas e impostos": "Taxes & Fees",
    "impostos e taxas": "Taxes & Fees",
    "salario fixo": "Salary & Income",
    "salario variavel": "Salary & Income",
    "outras receitas": "Salary & Income",
    "descontos pj": "Salary & Income",
    "aportes": "Investments",
    "repasses": "Transfers",
}


def target_category(source_category: str) -> tuple[str, str, str]:
    """Return (Securo category, setup action, rationale)."""
    key = normalize_key(source_category)
    if key in DEFAULT_CATEGORY_TARGETS:
        return DEFAULT_CATEGORY_TARGETS[key], "use_existing", "matches or safely rolls up to a Securo pt-BR default"
    if key == "va":
        return "VA", "create_custom", "preserves benefit-income and benefit-spend history"
    return source_category, "create_custom", "preserves a source category that has no exact Securo default"


def account_hint(description: str, category: str) -> tuple[str, str, str]:
    """Return evidence only; never assign a transaction to another account."""
    text = normalize_key(f"{description} {category}")
    if re.search(r"\b(xp|conta xp|aporte .*ipca|resgate .*ntn|resgate .*vivt)", text):
        return "XP mentioned", "medium", "description explicitly mentions XP, but the row may be a payment from the main account"
    if re.search(r"mercado ?pago|mercadopago|fatura mercado pago|mp \*", text):
        return "Mercado Pago mentioned", "medium", "merchant/payment method marker; not enough to prove a separate account"
    if re.search(r"wise", text):
        return "Wise mentioned", "medium", "Wise transfer marker; destination-side rows are absent"
    if re.search(r"va |vale |vr |cart[aã]o ecx|alimenta[cç][aã]o|refei[cç][aã]o|ecx pay", text):
        return "VA/VR mentioned", "medium", "benefit activity; may be a separate card or a consolidated budget entry"
    if re.search(r"nubank|nu pagamentos", text):
        return "Nubank mentioned", "medium", "Nubank activity marker"
    if re.search(r"bradesco", text):
        return "Bradesco mentioned", "medium", "Bradesco activity marker"
    return "No account marker", "none", "source workbook has no account column"


def transaction_class(description: str, category: str) -> tuple[str, str]:
    """Classify rows for review without changing their monetary meaning."""
    text = normalize_key(f"{description} {category}")
    if re.search(r"fatura mercado pago|fatura do nubank|pagamento para nu pagamentos|limite convertido", text):
        return "card_bill_or_balance_adjustment", "may be a payment to a card or balance, not a new purchase"
    if re.search(r"rendimento|dividendos|\bfii\b|bbas3|wege3|hgre11|recr11|pord11|vrta11|hglg11|xpml11|brcr11|hgb[s]?11|knri11|xplg11|pvbi11|hgru11", text):
        return "investment_income_or_holding", "investment income/holding marker; no complete investment account statement"
    if re.search(r"aporte|resgate|transferencia|transferência|transfer |cambio para wise|pix recebido|pix enviado", text):
        return "possible_transfer_or_investment", "could be a transfer, contribution, repayment, or ordinary Pix expense"
    if normalize_key(category) == "va":
        return "benefit_activity", "benefit inflow/outflow may net against another account"
    return "ordinary_income_or_expense", "ordinary categorized ledger row"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, default=Path(__file__).parent)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).parent / "prepared")
    args = parser.parse_args()

    files = sorted(args.input_dir.glob("*.xlsx"))
    if not files:
        print(f"No .xlsx files found in {args.input_dir}", file=sys.stderr)
        return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    transactions: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    ignored_rows: list[dict[str, str]] = []
    category_display: dict[str, str] = {}

    for workbook_path in files:
        year_match = re.search(r"(?:^|_)(\d{2}|20\d{2})$", workbook_path.stem)
        if year_match:
            year_token = int(year_match.group(1))
            workbook_year = year_token if year_token >= 1000 else 2000 + year_token
        else:
            workbook_year = None
        try:
            rows = read_dados(workbook_path)
        except Exception as exc:  # noqa: BLE001 - report the file and continue
            errors.append({"file": workbook_path.name, "row": "", "error": str(exc)})
            continue

        header_row = next(
            (row for row in rows if {normalize_key(x) for x in row[1]} >=
             {"mes", "data", "descricao", "categoria", "valor"}),
            None,
        )
        if header_row is None:
            errors.append({"file": workbook_path.name, "row": "", "error": "Dados header not found"})
            continue

        headers = [normalize_key(value) for value in header_row[1]]
        positions = {name: headers.index(name) for name in ("mes", "data", "descricao", "categoria", "valor")}
        for row_number, values in rows[rows.index(header_row) + 1 :]:
            if not any(value.strip() for value in values):
                continue
            padded = values + [""] * (max(positions.values()) + 1 - len(values))
            month_label = padded[positions.get("mes", 0)].strip() if "mes" in positions else ""
            raw_date = padded[positions["data"]]
            description = padded[positions["descricao"]].strip()
            # Securo's CSV preview has a stricter quote interaction than the
            # standard CSV reader. Preserve the wording while avoiding
            # embedded double quotes that can make a quoted description spill
            # into the amount column (for example: IOF de "Cursor, ...").
            description = description.replace('"', "'")
            raw_category = padded[positions["categoria"]].strip()
            raw_amount = padded[positions["valor"]]
            if not raw_date and not description and not raw_amount:
                continue
            try:
                date_precision = "day"
                if raw_date.strip():
                    parsed_date = parse_date(raw_date)
                elif workbook_year is not None:
                    parsed_date = parse_month_start(month_label, workbook_year)
                    date_precision = "month"
                else:
                    raise ValueError("empty date and workbook year unavailable")
                amount = parse_amount(raw_amount)
                if amount == 0:
                    ignored_rows.append({"file": workbook_path.name, "row": str(row_number), "reason": "zero amount", "raw_description": description, "raw_category": raw_category, "raw_amount": raw_amount})
                    continue
                if not description:
                    description = raw_category or "Imported transaction"
                if not raw_category:
                    raw_category = "Outros"
            except (ValueError, InvalidOperation) as exc:
                errors.append({"file": workbook_path.name, "row": str(row_number), "error": str(exc), "raw_description": description, "raw_category": raw_category, "raw_amount": raw_amount})
                continue

            category_key = normalize_key(raw_category)
            category_display.setdefault(category_key, raw_category)
            source_category = category_display[category_key]
            import_category, category_action, category_reason = target_category(source_category)
            account_marker, account_marker_confidence, account_marker_reason = account_hint(
                description, source_category
            )
            row_class, row_class_reason = transaction_class(description, source_category)
            transactions.append({
                "date": parsed_date.isoformat(),
                "description": description,
                "amount": f"{amount:.2f}",
                "category": import_category,
                "source_category": source_category,
                "category_action": category_action,
                "category_reason": category_reason,
                "date_precision": date_precision,
                "transaction_class": row_class,
                "transaction_class_reason": row_class_reason,
                "account_marker": account_marker,
                "account_marker_confidence": account_marker_confidence,
                "account_marker_reason": account_marker_reason,
                "source_file": workbook_path.name,
                "source_sheet": "Dados",
                "source_row": str(row_number),
                "record_id": stable_hash(parsed_date.isoformat(), description, f"{amount:.2f}", category_key),
            })

    transactions.sort(key=lambda row: (row["date"], row["source_file"], int(row["source_row"])))
    grouped = defaultdict(list)
    for row in transactions:
        grouped[row["record_id"]].append(row)

    duplicate_rows: list[dict[str, str]] = []
    deduplicated: list[dict[str, str]] = []
    for group in grouped.values():
        first = group[0]
        first["proposed_account"] = "Historical consolidated account"
        first["account_confidence"] = "high"
        first["account_reason"] = "recommended because the source workbooks have no account column"
        first["duplicate_count"] = str(len(group))
        deduplicated.append(first)
        for duplicate in group[1:]:
            duplicate["duplicate_of"] = first["record_id"]
            duplicate_rows.append(duplicate)

    transactions = sorted(deduplicated, key=lambda row: (row["date"], row["source_file"], int(row["source_row"])))
    for row in transactions:
        reasons = []
        if row["date_precision"] == "month":
            reasons.append("month-only date imported as first day")
        if row["transaction_class"] != "ordinary_income_or_expense":
            reasons.append(row["transaction_class"])
        if row["account_marker"] != "No account marker":
            reasons.append("account marker is evidence only; do not split automatically")
        row["review_reason"] = "; ".join(reasons)

    review_rows = [row for row in transactions if row["review_reason"]]

    securo_path = args.output_dir / "securo_transactions.csv"
    audit_path = args.output_dir / "securo_transactions_audit.csv"
    errors_path = args.output_dir / "conversion_errors.csv"
    ignored_path = args.output_dir / "ignored_rows.csv"
    categories_path = args.output_dir / "category_mapping.csv"
    category_plan_path = args.output_dir / "category_plan.csv"
    duplicates_path = args.output_dir / "duplicate_candidates.csv"
    review_path = args.output_dir / "review_transactions.csv"
    account_plan_path = args.output_dir / "account_plan.csv"
    accounts_dir = args.output_dir / "accounts"
    accounts_dir.mkdir(exist_ok=True)
    yearly_dir = accounts_dir / "by_year"
    yearly_dir.mkdir(exist_ok=True)

    with securo_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=["date", "description", "amount", "category"])
        writer.writeheader()
        writer.writerows({key: row[key] for key in writer.fieldnames} for row in transactions)

    with audit_path.open("w", newline="", encoding="utf-8") as file:
        fields = [
            "date", "date_precision", "description", "amount", "category", "source_category",
            "category_action", "category_reason", "transaction_class", "transaction_class_reason",
            "account_marker", "account_marker_confidence", "account_marker_reason",
            "source_file", "source_sheet", "source_row", "record_id", "duplicate_count",
            "proposed_account", "account_confidence", "account_reason", "review_reason",
        ]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key, "") for key in fields} for row in transactions)

    with duplicates_path.open("w", newline="", encoding="utf-8") as file:
        fields = ["date", "description", "amount", "category", "source_file", "source_sheet", "source_row", "record_id", "duplicate_of"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key, "") for key in fields} for row in duplicate_rows)

    with review_path.open("w", newline="", encoding="utf-8") as file:
        fields = [
            "date", "date_precision", "description", "amount", "category", "source_category",
            "transaction_class", "transaction_class_reason", "account_marker",
            "account_marker_reason", "review_reason", "source_file", "source_row", "record_id",
        ]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key, "") for key in fields} for row in review_rows)

    # The source is a consolidated budget ledger, not a set of bank statements.
    # Keep one importable file until the user supplies account-level statements.
    consolidated_path = accounts_dir / "historical_consolidated.csv"
    with consolidated_path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=["date", "description", "amount", "category"])
        writer.writeheader()
        writer.writerows({key: row[key] for key in writer.fieldnames} for row in transactions)

    transactions_by_year = defaultdict(list)
    for row in transactions:
        transactions_by_year[row["date"][:4]].append(row)
    for year, year_rows in sorted(transactions_by_year.items()):
        yearly_path = yearly_dir / f"historical_consolidated_{year}.csv"
        with yearly_path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(file, fieldnames=["date", "description", "amount", "category"])
            writer.writeheader()
            writer.writerows({key: row[key] for key in writer.fieldnames} for row in year_rows)

    with errors_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=["file", "row", "error", "raw_description", "raw_category", "raw_amount"])
        writer.writeheader()
        writer.writerows(errors)

    with ignored_path.open("w", newline="", encoding="utf-8") as file:
        fields = ["file", "row", "reason", "raw_description", "raw_category", "raw_amount"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(ignored_rows)

    with categories_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["normalized_category", "source_category"])
        for key, display in sorted(category_display.items()):
            writer.writerow([key, display])

    source_category_counts = Counter(row["source_category"] for row in transactions)
    category_plan = {}
    for row in transactions:
        category_plan[row["source_category"]] = {
            "source_category": row["source_category"],
            "transaction_count": source_category_counts[row["source_category"]],
            "import_category": row["category"],
            "setup_action": row["category_action"],
            "rationale": row["category_reason"],
        }
    with category_plan_path.open("w", newline="", encoding="utf-8") as file:
        fields = ["source_category", "transaction_count", "import_category", "setup_action", "rationale"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(category_plan[key] for key in sorted(category_plan))

    marker_counts = Counter(row["account_marker"] for row in transactions)
    account_plan = [
        {
            "account_name": "Historical consolidated account",
            "type": "checking",
            "currency": "BRL",
            "recommended_now": "yes",
            "import_file": str(consolidated_path.name),
            "evidence_count": len(transactions),
            "reason": "All workbooks lack an account column; this preserves the ledger without inventing transfer legs.",
        },
        {
            "account_name": "XP investments",
            "type": "investment",
            "currency": "BRL",
            "recommended_now": "no",
            "import_file": "",
            "evidence_count": marker_counts["XP mentioned"],
            "reason": "XP is mentioned, but the source does not provide a complete XP statement or matching transfer legs.",
        },
        {
            "account_name": "Mercado Pago",
            "type": "credit_card",
            "currency": "BRL",
            "recommended_now": "no",
            "import_file": "",
            "evidence_count": marker_counts["Mercado Pago mentioned"],
            "reason": "Merchant payments and card invoices are mixed; splitting now could double-count purchases.",
        },
        {
            "account_name": "VA/VR benefits",
            "type": "wallet",
            "currency": "BRL",
            "recommended_now": "no",
            "import_file": "",
            "evidence_count": marker_counts["VA/VR mentioned"],
            "reason": "Benefit inflows and spending appear in the consolidated ledger, but no separate statement is present.",
        },
        {
            "account_name": "Wise",
            "type": "wallet",
            "currency": "BRL",
            "recommended_now": "no",
            "import_file": "",
            "evidence_count": marker_counts["Wise mentioned"],
            "reason": "Only outgoing transfers are visible; destination balances and currencies are absent.",
        },
        {
            "account_name": "Nubank",
            "type": "checking",
            "currency": "BRL",
            "recommended_now": "no",
            "import_file": "",
            "evidence_count": marker_counts["Nubank mentioned"],
            "reason": "There is too little account-level evidence to separate Nubank from the consolidated ledger.",
        },
    ]
    with account_plan_path.open("w", newline="", encoding="utf-8") as file:
        fields = ["account_name", "type", "currency", "recommended_now", "import_file", "evidence_count", "reason"]
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(account_plan)

    print(f"Workbooks: {len(files)}")
    print(f"Transactions written after exact deduplication: {len(transactions)}")
    print(f"Duplicate rows excluded: {len(duplicate_rows)}")
    print(f"Transactions requiring review: {len(review_rows)}")
    print(f"Conversion errors: {len(errors)}")
    print(f"Ignored zero-value rows: {len(ignored_rows)}")
    print(f"Output: {securo_path}")
    print(f"Audit: {audit_path}")
    print(f"Duplicates: {duplicates_path}")
    print(f"Review: {review_path}")
    print(f"Recommended import account/file: {consolidated_path}")
    print(f"Yearly import files: {yearly_dir}")
    print(f"Account plan: {account_plan_path}")
    print(f"Category plan: {category_plan_path}")
    print(f"Errors: {errors_path}")
    print(f"Ignored rows: {ignored_path}")
    print(f"Categories: {categories_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
