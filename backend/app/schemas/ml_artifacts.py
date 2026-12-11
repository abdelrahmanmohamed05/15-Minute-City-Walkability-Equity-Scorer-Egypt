"""Pydantic contracts for the Phase 9.4 ML artifact manifest and validation.

These schemas describe, in a read-only fashion, the Phase 8.4/8.5/8.6 (area/profile)
and Phase 8.7 (project-level) machine-learning outputs consumed by the application.

Scientific scope
----------------
The manifest is a *provenance and integrity* contract only. It never retrains a
model, never re-derives a clustering, never predicts a Walkability Score, and never
promotes an exploratory clustering or a stability metric into a validity claim.
Fields that are not present in the underlying Phase 8 artifacts are represented
explicitly as ``None`` rather than fabricated.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# Bundle status as declared by the builder for a single (area, profile) bundle.
BundleStatus = Literal["complete", "incomplete"]

# Whether a phase block is specific to an (area, profile) pair or project-wide.
ArtifactScope = Literal["area_profile", "project_level"]

# Overall validation status. ``complete`` is the only status for which ``valid`` is True.
ValidationStatus = Literal[
    "complete",
    "incomplete",
    "invalid",
    "incompatible",
    "missing",
    "stale",
]

IssueSeverity = Literal["error", "warning"]

CheckStatus = Literal[
    "ok",
    "missing",
    "size_mismatch",
    "checksum_mismatch",
    "unreadable",
    "not_checked",
]


class ArtifactReference(BaseModel):
    """A single artifact file referenced by the manifest.

    ``relative_path`` is always relative to the ML artifact root
    (``data/processed/ml``) and uses POSIX separators. ``exists``, ``size_bytes``
    and ``sha256`` are recorded from the actual file at build time; they are
    ``None`` when the artifact was not found or was not measurable.
    """

    artifact_key: str
    phase: str
    relative_path: str
    role: str | None = None
    required: bool = True
    exists: bool | None = None
    size_bytes: int | None = None
    sha256: str | None = None


class ProfileMetadata(BaseModel):
    """Profile-level metadata captured from the Phase 8 artifacts where available."""

    profile: str
    profile_internal: str | None = None
    feature_names: list[str] | None = None
    feature_count: int | None = None
    scaler: str | None = None
    alignment_key: str | None = None
    n_clustered_origins: int | None = None
    n_input_origins: int | None = None
    recommended_configuration: dict[str, Any] | None = None
    stability_confidence: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class PhaseArtifactBlock(BaseModel):
    """Artifacts, configuration and reproducibility for one Phase 8 sub-phase."""

    phase: str
    scope: ArtifactScope
    available: bool = False
    artifacts: dict[str, ArtifactReference] = Field(default_factory=dict)
    config: dict[str, Any] | None = None
    reproducibility: dict[str, Any] | None = None
    generated_at_utc: str | None = None
    feature_names: list[str] | None = None
    notes: list[str] = Field(default_factory=list)


class ManifestCompatibility(BaseModel):
    """Declared cross-phase compatibility and reproducibility metadata.

    Used to detect, before any artifact is consumed, that Phase 8.4, 8.5 and 8.6
    were produced from the same area/profile population and that cross-phase joins
    share a single origin key.
    """

    area_id: str
    profile: str
    alignment_key: str | None = None
    feature_names: list[str] | None = None
    n_clustered_origins: int | None = None
    n_phase8_5_included_origins: int | None = None
    n_phase8_6_labelled_origins: int | None = None
    phase8_4_generated_at_utc: str | None = None
    phase8_5_generated_at_utc: str | None = None
    phase8_6_generated_at_utc: str | None = None
    phase8_7_generated_at_utc: str | None = None
    phase8_7_project_status: str | None = None


class MLArtifactManifest(BaseModel):
    """Versioned manifest contract for a single (area, profile) ML artifact bundle."""

    manifest_schema_version: str
    bundle_id: str
    generated_at_utc: str
    generated_by: str = "ml_artifact_builder"
    area_id: str
    profile: str
    bundle_status: BundleStatus = "incomplete"
    profile_metadata: ProfileMetadata
    phases: dict[str, PhaseArtifactBlock] = Field(default_factory=dict)
    feasibility: PhaseArtifactBlock | None = None
    upstream_dependencies: list[str] = Field(default_factory=list)
    compatibility: ManifestCompatibility | None = None
    notes: list[str] = Field(default_factory=list)


class ArtifactCheck(BaseModel):
    """Result of re-checking a single declared artifact against the filesystem."""

    artifact_key: str
    phase: str
    relative_path: str
    required: bool
    declared_exists: bool | None = None
    actual_exists: bool = False
    declared_size_bytes: int | None = None
    actual_size_bytes: int | None = None
    size_ok: bool | None = None
    declared_sha256: str | None = None
    actual_sha256: str | None = None
    checksum_ok: bool | None = None
    status: CheckStatus = "not_checked"


class ArtifactValidationIssue(BaseModel):
    """A single structured validation error or warning."""

    code: str
    severity: IssueSeverity
    message: str
    phase: str | None = None
    artifact_key: str | None = None


class ArtifactValidationResult(BaseModel):
    """Fail-closed structured validation result for a requested bundle."""

    valid: bool
    status: ValidationStatus
    area_id: str | None = None
    profile: str | None = None
    errors: list[ArtifactValidationIssue] = Field(default_factory=list)
    warnings: list[ArtifactValidationIssue] = Field(default_factory=list)
    checked_artifacts: list[ArtifactCheck] = Field(default_factory=list)
    bundle_metadata: dict[str, Any] = Field(default_factory=dict)


class BundleSummary(BaseModel):
    """Lightweight description of a discoverable bundle manifest (no content loaded)."""

    bundle_id: str
    area_id: str
    profile: str
    manifest_relative_path: str
    manifest_exists: bool


class BundleBuildResult(BaseModel):
    """Outcome of building one (area, profile) manifest from existing Phase 8 outputs.

    ``manifest`` is always returned (never persisted unless explicitly requested) so
    that callers can inspect exactly what would be written. ``bundle_status`` is
    ``complete`` only when every declared artifact (required and optional) actually
    exists; anything missing is reported explicitly and never fabricated.
    """

    bundle_id: str
    area_id: str
    profile: str
    bundle_status: BundleStatus
    manifest: MLArtifactManifest
    missing_required: list[str] = Field(default_factory=list)
    missing_optional: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    written: bool = False
    manifest_relative_path: str | None = None
