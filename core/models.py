from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


_UNKNOWN_CABINET_VALUES = {
    "",
    "待确认柜号",
    "待识别",
    "未知",
    "unknown",
    "null",
    "none",
}


def normalize_cabinet_identity(value: Any) -> str:
    """Normalize cabinet identifiers without treating placeholders as real numbers."""
    text = str(value or "").strip()
    if text.casefold() in {item.casefold() for item in _UNKNOWN_CABINET_VALUES}:
        return ""
    return " ".join(text.split()).casefold()


def cabinet_identity_key(cabinet_no: Any, cabinet_name: Any, cabinet_id: Any = None) -> tuple[str, str, str]:
    """Return the user-facing cabinet identity: number first, then name, then ID."""
    normalized_no = normalize_cabinet_identity(cabinet_no)
    normalized_name = normalize_cabinet_identity(cabinet_name)
    fallback_id = normalize_cabinet_identity(cabinet_id)
    if normalized_no:
        return "no", normalized_no, ""
    if normalized_name:
        return "name", normalized_name, ""
    return "pending", fallback_id, ""


def cabinet_display_name(cabinet_no: Any, cabinet_name: Any) -> str:
    """Choose a human-facing cabinet label without exposing internal placeholders."""
    no = str(cabinet_no or "").strip()
    name = str(cabinet_name or "").strip()
    if normalize_cabinet_identity(no):
        return no
    if normalize_cabinet_identity(name):
        return name
    return "待确认柜号"


@dataclass
class Evidence:
    source: str
    detail: str
    page: Optional[int] = None
    confidence: float = 0.0


@dataclass
class Cabinet:
    cabinet_no: str
    cabinet_name: Optional[str] = None
    cabinet_type: str = "待识别"
    quantity: Optional[float] = None
    rated_current: Optional[str] = None
    dimension: Optional[str] = None
    incoming_method: Optional[str] = None
    outgoing_method: Optional[str] = None
    components: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    confidence: float = 0.0
    needs_confirmation: bool = True


@dataclass
class DrawingFact:
    project_name: Optional[str] = None
    drawing_title: Optional[str] = None
    pages: int = 0
    cabinets: list[Cabinet] = field(default_factory=list)
    wiring: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    raw_response: Optional[str] = None
    status: str = "waiting_for_model"
    errors: list[str] = field(default_factory=list)


@dataclass
class BomItem:
    item_id: str
    cabinet_no: str
    material_name: str
    cabinet_id: Optional[str] = None
    cabinet_name: Optional[str] = None
    cabinet_type: Optional[str] = None
    cabinet_specification: Optional[str] = None
    specification: Optional[str] = None
    unit: str = "项"
    quantity: Optional[float] = None
    quantity_scope: str = "per_cabinet"
    brand: Optional[str] = None
    source_type: str = "drawing_direct"
    evidence: str = ""
    confidence: float = 0.0
    needs_confirmation: bool = True
    # Where brand/model/quantity selection came from.  This is separate from
    # source_type (drawing-direct vs inferred) so priority remains auditable.
    selection_source: str = "model"
    product_id: Optional[str] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None
    price_type: Optional[str] = None
    price_source: Optional[str] = None
    price_confidence: Optional[float] = None
    price_observed_at: Optional[str] = None
    # Procurement scope inferred from explicit project/drawing wording.  This
    # prevents a retrofit drawing from being expanded into a complete new
    # cabinet quotation.
    procurement_scope: str = "new_purchase"


@dataclass
class CabinetBom:
    cabinet_id: str
    cabinet_no: str
    cabinet_name: Optional[str] = None
    cabinet_type: Optional[str] = None
    cabinet_specification: Optional[str] = None
    cabinet_quantity: Optional[float] = None
    quantity_source: Optional[str] = None
    quantity_scope: str = "project_total"
    quantity_evidence: list[dict[str, Any]] = field(default_factory=list)
    quantity_conflict: bool = False
    unit: str = "台"
    evidence: str = ""
    needs_confirmation: bool = True


def bom_item_to_bom_dict(item: BomItem) -> dict[str, Any]:
    """Serialize the user-facing fusion BOM without internal audit or pricing fields."""
    result = {
        "item_id": item.item_id,
        "cabinet_id": item.cabinet_id,
        "cabinet_no": item.cabinet_no,
        "cabinet_name": item.cabinet_name,
        "cabinet_type": item.cabinet_type,
        "cabinet_specification": item.cabinet_specification,
        "material_name": item.material_name,
        "specification": item.specification,
        "unit": item.unit,
        "quantity": item.quantity,
        "quantity_scope": item.quantity_scope,
        "procurement_scope": item.procurement_scope,
        "brand": item.brand,
    }
    if item.evidence:
        result["evidence"] = item.evidence
    return result


def bom_item_to_component_dict(item: BomItem) -> dict[str, Any]:
    """Serialize only component fields for a cabinet-local BOM."""
    result = {
        "item_id": item.item_id,
        "material_name": item.material_name,
        "specification": item.specification,
        "unit": item.unit,
        "quantity": item.quantity,
        "quantity_scope": item.quantity_scope,
        "brand": item.brand,
    }
    if item.evidence:
        result["evidence"] = item.evidence
    return result


def cabinet_to_bom_dict(cabinet: CabinetBom) -> dict[str, Any]:
    return {
        "cabinet_id": cabinet.cabinet_id,
        "cabinet_no": cabinet.cabinet_no,
        "cabinet_name": cabinet.cabinet_name,
        "cabinet_type": cabinet.cabinet_type,
        "cabinet_specification": cabinet.cabinet_specification,
        "cabinet_quantity": cabinet.cabinet_quantity,
        "quantity_source": cabinet.quantity_source,
        "quantity_scope": cabinet.quantity_scope,
        "quantity_evidence": cabinet.quantity_evidence,
        "quantity_conflict": cabinet.quantity_conflict,
        "unit": cabinet.unit,
        "evidence": cabinet.evidence,
        "needs_confirmation": cabinet.needs_confirmation,
    }


def cabinet_source_to_bom_dict(cabinet: CabinetBom, items: list[BomItem]) -> dict[str, Any]:
    """Serialize the canonical source BOM as one cabinet with local items."""
    result = cabinet_to_bom_dict(cabinet)
    result["items"] = [bom_item_to_component_dict(item) for item in items]
    return result


def cabinet_bom_to_bom_dict(cabinet: CabinetBom, items: list[BomItem], *, priced: bool = False) -> dict[str, Any]:
    """Serialize a cabinet together with its cabinet-local component BOM."""
    result = cabinet_to_bom_dict(cabinet)
    serializer = bom_item_to_quote_dict if priced else bom_item_to_bom_dict
    result["items"] = [serializer(item) for item in items]
    return result


def bom_result_to_dict(
    cabinets: list[CabinetBom],
    items: list[BomItem],
    *,
    priced: bool = False,
    metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Serialize one canonical BOM file: cabinet metadata plus flat items."""
    serializer = bom_item_to_quote_dict if priced else bom_item_to_bom_dict
    cabinet_keys = {
        "|".join(part.strip().casefold() for part in (cabinet.cabinet_no, cabinet.cabinet_name or "") if part.strip()): cabinet.cabinet_id
        for cabinet in cabinets
    }
    serialized_items = []
    for item in items:
        row = serializer(item)
        if not row.get("cabinet_id"):
            key = "|".join(part.strip().casefold() for part in (item.cabinet_no, item.cabinet_name or "") if part.strip())
            if key in cabinet_keys:
                row["cabinet_id"] = cabinet_keys[key]
        serialized_items.append(row)
    result = dict(metadata or {})
    result["cabinets"] = [cabinet_to_bom_dict(cabinet) for cabinet in cabinets]
    result["items"] = serialized_items
    return result


def bom_item_to_quote_dict(item: BomItem) -> dict[str, Any]:
    """Append pricing fields only after the fusion BOM enters the quote stage."""
    result = bom_item_to_bom_dict(item)
    result.update({
        "unit_price": item.unit_price,
        "amount": item.amount,
        "price_type": item.price_type,
        "price_source": item.price_source,
        "price_confidence": item.price_confidence,
        "price_observed_at": item.price_observed_at,
    })
    return result


@dataclass
class AnalysisReport:
    project: str
    input_pdf: str
    rendered_pages: list[str] = field(default_factory=list)
    facts: DrawingFact = field(default_factory=DrawingFact)
    bom: list[BomItem] = field(default_factory=list)
    cabinets: list[CabinetBom] = field(default_factory=list)
    summary: list[dict[str, Any]] = field(default_factory=list)
    quote: dict[str, Any] = field(default_factory=dict)
    issues: list[dict[str, Any]] = field(default_factory=list)
    status: str = "created"
    generated_at: str = ""
    model_info: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self, include_pricing: bool = True) -> dict[str, Any]:
        payload = asdict(self)
        if not include_pricing:
            payload["bom"] = [bom_item_to_bom_dict(item) for item in self.bom]
        else:
            payload["bom"] = [bom_item_to_quote_dict(item) for item in self.bom]
        payload["cabinets"] = [cabinet_to_bom_dict(cabinet) for cabinet in self.cabinets]
        return payload
