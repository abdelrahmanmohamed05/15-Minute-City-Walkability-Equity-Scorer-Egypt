"""Configurable OSM pedestrian access classification rules."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class EdgeAccessClassification:
    """Result of evaluating pedestrian access rules on a single OSM edge."""

    eligible: bool
    access_class: str
    reason: str
    is_uncertain: bool = False
    is_steps: bool = False


def parse_osm_tag_values(raw_val: Any) -> set[str]:
    """Parse single or multi-value OSM tags (`;`, `|`, `,` or list) into normalized lowercase tokens."""
    if raw_val is None:
        return set()
    if isinstance(raw_val, float):
        # NaN check without importing math/pandas
        if raw_val != raw_val:
            return set()
        return {str(raw_val).strip().lower()}
    if isinstance(raw_val, (list, tuple, set)):
        tokens: set[str] = set()
        for item in raw_val:
            tokens.update(parse_osm_tag_values(item))
        return tokens
    text = str(raw_val).strip().lower()
    if not text or text in {"nan", "none"}:
        return set()
    tokens = set()
    for sep_part in text.replace("|", ";").replace(",", ";").split(";"):
        cleaned = sep_part.strip()
        if cleaned:
            tokens.add(cleaned)
    return tokens


def classify_edge_pedestrian_access(
    edge_data: dict[str, Any],
    access_cfg: dict[str, Any],
) -> EdgeAccessClassification:
    """Classify an OSM edge's pedestrian eligibility using configurable semantic rules.

    Preserves uncertain/ambiguous edges rather than silently excluding them, and never
    treats missing `sidewalk` or `surface` tags as negative infrastructure.
    """
    highways = parse_osm_tag_values(edge_data.get("highway"))
    foot_vals = parse_osm_tag_values(edge_data.get("foot"))
    access_vals = parse_osm_tag_values(edge_data.get("access"))
    cond_foot = parse_osm_tag_values(edge_data.get("foot:conditional"))
    cond_access = parse_osm_tag_values(edge_data.get("access:conditional"))

    excluded_foot = {v.lower() for v in access_cfg.get("excluded_foot_values", ["no", "private"])}
    allowed_foot = {v.lower() for v in access_cfg.get("allowed_foot_values", ["yes", "designated", "permissive"])}
    excluded_access = {v.lower() for v in access_cfg.get("excluded_access_values", ["no", "private"])}
    allowed_access = {v.lower() for v in access_cfg.get("allowed_access_values", ["yes", "permissive", "designated", "destination"])}
    ambiguous_vals = {v.lower() for v in access_cfg.get("ambiguous_values", ["unknown", "variable", "conditional", "discouraged"])}

    motor_only = {v.lower() for v in access_cfg.get("motor_only_highways", [])}
    ped_priority = {v.lower() for v in access_cfg.get("pedestrian_priority_highways", [])}
    general_walkable = {v.lower() for v in access_cfg.get("general_walkable_highways", [])}
    include_steps = bool(access_cfg.get("include_steps_in_default", True))

    is_steps = "steps" in highways

    # 1. Explicit foot restriction (unless paired with an allowed value -> ambiguous conflict)
    if foot_vals & excluded_foot:
        if foot_vals & allowed_foot:
            return EdgeAccessClassification(
                eligible=True,
                access_class="uncertain_conflicting_foot",
                reason="conflicting_foot_values",
                is_uncertain=True,
                is_steps=is_steps,
            )
        return EdgeAccessClassification(
            eligible=False,
            access_class="excluded_foot_no",
            reason="explicit_foot_restriction",
            is_uncertain=False,
            is_steps=is_steps,
        )

    # 2. Motor-only highways excluded unless explicit foot allowance exists
    if highways and highways.issubset(motor_only):
        if foot_vals & allowed_foot:
            return EdgeAccessClassification(
                eligible=True,
                access_class="motor_highway_with_foot_yes",
                reason="foot_yes_on_motor_highway",
                is_uncertain=True,
                is_steps=is_steps,
            )
        return EdgeAccessClassification(
            eligible=False,
            access_class="excluded_motor_only",
            reason="motor_only_highway",
            is_uncertain=False,
            is_steps=is_steps,
        )

    # 3. General access restriction: foot=yes/designated/permissive overrides access=no/private
    if (access_vals & excluded_access) and not (access_vals & allowed_access):
        if foot_vals & allowed_foot:
            return EdgeAccessClassification(
                eligible=True,
                access_class="foot_override_access",
                reason="foot_overrides_access_restriction",
                is_uncertain=False,
                is_steps=is_steps,
            )
        return EdgeAccessClassification(
            eligible=False,
            access_class="excluded_access_restriction",
            reason="explicit_access_restriction",
            is_uncertain=False,
            is_steps=is_steps,
        )

    # 4. Steps classified separately
    if is_steps:
        return EdgeAccessClassification(
            eligible=include_steps,
            access_class="steps" if include_steps else "excluded_steps",
            reason="steps_included" if include_steps else "steps_excluded",
            is_uncertain=False,
            is_steps=True,
        )

    # 5. Conditional or ambiguous tags -> preserve and flag uncertainty
    has_conditional = bool(cond_foot or cond_access)
    has_ambiguous = bool((foot_vals & ambiguous_vals) or (access_vals & ambiguous_vals))
    if has_conditional or has_ambiguous:
        return EdgeAccessClassification(
            eligible=True,
            access_class="uncertain_conditional",
            reason="conditional_or_ambiguous_access",
            is_uncertain=True,
            is_steps=False,
        )

    # 6. Dedicated pedestrian infrastructure vs walkable general streets
    if highways & ped_priority:
        return EdgeAccessClassification(
            eligible=True,
            access_class="pedestrian_priority",
            reason="pedestrian_infrastructure",
            is_uncertain=False,
            is_steps=False,
        )

    if highways & general_walkable:
        return EdgeAccessClassification(
            eligible=True,
            access_class="walkable_street",
            reason="walkable_general_road",
            is_uncertain=False,
            is_steps=False,
        )

    # 7. Unrecognized/missing highway type -> preserve with uncertainty flag
    return EdgeAccessClassification(
        eligible=True,
        access_class="uncertain_highway",
        reason="unrecognized_or_missing_highway",
        is_uncertain=True,
        is_steps=False,
    )
