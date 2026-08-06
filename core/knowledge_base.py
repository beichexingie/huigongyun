from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from core.models import BomItem


class KnowledgeBase:
    """Small, file-backed matcher for product candidates and accessory rules."""

    def __init__(self, root: Path) -> None:
        # Keep the database usable in a clean checkout, while retaining the
        # generated-data location used by existing installations.
        packaged = root / "knowledge_base"
        runtime = root / ".huigongyun_data" / "knowledge_base"
        self.directory = packaged if (packaged / "product_catalog.json").is_file() else runtime
        self.products = self._load("product_catalog.json").get("records", [])
        self.rules = self._load("accessory_rules.json").get("rules", [])
        self.prices = self._load("price_observations.json").get("records", [])
        self.templates = self._load("cabinet_templates.json").get("templates", [])
        self.quote_defaults = self._load("quote_defaults.json")
        self.overrides = self._load("manual_overrides.json").get("overrides", [])

    def _load(self, name: str) -> dict[str, Any]:
        path = self.directory / name
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _norm(value: Any) -> str:
        text = str(value or "").lower()
        return re.sub(r"[\s_\-/\\,，。:：()（）]+", "", text)

    @staticmethod
    def _calibration_only(product: dict[str, Any]) -> bool:
        evidence = " ".join(str(value) for value in product.get("evidence") or [])
        return "参考报价" in evidence or "参考输出" in evidence

    def _find_product(self, text: str, product_id: str | None = None) -> dict[str, Any] | None:
        if product_id:
            for product in self.products:
                if product.get("product_id") == product_id:
                    return product
        normalized = self._norm(text)
        best: tuple[int, dict[str, Any]] | None = None
        for product in self.products:
            if self._calibration_only(product):
                continue
            terms = [product.get("canonical_name"), product.get("model"), product.get("brand")]
            terms.extend(product.get("aliases") or [])
            for term in terms:
                needle = self._norm(term)
                if needle and needle in normalized:
                    score = len(needle)
                    if best is None or score > best[0]:
                        best = (score, product)
        return best[1] if best else None

    def _candidate_product(self, product_ids: list[str]) -> dict[str, Any] | None:
        for product_id in product_ids:
            candidate = self._find_product("", product_id)
            if candidate and not self._calibration_only(candidate):
                return candidate
        return None

    @staticmethod
    def _same_material(left: BomItem, name: str, specification: str | None) -> bool:
        norm = KnowledgeBase._norm
        return norm(left.material_name) == norm(name) and (
            not specification or norm(left.specification) == norm(specification)
        )

    def enrich_products(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        matched = 0
        for item in items:
            search_text = " ".join(
                part for part in (item.material_name, item.specification, item.brand) if part
            )
            product = self._find_product(search_text)
            if not product:
                continue
            matched += 1
            if not item.product_id:
                item.product_id = product.get("product_id")
            changed = False
            if not item.brand and product.get("brand"):
                item.brand = product["brand"]
                changed = True
            if not item.specification and product.get("model"):
                item.specification = product["model"]
                changed = True
            if changed:
                item.evidence = (
                    f"{item.evidence}; 本地产品目录匹配 {product.get('product_id')}"
                )
                item.confidence = max(
                    item.confidence,
                    min(float(product.get("confidence", 0.0) or 0.0), 0.85),
                )
                item.needs_confirmation = True
                if not getattr(item, "selection_source", None) or item.selection_source == "model":
                    item.selection_source = "database"
        return items, {"product_matches": matched}

    def add_accessories(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        added = 0
        grouped: dict[str, list[BomItem]] = {}
        for item in items:
            grouped.setdefault(item.cabinet_no, []).append(item)

        for cabinet_no, cabinet_items in grouped.items():
            source_text = " ".join(
                f"{item.material_name} {item.specification or ''}" for item in cabinet_items
            )
            normalized_source = self._norm(source_text)
            for rule in self.rules:
                trigger = rule.get("trigger") or {}
                aliases = (trigger.get("any_material_alias") or []) + (trigger.get("cabinet_type_alias") or [])
                if aliases and not any(self._norm(alias) in normalized_source for alias in aliases):
                    continue
                if trigger.get("cabinet_present") and not cabinet_items:
                    continue
                only_if = trigger.get("only_if") or []
                if only_if and not any(
                    self._norm(condition) in normalized_source for condition in only_if
                ):
                    continue
                for output in rule.get("outputs") or []:
                    name = str(output.get("canonical_name") or "").strip()
                    if not name:
                        continue
                    specification = output.get("specification") or None
                    if any(self._same_material(item, name, specification) for item in cabinet_items):
                        continue
                    product = self._candidate_product(output.get("candidate_product_ids") or [])
                    quantity_formula = str(output.get("quantity_formula") or "")
                    # Conditional accessories such as OF/MX/door handles cannot
                    # be assumed from a main breaker alone.  Keep them out of
                    # the automatic BOM until a drawing/configuration fact exists.
                    if quantity_formula.startswith("0 unless"):
                        continue
                    quantity = self._quantity_from_formula(quantity_formula, cabinet_items, aliases)
                    evidence = str(rule.get("evidence") or "本地附件规则")
                    if product:
                        brand = product.get("brand")
                        specification = product.get("model") or specification
                        evidence = f"{evidence}; 候选目录 {product.get('product_id')}"
                    else:
                        brand = None
                    cabinet_items.append(
                        BomItem(
                            item_id=uuid.uuid4().hex[:10],
                            cabinet_no=cabinet_no,
                            material_name=name,
                            specification=specification,
                            unit=str(output.get("unit") or "项"),
                            quantity=quantity,
                            brand=brand,
                            source_type="rule_inferred",
                            evidence=evidence,
                            confidence=float(rule.get("confidence", 0.0) or 0.0),
                            needs_confirmation=True,
                            selection_source="database",
                            product_id=product.get("product_id") if product else None,
                        )
                    )
                    added += 1
        return [item for values in grouped.values() for item in values], {"accessories_added": added}

    def _quantity_from_formula(
        self,
        formula: str,
        cabinet_items: list[BomItem],
        trigger_aliases: list[str],
    ) -> float | None:
        if formula == "1 per cabinet section":
            return 1
        if not formula.startswith("1 per "):
            return None
        # Aggregate an explicit number of matching source components.  If the
        # source only says a device exists but does not quantify it, preserve
        # an unknown quantity rather than silently assigning one.
        total = 0.0
        found = False
        aliases = [self._norm(alias) for alias in trigger_aliases if alias]
        for item in cabinet_items:
            item_text = self._norm(f"{item.material_name} {item.specification or ''}")
            if not any(alias in item_text for alias in aliases):
                continue
            found = True
            if not isinstance(item.quantity, (int, float)):
                return None
            total += float(item.quantity)
        return total if found else None

    def prompt_context(self, text: str, project_input: str = "", limit: int = 12_000) -> str:
        """Return matching catalogue/rule advice for a model prompt.

        This is advisory context only.  The prompt explicitly tells the model
        that values in the project input outrank these defaults.
        """
        normalized = self._norm(" ".join((text, project_input)))
        matches: list[dict[str, Any]] = []
        for product in self.products:
            terms = [product.get("canonical_name"), product.get("model"), product.get("brand")]
            terms.extend(product.get("aliases") or [])
            if self._calibration_only(product):
                continue
            if any(self._norm(term) and self._norm(term) in normalized for term in terms):
                matches.append(product)
        matched_rules: list[dict[str, Any]] = []
        for rule in self.rules:
            aliases = (rule.get("trigger") or {}).get("any_material_alias") or []
            if any(self._norm(alias) in normalized for alias in aliases if alias):
                matched_rules.append(rule)
        matched_templates = [template for template in self.templates if any(
            self._norm(alias) in normalized
            for alias in template.get("cabinet_aliases") or []
            if alias
        )]
        payload = {
            "matched_products": [
                {key: product.get(key) for key in (
                    "product_id", "canonical_name", "brand", "model", "spec_pattern",
                    "unit", "selection_rule", "confidence"
                )}
                for product in matches[:30]
            ],
            "matched_accessory_rules": matched_rules[:12],
            "matched_cabinet_templates": matched_templates[:4],
        }
        rendered = json.dumps(payload, ensure_ascii=False, indent=2)
        return rendered[:limit] + ("\n…(知识库提示已截断)" if len(rendered) > limit else "")

    def price_for_item(self, item: BomItem) -> dict[str, Any] | None:
        """Find a current, explicitly runtime-eligible observation.

        Sample reference prices are deliberately excluded.  A missing price is
        represented by ``None`` and must be confirmed or estimated separately.
        """
        candidates: list[dict[str, Any]] = []
        item_text = self._norm(" ".join((item.material_name, item.specification or "", item.brand or "")))
        for record in self.prices:
            if not record.get("runtime_eligible") or not isinstance(record.get("price"), (int, float)):
                continue
            if record.get("product_id") and getattr(item, "product_id", None) == record.get("product_id"):
                candidates.append(record)
                continue
            model = self._norm(record.get("model"))
            if model and model in item_text:
                candidates.append(record)
        if not candidates:
            for override in self.overrides:
                if self._norm(override.get("material_name")) == self._norm(item.material_name) and isinstance(override.get("unit_price"), (int, float)):
                    return {
                        "price": float(override["unit_price"]),
                        "price_type": "manual_override",
                        "price_source": "manual_overrides.json",
                        "price_confidence": 1.0,
                        "observed_at": None,
                    }
            return None
        record = sorted(candidates, key=lambda value: str(value.get("observed_at") or ""), reverse=True)[0]
        return {
            "price": float(record["price"]),
            "price_type": str(record.get("price_type") or "listed"),
            "price_source": str(record.get("source_url") or record.get("source_kind") or "knowledge_base"),
            "price_confidence": float(record.get("confidence", 0.7) or 0.7),
            "observed_at": record.get("observed_at"),
        }

    def apply(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        items, product_stats = self.enrich_products(items)
        items, accessory_stats = self.add_accessories(items)
        stats = {**product_stats, **accessory_stats, "runtime_prices_applied": 0}
        return items, stats


def apply_knowledge_base(items: list[BomItem], root: Path) -> tuple[list[BomItem], dict[str, int]]:
    return KnowledgeBase(root).apply(items)
