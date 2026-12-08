"""Phase 8.3 — Feature redundancy formula audit.

Phase 8.2 reported several highly correlated feature pairs, some at Pearson and
Spearman correlation of 1.000. Correlation alone does **not** prove that two
features are interchangeable, so this module records what was found by reading
the *actual* source formulas that generate the Phase 8.1 indicator values.

Primary sources inspected (verified by source inspection):

- ``geospatial/scoring/dimensions.py`` — connectivity / network-density /
  accessibility / service-diversity indicator extraction;
- ``geospatial/scoring/normalization.py`` — ``capped_ratio_score``;
- ``geospatial/config/walkability.yaml`` — buffer radii and reference targets.

Everything here is descriptive. **No feature is removed or modified**, and no
conclusion is inferred from correlation alone.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from geospatial.clustering.feature_matrix import INDICATOR_FEATURES

# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------
#: Allowed dependency classifications.
DEPENDENCY_TYPES: tuple[str, ...] = (
    #: One feature is an exact (usually constant-scale) function of another.
    "exact_mathematical_dependency",
    #: The pair shares a constant denominator (a radius-derived area term).
    "shared_denominator",
    #: The pair is computed from one or more identical source variables.
    "shared_source_variables",
    #: The pair overlaps partially but is not a function of one another.
    "partial_mathematical_overlap",
    #: A pure subset/superset counting relationship.
    "structural_superset",
    #: The pair is merely empirically correlated (no shared formula).
    "empirical_correlation_only",
)

#: Allowed recommendations for future clustering. Nothing is removed here.
RECOMMENDATIONS: tuple[str, ...] = (
    "retain",
    "retain_with_review",
    "future_ablation_experiment",
)

#: Evidence legend, matching the Phase 8.3 report conventions.
EVIDENCE_KINDS: tuple[str, ...] = (
    "verified_by_source_inspection",
    "from_existing_report",
    "design_recommendation",
    "requires_manual_runtime_verification",
)


class FeatureDependencyError(ValueError):
    """Raised for unknown groups or malformed dependency records."""


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class FormulaRecord:
    """One feature's generation formula, as read from source."""

    feature: str
    definition: str
    source_ref: str
    source_inputs: tuple[str, ...]


@dataclass(frozen=True)
class PairRelationship:
    """A single pairwise relationship between two features in a group."""

    feature_a: str
    feature_b: str
    dependency_type: str
    explanation: str


@dataclass(frozen=True)
class DependencyGroup:
    """A group of features whose relationships were audited.

    ``features`` are the group's **output features** (the audited pair). A group
    may also depend on *external* source variables that are generated elsewhere
    and re-used here (for example a normalisation denominator that is itself an
    indicator). Those are declared in ``source_variables`` so the distinction
    between the audited output features and the variables they are built from
    stays explicit. A relationship endpoint may reference either an output
    feature or a declared source variable; any other name is a hard error.
    """

    group_id: str
    title: str
    features: tuple[str, ...]
    source_variables: tuple[str, ...]
    formulas: tuple[FormulaRecord, ...]
    relationships: tuple[PairRelationship, ...]
    clustering_implications: tuple[str, ...]
    recommendation: str
    evidence: str


# ---------------------------------------------------------------------------
# The audited groups (Phase 8.3 §6)
# ---------------------------------------------------------------------------
_GROUP_A = DependencyGroup(
    group_id="A",
    title="Intersection metrics",
    features=("local_intersections_3plus", "intersection_density_per_sqkm", "local_real_nodes"),
    source_variables=(),
    formulas=(
        FormulaRecord(
            feature="local_real_nodes",
            definition=(
                "Count of real (non-virtual) undirected pedestrian graph nodes whose "
                "geometry intersects the 500 m origin buffer."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L183-L184, L217)",
            source_inputs=("ped_graph (undirected, virtual nodes removed)", "origin buffer (500 m)"),
        ),
        FormulaRecord(
            feature="local_intersections_3plus",
            definition=(
                "Count of those in-buffer nodes whose undirected graph degree is >= 3."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L187, L218)",
            source_inputs=("local_real_nodes set", "undirected node degree"),
        ),
        FormulaRecord(
            feature="intersection_density_per_sqkm",
            definition=(
                "local_intersections_3plus / conn_area_sqkm, where "
                "conn_area_sqkm = pi * (500/1000)^2 = 0.785398 km^2 (constant)."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L108, L189, L219)",
            source_inputs=("local_intersections_3plus", "conn_area_sqkm (constant)"),
        ),
    ),
    relationships=(
        PairRelationship(
            feature_a="intersection_density_per_sqkm",
            feature_b="local_intersections_3plus",
            dependency_type="shared_denominator",
            explanation=(
                "Exact constant-scale dependency: density = count / 0.785398 km^2. The "
                "denominator is a fixed radius term, so the two features carry identical "
                "information up to rounding (this is why Phase 8.2 saw r = 1.0000)."
            ),
        ),
        PairRelationship(
            feature_a="local_intersections_3plus",
            feature_b="local_real_nodes",
            dependency_type="structural_superset",
            explanation=(
                "local_intersections_3plus is a degree-filtered subset count of "
                "local_real_nodes; three_way_plus_pct = 100 * intersections / real_nodes. "
                "They are positively related but not a function of one another."
            ),
        ),
        PairRelationship(
            feature_a="intersection_density_per_sqkm",
            feature_b="local_real_nodes",
            dependency_type="partial_mathematical_overlap",
            explanation=(
                "The density numerator is a subset of local_real_nodes; the shared in-buffer "
                "node population drives a high but imperfect correlation."
            ),
        ),
    ),
    clustering_implications=(
        "local_intersections_3plus and intersection_density_per_sqkm are redundant: "
        "including both double-weights the same intersection-count signal.",
        "local_real_nodes and local_intersections_3plus overlap because intersections are "
        "a degree-filtered subset, so a clustering distance can overweight node counting.",
    ),
    recommendation="future_ablation_experiment",
    evidence="verified_by_source_inspection",
)

_GROUP_B = DependencyGroup(
    group_id="B",
    title="Network length and density",
    features=("local_physical_length_km", "local_network_density_km_per_sqkm"),
    source_variables=(),
    formulas=(
        FormulaRecord(
            feature="local_physical_length_km",
            definition=(
                "Sum of undirected edge lengths (metres) clipped to the 500 m origin "
                "buffer, divided by 1000."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L205-L211, L222)",
            source_inputs=("undirected edge geometries", "origin buffer (500 m)"),
        ),
        FormulaRecord(
            feature="local_network_density_km_per_sqkm",
            definition=(
                "local_physical_length_km / dens_area_sqkm, where "
                "dens_area_sqkm = pi * (500/1000)^2 = 0.785398 km^2 (constant)."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L109, L212, L223)",
            source_inputs=("local_physical_length_km", "dens_area_sqkm (constant)"),
        ),
    ),
    relationships=(
        PairRelationship(
            feature_a="local_network_density_km_per_sqkm",
            feature_b="local_physical_length_km",
            dependency_type="shared_denominator",
            explanation=(
                "Exact constant-scale dependency: density = length / 0.785398 km^2, because "
                "the connectivity and density buffers use the same 500 m radius. Correlation "
                "is 1.0000 up to rounding."
            ),
        ),
    ),
    clustering_implications=(
        "The two features are effectively one variable; including both double-weights "
        "local street length in any distance-based clustering.",
    ),
    recommendation="future_ablation_experiment",
    evidence="verified_by_source_inspection",
)

_GROUP_C = DependencyGroup(
    group_id="C",
    title="Street topology",
    features=("three_way_plus_pct", "non_dead_end_pct"),
    # ``local_intersections_3plus`` is the numerator of ``three_way_plus_pct`` and
    # ``local_real_nodes`` is the shared denominator of both percentages. They are
    # legitimate external *source variables* (both real Phase 8.1 indicators), not
    # output features of this group, so they are declared here rather than in
    # ``features``.
    source_variables=("local_intersections_3plus", "local_real_nodes"),
    formulas=(
        FormulaRecord(
            feature="three_way_plus_pct",
            definition="100 * (in-buffer nodes with degree >= 3) / (in-buffer real nodes).",
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L187, L190, L220)",
            source_inputs=("local_intersections_3plus", "local_real_nodes"),
        ),
        FormulaRecord(
            feature="non_dead_end_pct",
            definition=(
                "100 * (1 - (in-buffer nodes with degree == 1) / (in-buffer real nodes))."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_local_network_dimensions (L188, L191, L221)",
            source_inputs=("dead-end node count", "local_real_nodes"),
        ),
    ),
    relationships=(
        PairRelationship(
            feature_a="three_way_plus_pct",
            feature_b="non_dead_end_pct",
            dependency_type="shared_source_variables",
            explanation=(
                "Both are percentages with the identical denominator (local_real_nodes) and "
                "near-complementary numerators (degree>=3 vs degree!=1). They are not exact "
                "functions of each other, which is why the correlation is strong "
                "(~0.91-0.99) but not exactly 1."
            ),
        ),
        PairRelationship(
            feature_a="three_way_plus_pct",
            feature_b="local_intersections_3plus",
            dependency_type="shared_source_variables",
            explanation=(
                "three_way_plus_pct = 100 * local_intersections_3plus / local_real_nodes, so "
                "it re-uses the intersection count normalised by node count."
            ),
        ),
    ),
    clustering_implications=(
        "The two percentages are highly collinear and jointly encode one topology signal; "
        "keeping both risks double-weighting street-graph shape.",
    ),
    recommendation="retain_with_review",
    evidence="verified_by_source_inspection",
)

_GROUP_D = DependencyGroup(
    group_id="D",
    title="Accessibility and service diversity",
    features=("acc_band_15m_score", "active_categories_15m"),
    source_variables=(),
    formulas=(
        FormulaRecord(
            feature="acc_band_15m_score",
            definition=(
                "sum over eligible categories of category_weight[cat] * "
                "capped_ratio_score(reachable_{cat}_15m, category_target[cat]); "
                "capped_ratio_score = min(value/target, 1) * 100."
            ),
            source_ref=(
                "geospatial/scoring/dimensions.py::compute_accessibility_dimension (L32-L41); "
                "geospatial/scoring/normalization.py::capped_ratio_score (L11-L29); "
                "walkability.yaml accessibility.category_targets"
            ),
            source_inputs=("reachable_{category}_15m counts", "category targets", "category weights"),
        ),
        FormulaRecord(
            feature="active_categories_15m",
            definition=(
                "Count of eligible categories with reachable_{category}_15m > 0."
            ),
            source_ref="geospatial/scoring/dimensions.py::compute_service_diversity_dimension (L73-L76, L90)",
            source_inputs=("reachable_{category}_15m counts",),
        ),
    ),
    relationships=(
        PairRelationship(
            feature_a="acc_band_15m_score",
            feature_b="active_categories_15m",
            dependency_type="shared_source_variables",
            explanation=(
                "Both derive from the same set of reachable_{category}_15m counts. The "
                "15-minute accessibility score is a weighted capped magnitude; the active-"
                "category count is a non-zero tally. They are strongly but not exactly "
                "related (Pearson ~0.89-0.97)."
            ),
        ),
    ),
    clustering_implications=(
        "A richer accessibility magnitude and a simple breadth count partly encode the same "
        "underlying reachability, so their joint weighting should be documented.",
    ),
    recommendation="retain_with_review",
    evidence="verified_by_source_inspection",
)

_GROUPS: tuple[DependencyGroup, ...] = (_GROUP_A, _GROUP_B, _GROUP_C, _GROUP_D)


# ---------------------------------------------------------------------------
# Special case: active_categories_15m (Nasr City low-uniqueness flag)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class SpecialCaseAssessment:
    """Assessment of one flagged feature (no automatic removal)."""

    feature: str
    conclusion: str
    rationale: str
    observed_evidence: tuple[str, ...]
    recommendation: str
    evidence: str


ACTIVE_CATEGORIES_ASSESSMENT = SpecialCaseAssessment(
    feature="active_categories_15m",
    conclusion="legitimate_structural_property",
    rationale=(
        "active_categories_15m is a bounded integer count of distinct, eligible POI "
        "categories reachable within 15 minutes. With 5 eligible categories the feature "
        "can only take the 6 integer values 0-5, so a low unique-value ratio is an "
        "intrinsic property of a discrete, bounded scale rather than a data-quality "
        "defect. Phase 8.2 reported 6 distinct values for nasr_city (ratio ~0.5742%), "
        "which exactly exhausts the feasible range 0-5."
    ),
    observed_evidence=(
        "Phase 8.2 nasr_city indicator profile: 6 distinct values across 1,045 origins, "
        "unique ratio 0.005742 (below the 0.01 low-unique-ratio threshold).",
        "walkability.yaml service_diversity.eligible_categories lists 5 categories "
        "(healthcare, education, grocery, parks_recreation, public_transport).",
        "Phase 8.2 obour_city indicator profile: 4 distinct values; heliopolis: 6 values.",
    ),
    recommendation="retain",
    evidence="verified_by_source_inspection",
)

#: Additional (non-grouped) observations worth carrying into clustering design.
ADDITIONAL_OBSERVATIONS: tuple[dict[str, str], ...] = (
    {
        "topic": "Cumulative accessibility bands",
        "observation": (
            "acc_band_5m_score, acc_band_10m_score and acc_band_15m_score derive from "
            "nested reachable counts (5m subset of 10m subset of 15m), so they are "
            "monotone-related even though they are not grouped as a redundancy pair."
        ),
        "evidence": "design_recommendation",
    },
    {
        "topic": "Composite target exclusion",
        "observation": (
            "walkability_score and the four dimension scores are deterministic weighted "
            "means of these indicators; they must never be used as a supervised target or "
            "alongside their own sub-indicators without an explicit redundancy decision."
        ),
        "evidence": "from_existing_report",
    },
)


# ---------------------------------------------------------------------------
# Access helpers
# ---------------------------------------------------------------------------
def dependency_groups() -> tuple[DependencyGroup, ...]:
    """Return all audited dependency groups."""
    return _GROUPS


def get_dependency_group(group_id: str) -> DependencyGroup:
    """Return one group by id (``A``-``D``); raise if unknown."""
    for group in _GROUPS:
        if group.group_id == group_id:
            return group
    raise FeatureDependencyError(
        f"Unknown dependency group '{group_id}'; expected one of "
        f"{[g.group_id for g in _GROUPS]}."
    )


def groups_for_feature(feature: str) -> tuple[str, ...]:
    """Return the ids of all groups that contain ``feature``."""
    return tuple(g.group_id for g in _GROUPS if feature in g.features)


def validate_group(group: DependencyGroup) -> None:
    """Raise if a group references unknown features or declares an inconsistent schema.

    Output ``features`` and external ``source_variables`` must both be real
    Phase 8.1 indicator names (strict validation), the two sets must be disjoint,
    and every relationship endpoint must reference one of them. Anything else is
    a hard error — relationships are never silently removed or suppressed.
    """
    unknown_features = [f for f in group.features if f not in INDICATOR_FEATURES]
    if unknown_features:
        raise FeatureDependencyError(
            f"Group {group.group_id} references unknown indicator feature(s): "
            f"{unknown_features}."
        )
    unknown_sources = [v for v in group.source_variables if v not in INDICATOR_FEATURES]
    if unknown_sources:
        raise FeatureDependencyError(
            f"Group {group.group_id} references unknown source variable(s): {unknown_sources}."
        )
    overlap = sorted(set(group.features) & set(group.source_variables))
    if overlap:
        raise FeatureDependencyError(
            f"Group {group.group_id} lists {overlap} as both an output feature and a "
            f"source variable; these roles must be distinct."
        )
    allowed_endpoints = set(group.features) | set(group.source_variables)
    for relationship in group.relationships:
        for feat in (relationship.feature_a, relationship.feature_b):
            if feat not in allowed_endpoints:
                raise FeatureDependencyError(
                    f"Group {group.group_id} relationship references '{feat}', which is "
                    f"neither an output feature {list(group.features)} nor a declared "
                    f"source variable {list(group.source_variables)}."
                )
        if relationship.dependency_type not in DEPENDENCY_TYPES:
            raise FeatureDependencyError(
                f"Group {group.group_id} uses unknown dependency type "
                f"'{relationship.dependency_type}'."
            )
    if group.recommendation not in RECOMMENDATIONS:
        raise FeatureDependencyError(
            f"Group {group.group_id} uses unknown recommendation '{group.recommendation}'."
        )


def build_dependency_report() -> dict[str, Any]:
    """Return the full audit as a JSON-serializable mapping."""
    for group in _GROUPS:
        validate_group(group)
    return {
        "phase": "8.3",
        "scope": "feature redundancy formula audit (descriptive; no feature removed)",
        "indicator_features": list(INDICATOR_FEATURES),
        "dependency_types": list(DEPENDENCY_TYPES),
        "recommendations": list(RECOMMENDATIONS),
        "evidence_kinds": list(EVIDENCE_KINDS),
        "groups": [asdict(group) for group in _GROUPS],
        "special_case": asdict(ACTIVE_CATEGORIES_ASSESSMENT),
        "additional_observations": list(ADDITIONAL_OBSERVATIONS),
        "no_feature_removed": True,
    }


__all__ = [
    "DEPENDENCY_TYPES",
    "RECOMMENDATIONS",
    "EVIDENCE_KINDS",
    "FeatureDependencyError",
    "FormulaRecord",
    "PairRelationship",
    "DependencyGroup",
    "SpecialCaseAssessment",
    "ACTIVE_CATEGORIES_ASSESSMENT",
    "ADDITIONAL_OBSERVATIONS",
    "dependency_groups",
    "get_dependency_group",
    "groups_for_feature",
    "validate_group",
    "build_dependency_report",
]
