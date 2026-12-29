#!/usr/bin/env python3
"""Idempotently create the migration account and custom categories in Securo.

This script intentionally does not import transactions. It runs inside the
Securo backend container so it uses the application's SQLAlchemy models and
workspace schema instead of hand-writing database rows.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from pathlib import Path

from sqlalchemy import select

from app.core.database import async_session_maker
from app.models.account import Account
from app.models.category import Category
from app.models.user import User
from app.models.workspace import Workspace


ACCOUNT_NAME = "Histórico consolidado (BRL)"
CUSTOM_CATEGORY_NAMES = [
    "Acqualinda Abr/25", "Bia", "Celular", "Chalé Paraguaçu Jan/25",
    "Chácara do Chalé", "Contabilidade", "Expert XP 2023", "Floripa Abr/24",
    "Fortaleza + Jeri Jan/26", "HRV", "Hotel Fazenda Shangrila Nov/25",
    "Internet + TV", "Japão 23", "Japão Out/24", "Luz + Água + Gás",
    "Porto Alegre Ago/22", "Porto Galinhas Mai/22", "Presentes", "Projetos Pessoais",
    "Rendimentos Ações", "Rendimentos CI", "Rendimentos FII",
    "Rendimentos Investimentos", "Rio Grande Fev/20", "Rio Mar/23", "Rio Set/22",
    "Rio de Janeiro Nov/25", "SP Allianz Park Jul/25", "São Paulo Jul/23",
    "São Paulo Oncoguia Fev/24", "Thermas Jan/25", "VA", "Viagens Pequenas",
    "Viagens Robbin-SP", "XP Dez/21", "pets",
]


async def seed(category_plan_path: Path | None = None) -> dict[str, object]:
    custom_categories: list[str] = []
    if category_plan_path and category_plan_path.exists():
        with category_plan_path.open(encoding="utf-8", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("setup_action") == "create_custom":
                    name = (row.get("import_category") or "").strip()
                    if name and name not in custom_categories:
                        custom_categories.append(name)
    else:
        custom_categories = CUSTOM_CATEGORY_NAMES.copy()

    async with async_session_maker() as session:
        user = await session.scalar(select(User).order_by(User.id).limit(1))
        if user is None:
            raise RuntimeError("No Securo user exists")
        workspace = await session.scalar(
            select(Workspace)
            .where(Workspace.created_by_user_id == user.id)
            .order_by(Workspace.created_at)
            .limit(1)
        )
        if workspace is None:
            raise RuntimeError("No workspace found for the first Securo user")

        account = await session.scalar(
            select(Account).where(
                Account.workspace_id == workspace.id,
                Account.name == ACCOUNT_NAME,
                Account.currency == "BRL",
            )
        )
        account_created = False
        if account is None:
            account = Account(
                user_id=user.id,
                workspace_id=workspace.id,
                name=ACCOUNT_NAME,
                type="checking",
                balance=0,
                currency="BRL",
            )
            session.add(account)
            account_created = True

        existing_categories = await session.scalars(
            select(Category).where(Category.workspace_id == workspace.id)
        )
        existing_by_name = {category.name.casefold(): category for category in existing_categories}
        created_categories: list[str] = []
        for name in custom_categories:
            if name.casefold() in existing_by_name:
                continue
            session.add(
                Category(
                    user_id=user.id,
                    workspace_id=workspace.id,
                    name=name,
                    icon="circle-help",
                    color="#6B7280",
                    is_system=False,
                    is_hidden=False,
                )
            )
            created_categories.append(name)

        await session.commit()
        return {
            "workspace_id": str(workspace.id),
            "account_id": str(account.id),
            "account_name": ACCOUNT_NAME,
            "account_created": account_created,
            "custom_categories_requested": len(custom_categories),
            "custom_categories_created": len(created_categories),
            "custom_categories_existing": len(custom_categories) - len(created_categories),
            "created_category_names": created_categories,
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("category_plan", type=Path, nargs="?")
    args = parser.parse_args()
    print(json.dumps(asyncio.run(seed(args.category_plan)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
