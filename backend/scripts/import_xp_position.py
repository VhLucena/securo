"""Import the prepared XP position snapshot into the XP wallet.

This is intentionally a small local-only helper for the home-lab workflow.
The CSV is the position exported/derived from XP and is imported with the
broker-provided prices, so the operation does not depend on Yahoo symbol
resolution for Brazilian securities or Tesouro Direto.
"""
import asyncio
import sys
import uuid
from pathlib import Path

from app.core.database import async_session_maker
from app.services.asset_group_service import ensure_group_in_workspace
from app.services.asset_import_service import import_orders, parse_orders_csv


USER_ID = uuid.UUID("b0f04084-4f00-41d2-926a-d7faa3ff53c6")
WORKSPACE_ID = uuid.UUID("1c3a4944-9222-4756-bb49-4a3db540dac0")
XP_GROUP_ID = uuid.UUID("b532686f-60c3-4cd8-aba0-10bc7576daab")


async def main(csv_path: str) -> None:
    if csv_path == "-":
        path = Path("xp-position-2026-12-24.csv")
        content = sys.stdin.buffer.read()
    else:
        path = Path(csv_path)
        content = path.read_bytes()
    orders, parse_errors, _ = parse_orders_csv(content)
    if parse_errors:
        raise SystemExit(f"CSV parse errors: {parse_errors}")

    async with async_session_maker() as session:
        await ensure_group_in_workspace(session, XP_GROUP_ID, WORKSPACE_ID)
        result = await import_orders(
            session,
            WORKSPACE_ID,
            USER_ID,
            orders,
            group_id=XP_GROUP_ID,
            filename=path.name,
        )
    print(result)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: import_xp_position.py /path/to/position.csv")
    asyncio.run(main(sys.argv[1]))
