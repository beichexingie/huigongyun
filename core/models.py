from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass
class Evidence:
    source: str
    detail: str
    page: Optional[int] = None
    confidence: float = 0.0


@dataclass
class Cabinet:
    cabinet_no: str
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
    specification: Optional[str] = None
    unit: str = "项"
    quantity: Optional[float] = None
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
class AnalysisReport:
    project: str
    input_pdf: str
    rendered_pages: list[str] = field(default_factory=list)
    facts: DrawingFact = field(default_factory=DrawingFact)
    bom: list[BomItem] = field(default_factory=list)
    summary: list[dict[str, Any]] = field(default_factory=list)
    quote: dict[str, Any] = field(default_factory=dict)
    issues: list[dict[str, Any]] = field(default_factory=list)
    status: str = "created"
    generated_at: str = ""
    model_info: dict[str, Any] = field(default_factory=dict)
    artifacts: dict[str, Any] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
