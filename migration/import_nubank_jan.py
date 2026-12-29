#!/usr/bin/env python3
"""Import only the January 2026 Nubank statement into Securo."""

import asyncio
import csv
import json
from pathlib import Path
from decimal import Decimal

from sqlalchemy import select

from app.core.database import async_session_maker
from app.models.account import Account
from app.models.import_log import ImportLog
from app.models.transaction import Transaction
from app.models.user import User
from app.models.workspace import Workspace
from app.schemas.transaction import TransactionImport
from app.services import import_service


async def main() -> None:
    csv_path = Path("/tmp/Nubank_2026-02-05.csv")
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8-sig", newline="")))
    prepared = []
    for row_number, row in enumerate(rows, start=2):
        if row["title"].strip().lower() == "pagamento recebido":
            continue
        amount = Decimal(row["amount"].strip().replace("R$", "").replace(" ", "").replace(".", "").replace(",", "."))
        prepared.append({
            "date": row["date"].strip(),
            "description": row["title"].strip().replace('"', "'"),
            "amount": f"{-amount:.2f}",
            "external_id": f"nubank-cycle-2026-02-05-{row_number}",
        })
    content = ("date,description,amount,external_id\n" + "\n".join(
        f'{r["date"]},"{r["description"].replace(chr(34), chr(39))}",{r["amount"]},{r["external_id"]}'
        for r in prepared
    ) + "\n").encode()
    transactions, failed_rows = import_service.parse_csv(content, column_mapping={"external_id": "external_id"})
    if failed_rows:
        raise RuntimeError(f"CSV has unparseable rows: {failed_rows}")

    async with async_session_maker() as session:
        user = await session.scalar(select(User).order_by(User.id).limit(1))
        workspace = await session.scalar(
            select(Workspace)
            .where(Workspace.created_by_user_id == user.id)
            .order_by(Workspace.created_at)
            .limit(1)
        )
        account = await session.scalar(
            select(Account).where(
                Account.workspace_id == workspace.id,
                Account.name == "Nubank Cartão",
                Account.currency == "BRL",
            )
        )
        if account is None:
            raise RuntimeError("Nubank Cartão account was not found")

        previous_log = await session.scalar(
            select(ImportLog).where(
                ImportLog.id == "517caf6a-0ef8-4f2d-8e19-92c2c057a884",
                ImportLog.account_id == account.id,
            )
        )
        if previous_log:
            previous_transactions = (await session.execute(
                select(Transaction).where(Transaction.import_id == previous_log.id)
            )).scalars().all()
            for transaction in previous_transactions:
                await session.delete(transaction)
            await session.delete(previous_log)
            await session.flush()

        result = await import_service.import_transactions(
            session,
            workspace.id,
            user.id,
            account.id,
            [TransactionImport.model_validate(t) for t in transactions],
            "import",
            filename="Nubank_2026-02-05.csv (sem pagamentos)",
            detected_format="csv",
            detect_duplicates=True,
        )
        await session.commit()
        imported, skipped, excluded, import_log_id = result
        print(json.dumps({
            "month": "fatura referente a janeiro",
            "account": account.name,
            "found": len(transactions),
            "imported": imported,
            "skipped_duplicates": skipped,
            "excluded": excluded,
            "import_log_id": str(import_log_id),
        }))


asyncio.run(main())
