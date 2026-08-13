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
    def _electrical_tokens(value: Any) -> tuple[set[int], set[int]]:
        """Extract explicit current and pole counts for safe catalogue matching."""
        text = str(value or "").upper()
        currents = {
            int(match)
            for match in re.findall(r"(?<!\d)(\d{1,4})\s*A\b", text)
        }
        poles = {
            int(match)
            for match in re.findall(r"(?<!\d)(\d)\s*P\b", text)
        }
        return currents, poles

    @classmethod
    def _product_compatible(cls, product: dict[str, Any], item_text: str) -> bool:
        """Reject generic catalogue matches with a contradictory rating.

        A product's canonical category name (for example ``塑壳断路器``) is
        useful as a fallback, but must not make a 160A item inherit a 630A
        catalogue record merely because both are MCCBs.
        """
        item_currents, item_poles = cls._electrical_tokens(item_text)
        product_text = " ".join(
            str(product.get(key) or "")
            for key in ("canonical_name", "model", "spec_pattern", "aliases")
        )
        product_currents, product_poles = cls._electrical_tokens(product_text)
        if item_currents and product_currents and not item_currents.intersection(product_currents):
            return False
        if item_poles and product_poles and not item_poles.intersection(product_poles):
            return False
        return True

    @staticmethod
    def _calibration_only(product: dict[str, Any]) -> bool:
        evidence = " ".join(str(value) for value in product.get("evidence") or [])
        # A catalogue record may cite a sample quotation *and* an explicit
        # project input list.  Only exclude records supported exclusively by
        # a reference output; otherwise we would discard valid B/C input
        # evidence and fail to fill brand/model for normal products.
        sources = [str(value) for value in product.get("evidence") or []]
        if not sources:
            return False
        return all("参考报价" in value or "参考输出" in value for value in sources)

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
                if needle and needle in normalized and self._product_compatible(product, text):
                    # Exact model/alias matches outrank a generic category
                    # match.  This also makes the chosen model deterministic
                    # when several products share the same family name.
                    score = len(needle)
                    if term == product.get("model"):
                        score += 20
                    if term in (product.get("aliases") or []):
                        score += 10
                    if best is None or score > best[0]:
                        best = (score, product)
        return best[1] if best else None

    def _candidate_product(self, product_ids: list[str]) -> dict[str, Any] | None:
        for product_id in product_ids:
            candidate = self._find_product("", product_id)
            if candidate and not self._calibration_only(candidate):
                return candidate
        return None

    def _find_product_by_rating(self, current: int, poles: int) -> dict[str, Any] | None:
        """Find a runtime-eligible product by structured rating tokens."""
        best: tuple[float, dict[str, Any]] | None = None
        for product in self.products:
            if self._calibration_only(product):
                continue
            text = " ".join(
                str(product.get(key) or "")
                for key in ("canonical_name", "model", "spec_pattern", "aliases")
            )
            currents, product_poles = self._electrical_tokens(text)
            if current not in currents or poles not in product_poles:
                continue
            score = float(product.get("confidence", 0.0) or 0.0)
            if "断路器" in text or "开关" in text:
                score += 1.0
            if best is None or score > best[0]:
                best = (score, product)
        return best[1] if best else None

    @staticmethod
    def _same_material(left: BomItem, name: str, specification: str | None) -> bool:
        norm = KnowledgeBase._norm
        return norm(left.material_name) == norm(name) and (
            not specification or norm(left.specification) == norm(specification)
        )

    _FUNCTIONAL_ALIASES: dict[str, tuple[str, ...]] = {
        "ATS控制器": ("ats控制器", "d控制器", "双电源控制器"),
        "SPD专用后备保护": ("spd专用后备保护", "spd断路器", "防雷器前端保护开关", "iscb"),
        "分励脱扣器": ("分励脱扣器", "分励", "mx"),
        "延伸旋转手柄": ("延伸旋转手柄", "旋转手柄", "门外手柄"),
        "DV/DT滤波器": ("dvdt滤波器", "dv/dt滤波器", "输出滤波器"),
        "母排绝缘支撑件": ("母排绝缘支撑", "铜排绝缘支撑"),
        "零线排": ("零线排", "中性线排", "n排"),
        "保护地线排": ("保护地线排", "接地排", "pe排"),
        "柜内动力/控制导线": ("柜内导线", "柜内动力导线", "柜内连接导线", "柜内电力导线"),
        "线槽及线缆固定件": ("线槽", "线缆固定", "固定条"),
        "端子、端板和标记条": ("端子", "端板", "标记条", "线号", "回路标签"),
    }

    _CONDITIONAL_OUTPUT_REQUIREMENTS: dict[str, tuple[str, ...]] = {
        "分励脱扣器": ("分励", "mx", "远程脱扣", "消防脱扣", "紧急脱扣", "联锁"),
        "延伸旋转手柄": ("旋转手柄", "门板操作", "门外操作", "柜外操作"),
        "DV/DT滤波器": ("dv/dt", "dvdt", "输出滤波", "长电缆"),
    }

    @classmethod
    def _has_material_alias(cls, items: list[BomItem], aliases: tuple[str, ...]) -> bool:
        """Return whether a functional material category is already present.

        A drawing may say ``交流零线排`` while a local rule calls it ``零线排``.
        Exact-name comparison would add a duplicate.  These aliases are only
        used for stable, low-risk cabinet fabrication accessories.
        """
        normalized_aliases = tuple(cls._norm(alias) for alias in aliases)
        for item in items:
            text = cls._norm(f"{item.material_name} {item.specification or ''}")
            if any(alias and alias in text for alias in normalized_aliases):
                return True
        return False

    @classmethod
    def _is_cabinet_context(cls, items: list[BomItem]) -> bool:
        """Whether a group represents a physical cabinet, panel or box.

        Component lists (especially the project-D process equipment list) can
        contain breakers and motors without describing an enclosure.  Basic
        cabinet fabrication materials must never be inferred for those rows.
        """
        markers = ("柜", "屏", "配电箱", "箱柜", "mcc", "blokset", "prisma")
        for item in items:
            text = cls._norm(" ".join((item.material_name, item.specification or "", item.evidence or "")))
            if any(cls._norm(marker) in text for marker in markers):
                return True
        return False

    def add_baseline_accessories(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        """Add deterministic, reviewable essentials for an identified cabinet.

        This deliberately covers only wiring/earthing and busbar support.  It
        avoids guessing functional equipment such as fans, relays or ATS
        accessories, but prevents a single conservative model response from
        deleting all basic manufacturing materials.
        """
        added = 0
        grouped: dict[str, list[BomItem]] = {}
        for item in items:
            grouped.setdefault(item.cabinet_no, []).append(item)

        for cabinet_no, cabinet_items in grouped.items():
            # A partial retrofit list intentionally contains only replaced or
            # added materials.  Never expand it into a complete new cabinet.
            if any(item.procurement_scope in {"replacement", "addition"} for item in cabinet_items):
                continue
            if not self._is_cabinet_context(cabinet_items):
                continue
            text = self._norm(" ".join(
                f"{item.material_name} {item.specification or ''}" for item in cabinet_items
            ))
            has_breaker = any(token in text for token in (
                "断路器", "开关", "mccb", "mcb", "nsx", "ic65",
            ))
            has_busbar = any(token in text for token in ("母排", "母线"))
            if not has_breaker and not has_busbar:
                continue

            baseline: list[tuple[str, tuple[str, ...], str, str, float]] = []
            if has_breaker:
                baseline.extend([
                    ("柜内动力/控制导线", ("柜内导线", "柜内动力导线", "柜内连接导线", "柜内电力导线", "柜内动力控制导线"), "截面、颜色和耐压等级按回路及规范核定", "米", 0.68),
                    ("线槽及线缆固定件", ("线槽", "线缆固定", "线缆固定条", "固定件"), "按柜体宽度、深度和线缆数量核算", "套", 0.68),
                    ("端子、端板和标记条", ("端子", "端板", "标记条", "线号", "回路标签"), "按进出线回路端子数量核算", "套", 0.65),
                    ("接地连接导线及连接件", ("接地连接", "接地编织带", "接地螺栓"), "柜体、门板与保护地线排的连接材料", "套", 0.62),
                ])
            if has_busbar:
                baseline.extend([
                    ("母排绝缘支撑件", ("母排绝缘支撑", "铜排绝缘支撑"), "按母排截面、短时耐受电流和柜型匹配", "套", 0.70),
                    ("零线排", ("零线排", "中性线排"), "按项目要求，通常为相线截面的50%或图纸指定", "套", 0.70),
                    ("保护地线排", ("保护地线排", "接地排", "pe排"), "按项目要求，必要时与机架可靠连接", "套", 0.70),
                ])
            for name, aliases, specification, unit, confidence in baseline:
                if self._has_material_alias(cabinet_items, aliases + (name,)):
                    continue
                cabinet_items.append(BomItem(
                    item_id=uuid.uuid4().hex[:10],
                    cabinet_no=cabinet_no,
                    material_name=name,
                    specification=specification,
                    unit=unit,
                    quantity=1,
                    source_type="rule_inferred",
                    evidence="基础辅材规则：柜内已识别断路器/母排，补充制造所需布线、端子、接地或母排支撑材料。",
                    confidence=confidence,
                    needs_confirmation=True,
                    selection_source="database",
                ))
                added += 1
        return [item for values in grouped.values() for item in values], {"baseline_accessories_added": added}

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

    def apply_category_brand_defaults(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        """Fill a reviewable brand family when category/specification is clear.

        Exact input, drawing, web and catalogue matches have already run.  A
        category default never invents an exact catalogue number and never
        overwrites an existing brand.  It uses only brands already represented
        by runtime-eligible input-backed catalogue records.
        """
        applied = 0
        for item in items:
            if item.brand:
                continue
            text = self._norm(f"{item.material_name} {item.specification or ''}")
            brand: str | None = None
            reason = ""
            if any(token in text for token in ("塑壳断路器", "塑壳开关", "微型断路器", "微断开关", "框架断路器", "nsx", "ic65", "mt50", "mt40")):
                brand, reason = "施耐德电气", "本地目录和项目中同类别元件均采用施耐德电气系列，作为预算默认选型"
            elif any(token in text for token in ("多功能电表", "多功能表", "pm4101", "pm4633", "pm5350")):
                brand, reason = "施耐德电气", "本地目录中同类别仪表采用施耐德电气系列，作为预算默认选型"
            elif any(token in text for token in ("双电源", "ats", "wts", "atmt")):
                brand, reason = "施耐德万高", "本地目录中双电源装置采用施耐德万高系列，作为预算默认选型"
            elif any(token in text for token in ("浪涌保护器", "防雷器", "spd", "iprf")):
                brand, reason = "施耐德电气", "本地目录中浪涌保护器采用施耐德电气系列，作为预算默认选型"
            elif any(token in text for token in ("变频器", "软起动器", "atv630", "atv930", "ats480")):
                brand, reason = "施耐德电气", "本地目录中驱动/软起产品采用施耐德电气系列，作为预算默认选型"
            if not brand:
                continue
            item.brand = brand
            item.needs_confirmation = True
            item.evidence = f"{item.evidence}; {reason}，具体型号由文本模型或人工复核。".strip("; ")
            if item.selection_source == "model":
                item.selection_source = "database"
            applied += 1
        return items, {"category_brand_defaults_applied": applied}

    @classmethod
    def _selection_priority(cls, item: BomItem) -> int:
        return {
            "input": 4,
            "drawing": 3,
            "web_research": 2,
            "model": 2,
            "database": 1,
        }.get(item.selection_source, 0) + (1 if item.source_type == "drawing_direct" else 0)

    @classmethod
    def _material_family(cls, item: BomItem) -> str:
        text = cls._norm(f"{item.material_name} {item.specification or ''}")
        families = (
            ("physical_partition", ("物理隔断",)),
            ("pe_bar", ("保护地线排", "保护地线", "接地排", "pe排")),
            ("neutral_bar", ("交流零线排", "零线母排", "零线排", "中性线排", "n排")),
            ("wire_fixing", ("线缆固定条", "固定条", "线缆固定件")),
            ("label", ("空气开关空白标签", "回路标签", "线号管", "标记条")),
        )
        for family, aliases in families:
            if any(cls._norm(alias) in text for alias in aliases):
                return family
        return text

    @classmethod
    def consolidate_materials(cls, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        """Remove obvious direct/inferred duplicates without changing scope.

        The drawing row wins over an inferred row for the same functional
        material.  Rows with the same family, specification and source are
        quantity-merged; unrelated ratings or cabinets remain separate.
        """
        grouped: dict[str, list[BomItem]] = {}
        for item in items:
            grouped.setdefault(item.cabinet_no, []).append(item)
        output: list[BomItem] = []
        removed = 0
        merged = 0
        for cabinet_no, cabinet_items in grouped.items():
            kept: list[BomItem] = []
            for item in cabinet_items:
                family = cls._material_family(item)
                spec = cls._norm(item.specification)
                duplicate = next(
                    (
                        existing for existing in kept
                        if cls._material_family(existing) == family
                        and (
                            spec == cls._norm(existing.specification)
                            or family in {"physical_partition", "pe_bar", "neutral_bar"}
                        )
                    ),
                    None,
                )
                if duplicate is None:
                    # If a direct row already exists for a functional family,
                    # an inferred row is not an additional purchase line.
                    direct_family = next(
                        (
                            existing for existing in kept
                            if cls._material_family(existing) == family
                            and existing.source_type == "drawing_direct"
                            and item.source_type != "drawing_direct"
                            and family in {"physical_partition", "pe_bar", "neutral_bar"}
                        ),
                        None,
                    )
                    if direct_family is not None:
                        removed += 1
                        continue
                    kept.append(item)
                    continue
                if (
                    duplicate.source_type == "drawing_direct"
                    and item.source_type != "drawing_direct"
                ):
                    removed += 1
                    continue
                if cls._selection_priority(item) > cls._selection_priority(duplicate):
                    kept.remove(duplicate)
                    kept.append(item)
                    removed += 1
                    continue
                if (
                    duplicate.unit == item.unit
                    and isinstance(duplicate.quantity, (int, float))
                    and isinstance(item.quantity, (int, float))
                ):
                    duplicate.quantity = float(duplicate.quantity) + float(item.quantity)
                    duplicate.evidence = f"{duplicate.evidence}; 已合并同柜同类重复行".strip("; ")
                    merged += 1
                else:
                    removed += 1
            output.extend(kept)
        return output, {"duplicate_material_rows_removed": removed, "duplicate_material_rows_merged": merged}

    def apply_deterministic_component_defaults(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        """Choose one quoteable default for common main components.

        This is the offline fallback after text/network selection.  It never
        overwrites a value from input, drawing or the model.
        """
        applied = 0
        for item in items:
            if item.procurement_scope in {"reuse", "removal"}:
                continue
            has_brand = bool(item.brand and "候选" not in item.brand and "未确定" not in item.brand)
            has_model = bool(
                item.specification
                and "未指定" not in item.specification
                and "规格未标注" not in item.specification
                and not re.fullmatch(r"\d{1,4}\s*A\s*[/／]\s*\d\s*P", item.specification, re.IGNORECASE)
            )
            text = self._norm(f"{item.material_name} {item.specification or ''} {item.evidence or ''}")
            product: dict[str, Any] | None = None
            if ("63a" in text or "63a" in self._norm(item.specification)) and "3p" in text:
                product = self._find_product_by_rating(63, 3) or self._find_product("63A/3P")
            elif ("63a" in text or "63a" in self._norm(item.specification)) and "2p" in text:
                product = self._find_product_by_rating(63, 2) or self._find_product("63A/2P")
            elif "250a" in text and "3p" in text:
                product = self._find_product("250A/3P")
            elif "160a" in text and any(token in text for token in ("断路器", "开关")):
                # The catalogue has no exact 160A record.  Keep the
                # manufacturer/series choice explicit without pretending that
                # a 250A product is a 160A match.
                if not has_brand:
                    item.brand = "施耐德电气"
                if not has_model:
                    item.specification = "NSX250N Mic2.2（160A脱扣整定，预算默认）"
                item.selection_source = "database"
                item.needs_confirmation = True
                item.evidence = (
                    f"{item.evidence}; 本地目录缺少160A精确记录，预算默认采用施耐德NSX250N系列"
                    "并按160A脱扣整定，正式型号需人工确认。"
                ).strip("; ")
                applied += 1
                continue
            elif any(token in text for token in ("ats", "双电源转换", "双电源开关", "双电源装置")):
                product = self._find_product("WTS400")
            elif any(token in text for token in ("多功能电表", "多功能表", "电表")):
                product = self._find_product("PM4101")
            elif any(token in text for token in ("防雷器", "浪涌保护器", "spd")):
                if not has_brand:
                    item.brand = "施耐德电气"
                if not has_model:
                    item.specification = "iPRD40r 3P+N（不小于40kA，预算默认）"
                item.selection_source = "database"
                item.needs_confirmation = True
                item.evidence = (
                    f"{item.evidence}; 本地目录未提供精确防雷参数，预算默认采用施耐德iPRD40r"
                    "系列，正式型号需按系统参数确认。"
                ).strip("; ")
                applied += 1
                continue
            if product:
                changed = False
                if not has_brand and product.get("brand"):
                    item.brand = str(product["brand"])
                    changed = True
                if not has_model and product.get("model"):
                    item.specification = str(product["model"])
                    item.product_id = product.get("product_id")
                    changed = True
                if changed:
                    item.selection_source = "database"
                    item.needs_confirmation = True
                    item.evidence = (
                        f"{item.evidence}; 本地目录预算默认选型为 "
                        f"{product.get('brand')} {product.get('model')}，可人工替换。"
                    ).strip("; ")
                    applied += 1
        return items, {"deterministic_component_defaults_applied": applied}

    @staticmethod
    def _unresolved_brand(value: Any) -> bool:
        text = str(value or "").strip()
        return not text or any(token in text for token in (
            "候选", "未确定", "未指定", "待确认", "国产通用件",
            "成套柜厂家", "柜体厂家自制", "厂家配套", "预算默认厂商",
            "默认厂商", "预算厂商", "通用厂商",
        ))

    @staticmethod
    def _unresolved_spec(value: Any) -> bool:
        text = str(value or "").strip()
        if not text:
            return True
        if re.fullmatch(r"\d{1,4}\s*A\s*[/／]\s*\d\s*P", text, re.IGNORECASE):
            return True
        if any(token in text for token in (
            "候选", "未确定", "未指定型号", "规格未标注", "预算暂定",
            "预算默认规格", "默认规格", "通用规格", "通用成套辅材",
            # Legacy reports sometimes kept an engineering description in
            # the model/specification column.  These are not quoteable
            # product identifiers and must be replaced by the category
            # default in the final normalization pass.
            "柜内两侧", "柜内布线用", "用于固定", "用于导线标识",
            "用于导线连接", "三相出线母排", "可靠接地", "按接地要求",
            "空白标签", "位于A", "位于B", "位于配电区域",
        )):
            return True
        if any(token in text for token in (
            "具备", "按图纸", "按柜体", "按回路", "按规范", "符合国标",
            "不小于", "不少于", "根据", "截面", "颜色和耐压",
        )):
            return True
        # Long prose such as “按柜体宽度、深度和线缆数量核算” is an
        # engineering note, not a quoteable model/specification.  Replace it
        # with a concise budget default in the final pass.
        return len(text) > 6 and not re.search(r"[A-Za-z0-9]", text)

    def apply_quoteable_defaults(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        """Guarantee one quoteable brand and model/specification per purchase row.

        These are explicitly budget defaults for custom enclosures and generic
        fabrication accessories.  They are never presented as drawing facts
        and can be replaced by a human before issuing a formal quotation.
        """
        applied = 0
        for item in items:
            if item.procurement_scope in {"reuse", "removal"}:
                continue
            text = self._norm(f"{item.material_name} {item.specification or ''}")
            brand: str | None = None
            model: str | None = None
            if any(token in text for token in ("柜体", "配电屏", "配电柜", "机架", "机柜", "箱体")):
                brand, model = "施耐德电气", "PrismaSeT P金属框架成套柜体（按图纸尺寸定制）"
            elif "物理隔断" in text:
                brand, model = "施耐德电气", "PrismaSeT P柜内物理隔断（定制）"
            elif any(token in text for token in ("母排", "母线", "铜排")):
                brand, model = "施耐德电气", "Linergy BS T2紫铜母排系统（截面按额定电流核定）"
            elif any(token in text for token in ("零线排", "中性线排", "n排")):
                brand, model = "施耐德电气", "Linergy N中性线排（端子数量按图纸核定）"
            elif any(token in text for token in ("保护地线排", "接地排", "pe排")):
                brand, model = "施耐德电气", "Linergy PE保护地线排（端子数量按输出回路核定）"
            elif any(token in text for token in ("线槽", "固定条", "固定件", "扎带")):
                brand, model = "施耐德电气", "Linergy TR线槽及线缆固定件（规格按柜体配线核定）"
            elif any(token in text for token in ("端子", "端板", "线号", "标签", "标记")):
                brand, model = "菲尼克斯电气", "UK5N接线端子及标记条（规格按导线核定）"
            elif any(token in text for token in ("导线", "电缆", "接地连接", "编织带", "接地螺栓")):
                brand, model = "远东电缆", "BVR-450/750V铜芯软线及接地连接件（截面按回路核定）"
            elif any(token in text for token in ("安装支架", "支架", "底座", "进线孔", "门", "侧板")):
                brand, model = "施耐德电气", "PrismaSeT P柜体安装附件（按柜体结构定制）"
            elif "多功能电表" in text or "多功能表" in text:
                brand, model = "施耐德电气", "PM2100"
            elif "防雷" in text or "浪涌" in text:
                brand, model = "施耐德电气", "iPRD 40r 40kA/4P"
            elif "ats控制器" in text or "双电源控制器" in text:
                brand, model = "施耐德万高", "WATSGB-160/4P 配套D型控制器"
            elif "ats" in text or "双电源" in text:
                brand, model = "施耐德万高", "WATSGB-160/4P"
            elif "断路器" in text or "开关" in text:
                brand, model = "施耐德电气", "通用塑壳/微型断路器系列，按额定值核定"
            else:
                brand, model = "施耐德电气", "PrismaSeT P柜内通用附件（规格按图纸和规范核定）"

            changed = False
            if self._unresolved_brand(item.brand):
                item.brand = brand
                changed = True
            if self._unresolved_spec(item.specification):
                item.specification = model
                changed = True
            if changed:
                item.selection_source = item.selection_source if item.selection_source in {"input", "drawing"} else "model"
                item.needs_confirmation = True
                item.evidence = (
                    f"{item.evidence}; 预算默认选型：{item.brand} {item.specification}，可人工替换。"
                ).strip("; ")
                applied += 1
        return items, {"quoteable_defaults_applied": applied}

    @classmethod
    def normalize_brand_model_fields(cls, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        """Keep manufacturer and model in separate, internally consistent fields."""
        changed_count = 0
        invalid_brand_tokens = (
            "预算默认厂商", "默认厂商", "预算厂商", "通用厂商",
            "国产通用件", "成套柜厂家", "柜体厂家自制", "厂家配套",
            "未确定", "未指定", "候选",
        )
        for item in items:
            original_brand = str(item.brand or "").strip()
            original_spec = str(item.specification or "").strip()
            brand = original_brand
            spec = original_spec
            combined = f"{brand} {spec}".strip()
            normalized = cls._norm(combined)

            # Model-family evidence is stronger than a generic/mismatched
            # manufacturer returned by the text model.
            family_brand = None
            if any(token in normalized for token in ("nsx", "ic65", "iprd", "pm2100", "pm4101", "pm4633", "pm5350", "prismaset", "linergy")):
                family_brand = "施耐德电气"
            elif any(token in normalized for token in ("watsgb", "wts", "atmt")):
                family_brand = "施耐德万高"
            elif any(token in normalized for token in ("uk5n", "uk5hesi", "phoenix")):
                family_brand = "菲尼克斯电气"
            elif "bvr" in normalized or "远东" in normalized:
                family_brand = "远东电缆"

            if any(token in brand for token in invalid_brand_tokens):
                brand = ""

            # Strip known model text accidentally placed in the brand column.
            for model_token in (
                "PrismaSeT P", "Linergy BS", "Linergy N", "Linergy PE",
                "NSX160F", "NSX160N Mic2.2", "NSX250N Mic2.2",
                "NSX100F", "NSX100N Mic2.2", "ATMT25 H1",
                "PM5350", "PM2100", "UK5N", "BVR",
            ):
                if model_token.casefold() in brand.casefold():
                    brand = re.sub(re.escape(model_token), "", brand, flags=re.IGNORECASE).strip(" ;；-/")
                    if model_token.casefold() not in spec.casefold():
                        spec = f"{model_token}；{spec}" if spec else model_token

            if family_brand:
                brand = family_brand
            elif not brand:
                # Category fallback is handled by apply_quoteable_defaults;
                # this branch only protects reports assembled outside it.
                text = cls._norm(f"{item.material_name} {spec}")
                if any(token in text for token in ("端子", "线号", "标签")):
                    brand = "菲尼克斯电气"
                elif any(token in text for token in ("导线", "电缆", "接地")):
                    brand = "远东电缆"
                else:
                    brand = "施耐德电气"

            # A bare rating/description is not a model.  Provide a concrete
            # series for legacy reports that bypassed the new final pass.
            spec_norm = cls._norm(spec)
            material_norm = cls._norm(item.material_name)
            # Bare drawing labels are functional descriptions, not a
            # quoteable model.  Give them one concrete budget series while
            # retaining the drawing evidence in ``evidence``.
            if spec_norm in {"ats", "双电源转换开关", "双电源自动转换开关"}:
                brand = "施耐德万高"
                spec = "WATSGB-160/4P"
            elif spec_norm in {"3极", "三极", "中间三极设备"} or "中间三极设备" in material_norm:
                brand = "ABB"
                spec = "S200M-C63 3P"
            if (not spec or any(token in spec for token in ("预算默认厂商", "默认厂商", "预算厂商", "未明确规格", "未明确", "无法辨认", "图中未")) or "≥" in spec or ">=" in spec):
                if "柜体" in material_norm or "配电屏" in material_norm or "配电柜" in material_norm:
                    spec = "PrismaSeT P金属框架成套柜体（按图纸尺寸定制）"
                elif "零线排" in material_norm or "中性线排" in material_norm:
                    spec = "Linergy N中性线排（端子数量按图纸核定）"
                elif "保护地线排" in material_norm or "接地排" in material_norm:
                    spec = "Linergy PE保护地线排（端子数量按输出回路核定）"
                elif "母排" in material_norm or "母线" in material_norm:
                    spec = "Linergy BS T2紫铜母排系统（截面按额定电流核定）"
                elif "线槽" in material_norm or "固定" in material_norm:
                    spec = "Linergy TR线槽及线缆固定件（规格按柜体配线核定）"
                elif "端子" in material_norm or "线号" in material_norm or "标签" in material_norm:
                    spec = "UK5N接线端子及标记条（规格按导线核定）"
                elif "导线" in material_norm or "电缆" in material_norm or "接地" in material_norm:
                    spec = "BVR-450/750V铜芯软线及接地连接件（截面按回路核定）"
                elif "ats" in material_norm or "双电源" in material_norm:
                    spec = "WATSGB-160/4P"
                elif "防雷" in material_norm or "浪涌" in material_norm:
                    spec = "iPRD 40r 40kA/4P"
                elif "电表" in material_norm or "仪表" in material_norm:
                    spec = "PM2100"
                else:
                    spec = "PrismaSeT P柜内通用附件（规格按图纸和规范核定）"

            # Correct legacy cross-category defaults.  These values were
            # produced by an earlier generic fallback (for example a
            # PrismaSeT cabinet model attached to a zero bar) and are not
            # explicit drawing/model facts.
            if any(token in material_norm for token in ("零线排", "中性线排", "n排")) and not any(token in spec_norm for token in ("linergyn", "n排")):
                spec = "Linergy N中性线排（端子数量按图纸核定）"
            elif any(token in material_norm for token in ("保护地线排", "接地排", "pe排")) and not any(token in spec_norm for token in ("linergype", "接地排")):
                spec = "Linergy PE保护地线排（端子数量按输出回路核定）"
            elif any(token in material_norm for token in ("线槽", "固定条", "固定件")) and "prismaset" in spec_norm:
                spec = "Linergy TR线槽及线缆固定件（规格按柜体配线核定）"
            elif "柜体" in material_norm and not any(token in spec_norm for token in ("prismaset", "blokset", "机柜")):
                # Preserve dimensions and construction text while making the
                # selected cabinet system explicit for quotation.
                spec = f"PrismaSeT P；{spec}" if spec else "PrismaSeT P金属框架成套柜体（按图纸尺寸定制）"

            if brand != original_brand or spec != original_spec:
                item.brand = brand
                item.specification = spec
                item.needs_confirmation = True
                item.evidence = (
                    f"{item.evidence}; 最终字段归一化：品牌={brand}，型号/规格={spec}，预算默认可人工替换。"
                ).strip("; ")
                changed_count += 1
        return items, {"brand_model_normalized": changed_count}

    def add_accessories(self, items: list[BomItem]) -> tuple[list[BomItem], dict[str, int]]:
        added = 0
        grouped: dict[str, list[BomItem]] = {}
        for item in items:
            grouped.setdefault(item.cabinet_no, []).append(item)

        for cabinet_no, cabinet_items in grouped.items():
            if any(item.procurement_scope in {"replacement", "addition"} for item in cabinet_items):
                continue
            source_text = " ".join(
                f"{item.material_name} {item.specification or ''}" for item in cabinet_items
            )
            normalized_source = self._norm(source_text)
            for rule in self.rules:
                trigger = rule.get("trigger") or {}
                # The generic cabinet.wiring rule is deliberately restricted
                # to physical enclosures.  Do not attach wiring/terminal kits
                # to a standalone motor, VFD or a spreadsheet component row.
                if trigger.get("cabinet_present") and not self._is_cabinet_context(cabinet_items):
                    continue
                # An ATS model such as WTS...D or a VFD product name does not
                # by itself prove that a separately quoted controller/filter
                # is required.  Those outputs are handled below only when the
                # input explicitly states the accessory/function.
                rule_id = str(rule.get("rule_id") or "")
                if rule_id == "ats.controller" and not any(
                    self._norm(value) in normalized_source
                    for value in ("D型控制器", "D控制器", "ATS控制器", "双电源控制器")
                ):
                    continue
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
                    functional_aliases = self._FUNCTIONAL_ALIASES.get(name, ())
                    if functional_aliases and self._has_material_alias(cabinet_items, functional_aliases):
                        continue
                    requirements = self._CONDITIONAL_OUTPUT_REQUIREMENTS.get(name, ())
                    if requirements and not any(self._norm(value) in normalized_source for value in requirements):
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
        items, baseline_stats = self.add_baseline_accessories(items)
        items, accessory_stats = self.add_accessories(items)
        items, dedup_stats = self.consolidate_materials(items)
        stats = {**product_stats, **baseline_stats, **accessory_stats, **dedup_stats, "runtime_prices_applied": 0}
        return items, stats


def apply_knowledge_base(items: list[BomItem], root: Path) -> tuple[list[BomItem], dict[str, int]]:
    return KnowledgeBase(root).apply(items)
