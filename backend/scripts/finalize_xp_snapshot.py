"""Apply the current XP snapshot values to the manually imported holdings."""
import asyncio
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select

from app.core.database import async_session_maker
from app.models.asset import Asset
from app.models.asset_transaction import AssetTransaction
from app.models.asset_value import AssetValue
from app.services import asset_transaction_service

WORKSPACE_ID = uuid.UUID("1c3a4944-9222-4756-bb49-4a3db540dac0")
USER_ID = uuid.UUID("b0f04084-4f00-41d2-926a-d7faa3ff53c6")
XP_GROUP_ID = uuid.UUID("b532686f-60c3-4cd8-aba0-10bc7576daab")
SNAPSHOT_DATE = date(2026, 12, 24)

# Current unit prices from XP's detailed position export, not the cost basis.
CURRENT_PRICES = {
    "PSSA3": "40.32", "SAPR11": "34.05", "FLRY3": "21.87", "EQTL3": "34.98",
    "WEGE3": "47.09", "BBAS3": "14.44", "EZTC3": "9.53", "EGIE3": "26.19",
    "ITUB3": "44.19", "AUAU3": "4.89", "MOVI3": "6.37", "LJQQ3": "1.07",
    "VIVT3": "36.10", "VAMO3": "2.94", "BRCO11": "105.77", "HGRE11": "110.89",
    "XPML11": "91.03", "KNRI11": "157.96", "XPLG11": "86.15", "PORD11": "7.63",
    "HGLG11": "148.72", "HGBS11": "17.87", "VISC11": "104.59", "HGRU11": "118.19",
    "RECR11": "54.37", "BRCR11": "39.99", "PVBI11": "63.53", "VRTA11": "65.19",
    "CNES11": "1.67", "LFT-MAR-2029": "20544.697492", "LFT-MAR-2031": "20473.833333",
    "NTNB-PRINC-MAI-2029": "4086.431034", "NTNB-PRINC-AGO-2040": "1835.969595",
}

# Funds have no share quantity in the XP report; one unit represents the
# position and the current balance is used as its current value.
FUNDS = {
    "XP-FMP-ELETROBRAS": ("XP Fundo Mútuo de Privatização Eletrobrás", "6657.45", "11050.00"),
    "XP-RENDA-IMOBILIARIA": ("XP Renda Imobiliária Feeder FII", "2390.00", "2530.73"),
}


async def main() -> None:
    async with async_session_maker() as session:
        result = await session.execute(
            select(Asset).where(
                Asset.workspace_id == WORKSPACE_ID,
                Asset.group_id == XP_GROUP_ID,
            )
        )
        holdings = {asset.ticker: asset for asset in result.scalars().all() if asset.ticker}
        now = datetime.now(timezone.utc)

        for ticker, raw_price in CURRENT_PRICES.items():
            asset = holdings.get(ticker)
            if asset is None:
                raise RuntimeError(f"Missing imported holding: {ticker}")
            asset.last_price = Decimal(raw_price)
            asset.last_price_at = now
            asset.source = "manual"
            current_amount = Decimal(raw_price) * Decimal(str(asset.units or 0))
            value_result = await session.execute(
                select(AssetValue).where(
                    AssetValue.asset_id == asset.id,
                    AssetValue.date == SNAPSHOT_DATE,
                )
            )
            value = value_result.scalar_one_or_none()
            if value is None:
                value = AssetValue(
                    asset_id=asset.id,
                    workspace_id=WORKSPACE_ID,
                    amount=current_amount,
                    date=SNAPSHOT_DATE,
                    source="sync",
                )
                session.add(value)
            else:
                value.amount = current_amount

        for ticker, (name, applied, current) in FUNDS.items():
            asset = holdings.get(ticker)
            if asset is None:
                asset = Asset(
                    user_id=USER_ID,
                    workspace_id=WORKSPACE_ID,
                    group_id=XP_GROUP_ID,
                    name=name,
                    type="investment",
                    currency="BRL",
                    units=Decimal("1"),
                    valuation_method="manual",
                    ticker=ticker,
                    last_price=Decimal(current),
                    last_price_at=now,
                    source="import",
                )
                session.add(asset)
                await session.flush()
                session.add(AssetTransaction(
                    asset_id=asset.id,
                    workspace_id=WORKSPACE_ID,
                    kind="buy",
                    quantity=Decimal("1"),
                    price=Decimal(applied),
                    fee=Decimal("0"),
                    date=SNAPSHOT_DATE,
                    source="import",
                    notes="XP position as of 2026-12-24; fund balance",
                ))
                await session.flush()
                await asset_transaction_service.recompute_and_cache(session, asset)
            else:
                asset.last_price = Decimal(current)
                asset.last_price_at = now
                asset.source = "manual"

            current_amount = Decimal(current)
            value_result = await session.execute(
                select(AssetValue).where(
                    AssetValue.asset_id == asset.id,
                    AssetValue.date == SNAPSHOT_DATE,
                )
            )
            value = value_result.scalar_one_or_none()
            if value is None:
                session.add(AssetValue(
                    asset_id=asset.id,
                    workspace_id=WORKSPACE_ID,
                    amount=current_amount,
                    date=SNAPSHOT_DATE,
                    source="sync",
                ))
            else:
                value.amount = current_amount

        await session.commit()
        print(f"updated={len(CURRENT_PRICES)} funds={len(FUNDS)}")


if __name__ == "__main__":
    asyncio.run(main())
