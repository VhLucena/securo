#!/usr/bin/env python3
"""Create the Nubank credit-card account in the current Securo workspace."""

import asyncio
import json

from sqlalchemy import select

from app.core.database import async_session_maker
from app.models.account import Account
from app.models.user import User
from app.models.workspace import Workspace


async def main() -> None:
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
        created = False
        if account is None:
            account = Account(
                user_id=user.id,
                workspace_id=workspace.id,
                name="Nubank Cartão",
                type="credit_card",
                balance=0,
                currency="BRL",
            )
            session.add(account)
            await session.commit()
            created = True
        print(json.dumps({"account_id": str(account.id), "name": account.name, "type": account.type, "currency": account.currency, "created": created}))


asyncio.run(main())
