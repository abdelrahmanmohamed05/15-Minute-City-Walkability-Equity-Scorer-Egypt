"""Pydantic response contracts for the read-only Phase 9.5.1 ML API.

These models describe the Phase 8.4/8.5/8.6 (area/profile) and Phase 8.7
(project-level) machine-learning outputs exactly as they are stored on disk.
They are a *transport* contract only:

* No new clustering, interpretation, ranking, score or explanation is produced.
* No Walkability Score is predicted or reconstructed, and ML clusters are never
  mixed with the existing Walkability Score.
* Cluster labels are never presented as ground truth, no causal claim is made,
  and Phase 8.5 stability metrics (ARI/NMI) are never presented as proof of
  real-world validity.
* Source values (including the ``not_ready`` supervised-feasibility verdict, the
  neutral cluster labels and the confidence states) are preserved verbatim.
* Every field that is absent from the underlying artifact is ``None`` rather than
  fabricated.

CSV artifacts are exposed through :class:`MLTable`, which preserves the artifact's
own header columns and raw cell strings so that no scientific value is silently
coerced. JSON artifacts whose nested structure is genuinely variable are exposed
through ``dict[str, Any]``; their keys are the artifact's real keys.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.ml_artifacts import (
    ArtifactValidationIssue,
    CheckStatus,
    ValidationStatus,
)


class MLArtifactProvenance(BaseModel):
    """Read-only provenance for one consumed artifact.

    ``relative_path`` is always relative to the ML artifact root
    (``data/processed/ml``) and uses POSIX separators; an absolute local
    filesystem path is never exposed.
    """

    phase: str = Field(description="Source Phase 8 sub-phase (8.4, 8.5, 8.6 or 8.7).")
    artifact_key: str = Field(description="Logical artifact key from the bundle manifest.")
    relative_path: str = Field(description="ML-root-relative artifact path (POSIX separators).")
    role: str | None = Field(default=None, description="Artifact role recorded in the manifest.")
    required: bool | None = None
    exists: bool | None = None
    size_bytes: int | None = None
    sha256: str | None = None
    generated_at_utc: str | None = Field(
        default=None, description="Generation timestamp recorded for this artifact's phase."
    )


class MLTable(BaseModel):
    """A CSV artifact rendered faithfully as its own header columns and cell values.

    Cell values are preserved as the exact strings stored in the CSV so that no
    numeric, identifier or scientific meaning is coerced. ``truncated`` is True
    when the file held more rows than the bounded streaming read limit.
    """

    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0
    truncated: bool = False


# ---------------------------------------------------------------------------
# A. ML availability
# ---------------------------------------------------------------------------


class MLAvailabilityArtifact(BaseModel):
    """Availability + manifest-integrity status of one declared artifact."""

    phase: str
    artifact_key: str
    relative_path: str
    role: str | None = None
    required: bool
    declared_exists: bool | None = None
    actual_exists: bool
    status: CheckStatus


class MLAvailabilityProfile(BaseModel):
    """Availability of one (area, profile) bundle.

    ``available`` is True only when the bundle manifest validates successfully.
    """

    profile: str
    available: bool
    validation_status: ValidationStatus
    valid: bool
    bundle_id: str | None = None
    manifest_schema_version: str | None = None
    manifest_generated_at_utc: str | None = None
    profile_internal: str | None = None
    feature_names: list[str] = Field(default_factory=list)
    feature_count: int | None = None
    alignment_key: str | None = None
    n_clustered_origins: int | None = None
    n_input_origins: int | None = None
    stability_confidence: str | None = Field(
        default=None,
        description="Phase 8.6 stability-aware confidence label, preserved verbatim (internal consistency only).",
    )
    recommended_configuration: dict[str, Any] | None = None
    phases_present: list[str] = Field(default_factory=list)
    phase_generated_at_utc: dict[str, str | None] = Field(default_factory=dict)
    phase8_7_project_status: str | None = Field(
        default=None, description="Project-level Phase 8.7 supervised-readiness status as recorded."
    )
    artifacts: list[MLAvailabilityArtifact] = Field(default_factory=list)
    provenance: list[MLArtifactProvenance] = Field(default_factory=list)
    errors: list[ArtifactValidationIssue] = Field(default_factory=list)
    warnings: list[ArtifactValidationIssue] = Field(default_factory=list)


class MLAvailabilityResponse(BaseModel):
    """Read-only availability of the ML artifacts for one study area."""

    area_id: str
    profiles: list[MLAvailabilityProfile] = Field(default_factory=list)
    available_profiles: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(
        default_factory=list, description="Area-relevant scientific limitations, carried verbatim."
    )
    global_limitations: list[str] = Field(
        default_factory=list, description="Project-wide scientific limitations, carried verbatim."
    )


# ---------------------------------------------------------------------------
# B. Clustering results (Phase 8.4)
# ---------------------------------------------------------------------------


class MLClusterAssignment(BaseModel):
    """One per-origin exploratory cluster assignment (Phase 8.4).

    ``origin_id`` and ``cluster_label`` are preserved exactly as stored.
    """

    origin_id: str
    cluster_label: str
    is_noise: bool | None = Field(default=None, description="Noise flag, when present in the artifact.")


class MLClusterSizeEntry(BaseModel):
    """One row of the Phase 8.4 cluster-size summary."""

    cluster_label: str
    is_noise: bool | None = None
    n_origins: int | None = None
    fraction: float | None = None


class MLClustersResponse(BaseModel):
    """Phase 8.4 exploratory clustering results for one (area, profile) bundle."""

    area_id: str
    profile: str
    bundle_id: str
    profile_internal: str | None = None
    source_phase: str = "8.4"
    origin_id_alignment_key: str = "origin_id"
    n_features: int | None = None
    feature_names: list[str] = Field(default_factory=list)
    n_clustered_origins: int = Field(description="Number of clustered origins (exact assignment count).")
    n_noise: int = 0
    cluster_size_summary: list[MLClusterSizeEntry] = Field(default_factory=list)
    selected_configuration: dict[str, Any] | None = Field(
        default=None, description="Recommended clustering configuration recorded by Phase 8.4."
    )
    assignments: list[MLClusterAssignment] = Field(default_factory=list)
    provenance: list[MLArtifactProvenance] = Field(default_factory=list)
    safeguards: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# C. Explainability (Phase 8.6)
# ---------------------------------------------------------------------------


class MLExplainabilityResponse(BaseModel):
    """Phase 8.6 explainability outputs for one (area, profile) bundle.

    The service returns the stored Phase 8.6 outputs verbatim; it does not
    compute new interpretations, rankings or scores.
    """

    area_id: str
    profile: str
    bundle_id: str
    profile_label: str | None = None
    source_phase: str = "8.6"
    explainability_metadata: dict[str, Any] = Field(default_factory=dict)
    cluster_interpretation_summaries: dict[str, Any] | None = None
    stability_aware_interpretation: dict[str, Any] | None = None
    cluster_feature_profiles: MLTable = Field(default_factory=MLTable)
    area_wide_feature_profile: MLTable = Field(default_factory=MLTable)
    feature_distinction_metrics: MLTable = Field(default_factory=MLTable)
    feature_distinction_ranking: MLTable = Field(default_factory=MLTable)
    geographic_context: MLTable = Field(default_factory=MLTable)
    provenance: list[MLArtifactProvenance] = Field(default_factory=list)
    safeguards: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# D. Spatial validation (Phase 8.5)
# ---------------------------------------------------------------------------


class MLValidationResponse(BaseModel):
    """Phase 8.5 spatial-fold validation outputs for one (area, profile) bundle.

    Infeasible-fold information and validation limitations are carried verbatim
    from the source artifacts, including the caveat that ARI/NMI describe internal
    consistency only and are not proof of real-world validity.
    """

    area_id: str
    profile: str
    bundle_id: str
    profile_label: str | None = None
    source_phase: str = "8.5"
    validation_metadata: dict[str, Any] = Field(default_factory=dict)
    validation_coverage: dict[str, Any] | None = None
    stability_summary: dict[str, Any] | None = None
    gap_comparison: MLTable = Field(default_factory=MLTable)
    spatial_fold_validation: MLTable = Field(default_factory=MLTable)
    cluster_profiles: MLTable = Field(default_factory=MLTable)
    cluster_sizes: MLTable = Field(default_factory=MLTable)
    geographic_summary: MLTable = Field(default_factory=MLTable)
    provenance: list[MLArtifactProvenance] = Field(default_factory=list)
    safeguards: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# E. Project-level supervised feasibility (Phase 8.7)
# ---------------------------------------------------------------------------


class MLSupervisedFeasibilityResponse(BaseModel):
    """Shared project-level Phase 8.7 supervised-feasibility outputs.

    This is a project-level assessment only: no supervised model is trained and no
    external target is asserted to be acquired or verified. ``readiness_status``
    is preserved verbatim (currently ``not_ready``).
    """

    scope: str = "project_level"
    readiness_status: str | None = Field(
        default=None, description="Project-level supervised-readiness status, preserved verbatim."
    )
    area_readiness: dict[str, Any] = Field(default_factory=dict)
    target_feasibility_assessment: dict[str, Any] = Field(default_factory=dict)
    leakage_assessment: dict[str, Any] = Field(default_factory=dict)
    external_target_inventory: dict[str, Any] = Field(default_factory=dict)
    assessment_metadata: dict[str, Any] = Field(default_factory=dict)
    feasibility_report_markdown: str | None = None
    provenance: list[MLArtifactProvenance] = Field(default_factory=list)
    safeguards: list[str] = Field(default_factory=list)
