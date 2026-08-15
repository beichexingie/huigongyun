from __future__ import annotations

from typing import Any

from core.models import cabinet_display_name, cabinet_identity_key
from pipeline.cabinet_pipeline import CabinetResult


def _number(value: Any) -> float | None:
    if not isinstance(value, (int, float)):
        return None
    return float(value)


def build_cabinet_views(results: list[CabinetResult]) -> list[dict[str, Any]]:
    """Build the one canonical cabinet payload used by both UI and Excel."""
    views: list[dict[str, Any]] = []
    for index, result in enumerate(results, 1):
        if cabinet_identity_key(result.cabinet_no, result.cabinet_name, None)[0] == "pending":
            continue
        cabinet_id = str(result.cabinet_id or "")
        if not cabinet_id:
            cabinet_id = "|".join(
                cabinet_identity_key(result.cabinet_no, result.cabinet_name, f"cabinet_{index:04d}")
            )
        items: list[dict[str, Any]] = []
        cabinet_unit_total = 0.0
        price_complete = True
        needs_confirmation = False
        for item in result.bom or []:
            unit_price = _number(item.unit_price)
            quantity = _number(item.quantity)
            amount = round(unit_price * quantity, 2) if unit_price is not None and quantity is not None else None
            if amount is None:
                price_complete = False
            else:
                cabinet_unit_total += amount
            needs_confirmation = needs_confirmation or bool(item.needs_confirmation)
            items.append({
                "item_id": item.item_id,
                "cabinet_id": cabinet_id,
                "cabinet_no": result.cabinet_no,
                "cabinet_name": result.cabinet_name,
                "cabinet_type": result.cabinet_type,
                "cabinet_specification": result.cabinet_specification,
                "material_name": item.material_name,
                "specification": item.specification,
                "unit": item.unit,
                "quantity": item.quantity,
                "brand": item.brand,
                "evidence": item.evidence,
                "unit_price": item.unit_price,
                "amount": amount,
                "price_type": item.price_type,
                "price_source": item.price_source,
                "price_confidence": item.price_confidence,
                "price_observed_at": item.price_observed_at,
                "needs_confirmation": item.needs_confirmation,
            })
        cabinet_quantity = _number(result.cabinet_quantity)
        if cabinet_quantity is None:
            price_complete = False
        total_price = (
            round(cabinet_unit_total * cabinet_quantity, 2)
            if price_complete and cabinet_quantity is not None
            else None
        )
        views.append({
            "cabinet_id": cabinet_id,
            "cabinet_key": cabinet_identity_key(result.cabinet_no, result.cabinet_name, cabinet_id),
            "cabinet_no": result.cabinet_no,
            "cabinet_name": result.cabinet_name,
            "cabinet_label": cabinet_display_name(result.cabinet_no, result.cabinet_name),
            "cabinet_type": result.cabinet_type,
            "cabinet_specification": result.cabinet_specification,
            "cabinet_quantity": result.cabinet_quantity,
            "unit_price": round(cabinet_unit_total, 2) if price_complete else None,
            "total_price": total_price,
            "bom_count": len(items),
            "needs_confirmation": needs_confirmation or not price_complete,
            "items": items,
        })
    return views


def cabinet_quote_summaries(views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Extract quote-summary fields from canonical cabinet views."""
    fields = (
        "cabinet_id", "cabinet_key", "cabinet_no", "cabinet_name", "cabinet_label",
        "cabinet_type", "cabinet_specification", "cabinet_quantity", "unit_price",
        "total_price", "bom_count", "needs_confirmation",
    )
    return [{field: view.get(field) for field in fields} for view in views]
