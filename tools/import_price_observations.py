"""Import an auditable supplier/list-price table into the local knowledge base.

Example:
    python -m tools.import_price_observations C:\downloads\schneider_prices.xlsx --source-url https://example.com --enable

Expected headers may be Chinese or English: model/specification, brand,
unit_price/price, observed_at/date, and tax_included.  Imported records are
disabled by default; pass --enable only after checking the source table.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from datetime import date
from pathlib import Path
from typing import Any


HEADER_ALIASES = {
    "model": {"型号", "规格型号", "型号规格", "model", "specification", "spec"},
    "brand": {"品牌", "生产厂家", "厂家", "brand", "manufacturer"},
    "price": {"单价", "表价", "价格", "报价", "unitprice", "price", "listprice"},
    "observed_at": {"日期", "报价日期", "价格日期", "date", "observedat", "updatedat"},
    "tax_included": {"含税", "是否含税", "taxincluded", "tax"},
}


def _norm(value: object) -> str:
    return re.sub(r"[\s_\-()（）]+", "", str(value or "").lower())


def _field_map(headers: list[object]) -> dict[str, int]:
    result: dict[str, int] = {}
    for index, header in enumerate(headers):
        normalized = _norm(header)
        for field, aliases in HEADER_ALIASES.items():
            if normalized in {_norm(alias) for alias in aliases}:
                result[field] = index
    if "model" not in result or "price" not in result:
        raise ValueError("价格表至少需要“型号/规格”和“单价/价格”两列")
    return result


def _read_rows(path: Path) -> list[list[object]]:
    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        import openpyxl

        workbook = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            return [list(row) for row in workbook.active.iter_rows(values_only=True)]
        finally:
            workbook.close()
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.reader(stream))
    raise ValueError("只支持 .xlsx、.xlsm 和 .csv 价格表")


def _number(value: object) -> float | None:
    text = str(value or "").replace(",", "")
    match = re.search(r"(?:\d+\.?\d*|\.\d+)", text)
    return float(match.group()) if match else None


def _truth(value: object) -> bool | None:
    text = _norm(value)
    if text in {"是", "y", "yes", "true", "含税", "含"}:
        return True
    if text in {"否", "n", "no", "false", "不含税", "不含"}:
        return False
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="导入带来源的本地元器件价格观察记录")
    parser.add_argument("source", type=Path, help="供应商/公开网站导出的 CSV 或 Excel")
    parser.add_argument("--source-url", default=None, help="公开页面或供应商报价链接")
    parser.add_argument("--observed-at", default=date.today().isoformat(), help="价格观察日期，YYYY-MM-DD")
    parser.add_argument("--enable", action="store_true", help="确认来源后允许运行时直接采用这些价格")
    args = parser.parse_args()
    rows = _read_rows(args.source)
    if not rows:
        raise ValueError("价格表为空")
    field_map = _field_map(rows[0])
    root = Path(__file__).resolve().parents[1]
    directory = root / "knowledge_base"
    if not (directory / "price_observations.json").is_file():
        directory = root / ".huigongyun_data" / "knowledge_base"
    target = directory / "price_observations.json"
    if not target.is_file():
        raise FileNotFoundError(f"未找到本地价格库: {target}")
    data = json.loads(target.read_text(encoding="utf-8"))
    records = data.setdefault("records", [])
    imported = 0
    for row in rows[1:]:
        def get(name: str) -> object | None:
            index = field_map.get(name)
            return row[index] if index is not None and index < len(row) else None
        model = str(get("model") or "").strip()
        price = _number(get("price"))
        if not model or price is None:
            continue
        brand = str(get("brand") or "").strip() or None
        record_id = f"import.{_norm(brand)}.{_norm(model)}.{args.observed_at}"
        record = {
            "price_id": record_id[:180], "product_id": None, "brand": brand, "model": model,
            "price": price, "currency": "CNY", "price_type": "list_price",
            "tax_included": _truth(get("tax_included")), "observed_at": str(get("observed_at") or args.observed_at),
            "source_url": args.source_url, "source_kind": "imported_price_table",
            "runtime_eligible": bool(args.enable), "notes": f"导入文件: {args.source.name}",
        }
        records[:] = [old for old in records if old.get("price_id") != record["price_id"]]
        records.append(record)
        imported += 1
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"已导入 {imported} 条价格记录到 {target}；运行时直接采用={args.enable}")


if __name__ == "__main__":
    main()
