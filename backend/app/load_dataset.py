"""Загрузка снимка аналитиков: python -m backend.app.load_dataset."""

import argparse
import asyncio
import csv
import io
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import Boolean, Date, Integer, MetaData, Numeric, Table, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import URL

from .config import Settings
from .database import create_database_engine

DATA = Path(__file__).resolve().parents[2] / "data"
TABLES = (
    "ops_list", "ops_passports", "contractors", "tariffs", "norms", "regions_climate",
    "equipment", "meters", "readings", "bills_and_ocr", "visitor_traffic",
    "maintenance_jobs", "ai_recommendations", "users", "custom_field_definitions",
    "dictionaries", "dictionary_items",
)

_SYNC_BRANCHES = text("""
    INSERT INTO workspace_branches (id, postal_index, city, address, area, hours, format, assigned, region)
    SELECT o.ops_index, o.ops_index, o.settlement, o.address, p.total_area_m2,
           p.work_schedule, o.locality_type,
           EXISTS (SELECT 1 FROM analyst_2026.users u WHERE u.ops_index = o.ops_index),
           o.region_name
    FROM analyst_2026.ops_list o JOIN analyst_2026.ops_passports p USING (ops_index)
    ON CONFLICT (id) DO UPDATE SET
        postal_index = EXCLUDED.postal_index, city = EXCLUDED.city, address = EXCLUDED.address,
        area = EXCLUDED.area, hours = EXCLUDED.hours, format = EXCLUDED.format,
        assigned = EXCLUDED.assigned, region = EXCLUDED.region
    WHERE workspace_branches IS DISTINCT FROM EXCLUDED
""")


def csv_rows(path: Path) -> list[dict[str, str]]:
    # В переданном архиве только CSV рекомендаций использует Windows-1251.
    try:
        source = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        if path.stem != "ai_recommendations":
            raise
        source = path.read_text(encoding="cp1251")
    reader = csv.reader(io.StringIO(source, newline=""), strict=True)
    header = next(reader, [])
    if not header or len(set(header)) != len(header):
        raise ValueError(f"{path.name}: некорректные заголовки")
    rows = []
    for values in reader:
        if path.stem == "ai_recommendations" and len(values) == 1:
            # Две строки файла экспортированы как одно CSV-поле.
            values = next(csv.reader(values, strict=True))
        if len(values) != len(header):
            raise ValueError(f"{path.name}:{reader.line_num}: число полей не совпадает")
        rows.append(dict(zip(header, values, strict=True)))
    if not rows:
        raise ValueError(f"{path.name}: нет данных")
    return rows


def _value(column, raw: str):
    if not raw and column.nullable:
        return None
    match column.type:
        case Boolean():
            return {"True": True, "False": False}[raw]
        case Integer():
            return int(raw)
        case Numeric():
            value = Decimal(raw)
            if not value.is_finite():
                raise ValueError("ожидалось конечное число")
            return value
        case Date():
            return date.fromisoformat(raw)
        case JSONB():
            return json.loads(raw)
        case _:
            return raw


async def load_dataset(url: URL, directory: Path) -> dict[str, int]:
    source = {name: csv_rows(directory / f"{name}.csv") for name in TABLES}
    branch_ids = {r["ops_index"] for r in source["ops_list"]}
    if branch_ids != {r["ops_index"] for r in source["ops_passports"]}:
        raise ValueError("Каталог ОПС и паспорта содержат разные отделения")
    engine = create_database_engine(url)
    try:
        async with engine.begin() as conn:
            # Один снимок и его каталог публикуются одновременно с точки зрения API.
            await conn.execute(text("SELECT id FROM workspace_revision WHERE id = 1 FOR UPDATE"))
            previous_branches = set(await conn.scalars(text("SELECT ops_index FROM analyst_2026.ops_list")))
            metadata = MetaData(schema="analyst_2026")
            await conn.run_sync(lambda sync: metadata.reflect(sync, only=TABLES))
            tables: list[Table] = [metadata.tables[f"analyst_2026.{name}"] for name in TABLES]
            for table in reversed(tables):
                await conn.execute(table.delete())
            for table in tables:
                rows = source[table.name]
                if set(rows[0]) != set(table.c.keys()):
                    raise ValueError(f"{table.name}.csv: заголовки не совпадают со схемой")
                values = []
                for number, row in enumerate(rows, 1):
                    try:
                        values.append({col.name: _value(col, row[col.name]) for col in table.c})
                    except (InvalidOperation, KeyError, ValueError) as error:
                        raise ValueError(f"{table.name}.csv: неверный формат записи {number}") from error
                await conn.execute(table.insert(), values)
            changes = await conn.execute(_SYNC_BRANCHES)
            if changes.rowcount or previous_branches != branch_ids:
                await conn.execute(text(
                    "UPDATE workspace_revision SET revision = gen_random_uuid() WHERE id = 1"
                ))
    finally:
        await engine.dispose()
    return {name: len(rows) for name, rows in source.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    url = Settings().postgres_url()
    if url is None:
        parser.error("Задайте DATABASE_URL в окружении или backend/.env.")
    counts = asyncio.run(load_dataset(url, DATA))
    for name, count in counts.items():
        print(f"{name}: {count}")
    print(f"Всего: {len(counts)} таблиц, {sum(counts.values())} строк")


if __name__ == "__main__":
    main()
