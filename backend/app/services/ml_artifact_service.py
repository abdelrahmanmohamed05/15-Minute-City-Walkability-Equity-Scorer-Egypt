"""Read-only ML artifact management service for Phase 8 outputs (Phase 9.4).

This module is the reusable artifact-management foundation that the application
will later use to consume Phase 8.4/8.5/8.6 (area/profile) and Phase 8.7
(project-level) machine-learning outputs through a versioned manifest.

Design constraints (deliberate, fail-closed)
--------------------------------------------
* Read-only: no Phase 8 output is ever written, mutated, or re-derived here.
* No model training, no Walkability Score prediction, no claim that clusters are
  ground truth, and no conversion of stability metrics into scientific validity.
* Path safety: every artifact path resolved from a manifest is confined to the ML
  artifact root; traversal (``..``, absolute paths, drive letters) is rejected.
* Fail-closed validation: artifacts from different runs are never silently
  combined; a bundle is only ``valid`` when it is ``complete``.
* No HTTP/endpoint dependency: this is a plain service plus data contracts.

The manifest and checked files are never read wholesale into memory: file
integrity is computed by streaming, and cross-phase origin-id consistency is
verified by streaming a single identifier column.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
from datetime import datetime
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

from app.core.config import settings
from app.schemas.ml_artifacts import (
    ArtifactCheck,
    ArtifactScope,
    ArtifactValidationIssue,
    ArtifactValidationResult,
    BundleSummary,
    MLArtifactManifest,
    PhaseArtifactBlock,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Contract constants
# ---------------------------------------------------------------------------

#: Version of the manifest contract produced/consumed by this module.
MANIFEST_SCHEMA_VERSION = "1.0.0"

#: Manifest schema versions this validator accepts.
SUPPORTED_MANIFEST_SCHEMA_VERSIONS: frozenset[str] = frozenset({MANIFEST_SCHEMA_VERSION})

#: Area IDs permitted in an ML artifact bundle.
ALLOWED_AREA_IDS: frozenset[str] = frozenset({"heliopolis", "nasr_city", "obour_city"})

#: Area IDs explicitly rejected (pending boundary; never a valid bundle).
REJECTED_AREA_IDS: frozenset[str] = frozenset({"obour_city_nuca"})

#: Profile labels permitted in an ML artifact bundle.
ALLOWED_PROFILES: frozenset[str] = frozenset({"dimension_level", "indicator_level"})

#: The single cross-phase join key required by the Phase 8 pipeline.
REQUIRED_ALIGNMENT_KEY = "origin_id"

#: Directory (relative to the ML root) holding bundle manifests.
MANIFESTS_SUBDIR = "manifests"

#: Sub-phase directory names beneath the ML root.
PHASE_DIRS: dict[str, str] = {
    "8.4": "phase8_4",
    "8.5": "phase8_5",
    "8.6": "phase8_6",
    "8.7": "phase8_7",
}

#: Whether each sub-phase is specific to an (area, profile) pair or project-wide.
PHASE_SCOPES: dict[str, ArtifactScope] = {
    "8.4": "area_profile",
    "8.5": "area_profile",
    "8.6": "area_profile",
    "8.7": "project_level",
}

#: Canonical artifact inventory per sub-phase. ``suffix`` is appended to
#: ``{area_id}_{profile}_`` for area/profile phases and used verbatim for the
#: project-level Phase 8.7 phase. Required artifacts define a *complete* bundle.
PHASE_ARTIFACT_SPECS: dict[str, dict[str, dict[str, Any]]] = {
    "8.4": {
        "summary": {"suffix": "summary.json", "required": True, "role": "Phase 8.4 exploratory clustering summary"},
        "selection": {"suffix": "selection.json", "required": True, "role": "candidate ranking and recommended configuration"},
        "preprocessing": {"suffix": "preprocessing.json", "required": True, "role": "scaler, retained rows and origin-id preservation"},
        "clusters": {"suffix": "clusters.csv", "required": True, "role": "per-origin exploratory cluster assignment (join anchor)"},
        "candidate_metrics": {"suffix": "candidate_metrics.csv", "required": False, "role": "full candidate metric table"},
        "cluster_size_summary": {"suffix": "cluster_size_summary.csv", "required": False, "role": "cluster size summary"},
        "feature_cluster_map": {"suffix": "feature_cluster_map.csv", "required": False, "role": "per-cluster feature mapping"},
        "feature_input_map": {"suffix": "feature_input_map.csv", "required": False, "role": "feature input provenance"},
    },
    "8.5": {
        "validation_metadata": {"suffix": "validation_metadata.json", "required": True, "role": "spatial-fold validation metadata and reference"},
        "validation_coverage": {"suffix": "validation_coverage.json", "required": True, "role": "cohort coverage reconciliation"},
        "stability_summary": {"suffix": "stability_summary.json", "required": True, "role": "per-gap stability summary (internal consistency, not validity)"},
        "gap_comparison": {"suffix": "gap_comparison.csv", "required": True, "role": "per-gap sensitivity comparison"},
        "spatial_fold_validation": {"suffix": "spatial_fold_validation.csv", "required": False, "role": "per-fold held-out validation"},
        "cluster_profiles": {"suffix": "cluster_profiles.csv", "required": False, "role": "descriptive cluster profiles"},
        "cluster_sizes": {"suffix": "cluster_sizes.csv", "required": False, "role": "descriptive cluster sizes"},
        "geographic_summary": {"suffix": "geographic_summary.csv", "required": False, "role": "supporting geographic context only"},
    },
    "8.6": {
        "explainability_metadata": {"suffix": "explainability_metadata.json", "required": True, "role": "clustering explainability metadata and safeguards"},
        "stability_aware_interpretation": {"suffix": "stability_aware_interpretation.json", "required": True, "role": "stability-aware qualification of clusters"},
        "feature_distinction_metrics": {"suffix": "feature_distinction_metrics.csv", "required": True, "role": "descriptive feature distinction metrics"},
        "feature_distinction_ranking": {"suffix": "feature_distinction_ranking.csv", "required": True, "role": "unit-free feature distinction ranking"},
        "cluster_feature_profiles": {"suffix": "cluster_feature_profiles.csv", "required": False, "role": "per-cluster feature profiles"},
        "area_wide_feature_profile": {"suffix": "area_wide_feature_profile.csv", "required": False, "role": "area-wide feature profile"},
        "cluster_interpretation_summaries": {"suffix": "cluster_interpretation_summaries.json", "required": False, "role": "per-cluster neutral interpretation summaries"},
        "geographic_context": {"suffix": "geographic_context.csv", "required": False, "role": "supporting geographic context only"},
    },
    "8.7": {
        "assessment_metadata": {"suffix": "phase8_7_assessment_metadata.json", "required": True, "role": "project-level supervised-feasibility assessment metadata"},
        "area_readiness": {"suffix": "phase8_7_area_readiness.json", "required": True, "role": "per-area supervised-readiness verdicts"},
        "target_feasibility_assessment": {"suffix": "phase8_7_target_feasibility_assessment.json", "required": True, "role": "target feasibility assessment"},
        "leakage_assessment": {"suffix": "phase8_7_leakage_assessment.json", "required": True, "role": "fail-closed leakage assessment"},
        "external_target_inventory": {"suffix": "phase8_7_external_target_inventory.json", "required": False, "role": "unverified external target inventory"},
        "external_target_inventory_csv": {"suffix": "phase8_7_external_target_inventory.csv", "required": False, "role": "unverified external target inventory (tabular)"},
        "feasibility_report": {"suffix": "phase8_7_feasibility_report.md", "required": False, "role": "human-readable feasibility report"},
        "area_readiness_csv": {"suffix": "phase8_7_area_readiness.csv", "required": False, "role": "per-area readiness table"},
    },
}


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class MLArtifactError(RuntimeError):
    """Base error for ML artifact management failures."""


class MLArtifactPathError(MLArtifactError):
    """Raised when an artifact path escapes the ML artifact root or is malformed."""


class MLArtifactManifestMissingError(FileNotFoundError, MLArtifactError):
    """Raised when a requested bundle manifest does not exist or is malformed."""


class MLArtifactUnsupportedAreaError(MLArtifactError):
    """Raised when an area ID is not permitted for ML artifact bundles."""


class MLArtifactUnsupportedProfileError(MLArtifactError):
    """Raised when a profile label is not permitted for ML artifact bundles."""


class MLArtifactValidationError(MLArtifactError):
    """Raised (fail-closed) when a requested bundle does not validate as complete."""

    def __init__(self, message: str, result: ArtifactValidationResult) -> None:
        super().__init__(message)
        self.result = result


# ---------------------------------------------------------------------------
# Low-level helpers (streaming / bounded, never load whole datasets)
# ---------------------------------------------------------------------------


def _sanitize_json_value(val: Any) -> Any:
    """Convert NaN/Inf floats into None recursively for strict JSON compliance."""
    if isinstance(val, float):
        return val if math.isfinite(val) else None
    if isinstance(val, dict):
        return {k: _sanitize_json_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_sanitize_json_value(v) for v in val]
    return val


def sha256_of_file(path: Path, chunk_size: int = 1 << 20) -> str:
    """Return the SHA-256 hex digest of a file, streamed in bounded chunks.

    The file is never read into memory as a whole.
    """
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp, returning None when unusable."""
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def artifact_relative_path(phase: str, area_id: str, profile: str, suffix: str) -> str:
    """Build the ML-root-relative path for a phase artifact (POSIX separators)."""
    phase_dir = PHASE_DIRS[phase]
    if PHASE_SCOPES[phase] == "project_level":
        return f"{phase_dir}/{suffix}"
    return f"{phase_dir}/{area_id}/{profile}/{area_id}_{profile}_{suffix}"


@lru_cache(maxsize=64)
def _load_manifest_json(path_str: str) -> dict[str, Any]:
    """Read and cache a manifest JSON document (manifests are small and static)."""
    path = Path(path_str)
    if not path.exists():
        raise MLArtifactManifestMissingError("Requested ML artifact bundle manifest is missing.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.error("Malformed ML artifact manifest at %s: %s", path.name, exc)
        raise MLArtifactManifestMissingError("ML artifact bundle manifest is malformed.") from exc
    return _sanitize_json_value(data)


def clear_manifest_cache() -> None:
    """Invalidate the cached manifest documents.

    Must be called after a manifest is (re)written so that subsequent loads read the
    file from disk instead of a stale cached copy. Persisting a manifest is otherwise
    the only operation that can change a manifest's bytes during a process lifetime.
    """
    _load_manifest_json.cache_clear()


def _read_id_column_stats(
    path: Path,
    column: str = REQUIRED_ALIGNMENT_KEY,
    max_rows: int = 5_000_000,
) -> dict[str, int] | None:
    """Stream a single identifier column and return bounded summary statistics.

    Only the requested column is retained; the rest of each row is discarded, so
    the full CSV is never held in memory. Returns ``None`` when the column cannot
    be located or the file cannot be read.
    """
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            try:
                header = next(reader)
            except StopIteration:
                return None
            try:
                idx = header.index(column)
            except ValueError:
                return None
            seen: set[str] = set()
            n_rows = 0
            n_null = 0
            for row in reader:
                if n_rows >= max_rows:
                    break
                n_rows += 1
                if idx >= len(row):
                    n_null += 1
                    continue
                value = row[idx].strip()
                if not value:
                    n_null += 1
                    continue
                seen.add(value)
            return {
                "n_rows": n_rows,
                "n_unique": len(seen),
                "n_null": n_null,
                "n_duplicate": n_rows - n_null - len(seen),
            }
    except OSError:
        return None


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------


class MLArtifactService:
    """Read-only, path-safe access to Phase 8 ML artifact bundles."""

    def __init__(self, data_root: Path | None = None, ml_root: Path | None = None) -> None:
        self.data_root = Path(data_root) if data_root else settings.DATA_DIR
        self.ml_root = (
            Path(ml_root) if ml_root else self.data_root / "processed" / "ml"
        )

    # -- path safety --------------------------------------------------------

    @property
    def ml_root_resolved(self) -> Path:
        return self.ml_root.resolve()

    @property
    def manifests_dir(self) -> Path:
        return self.ml_root / MANIFESTS_SUBDIR

    def resolve_artifact_path(self, relative_path: str) -> Path:
        """Resolve an ML-root-relative path, rejecting traversal outside the root."""
        if not relative_path or not str(relative_path).strip():
            raise MLArtifactPathError("Artifact path is empty.")
        normalized = str(relative_path).strip().replace("\\", "/")
        pure = PurePosixPath(normalized)
        if pure.is_absolute() or pure.drive:
            raise MLArtifactPathError("Artifact path must be relative to the ML artifact root.")
        if any(part == ".." for part in pure.parts):
            raise MLArtifactPathError("Artifact path must not contain parent-directory traversal.")
        resolved = (self.ml_root / Path(*pure.parts)).resolve()
        if not resolved.is_relative_to(self.ml_root_resolved):
            raise MLArtifactPathError("Artifact path escapes the ML artifact root.")
        return resolved

    # -- manifest locations -------------------------------------------------

    @staticmethod
    def bundle_id(area_id: str, profile: str) -> str:
        return f"{area_id}__{profile}"

    def manifest_relative_path(self, area_id: str, profile: str) -> str:
        return f"{MANIFESTS_SUBDIR}/{self.bundle_id(area_id, profile)}.json"

    def manifest_path_for(self, area_id: str, profile: str) -> Path:
        return self.resolve_artifact_path(self.manifest_relative_path(area_id, profile))

    # -- validation of request identifiers ----------------------------------

    def _ensure_allowed_area(self, area_id: str) -> None:
        if area_id in REJECTED_AREA_IDS:
            raise MLArtifactUnsupportedAreaError(
                f"Study area '{area_id}' is explicitly rejected (pending boundary); "
                f"permitted areas: {sorted(ALLOWED_AREA_IDS)}."
            )
        if area_id not in ALLOWED_AREA_IDS:
            raise MLArtifactUnsupportedAreaError(
                f"Study area '{area_id}' is not permitted; permitted areas: {sorted(ALLOWED_AREA_IDS)}."
            )

    def _ensure_allowed_profile(self, profile: str) -> None:
        if profile not in ALLOWED_PROFILES:
            raise MLArtifactUnsupportedProfileError(
                f"Profile '{profile}' is not permitted; permitted profiles: {sorted(ALLOWED_PROFILES)}."
            )

    # -- discovery ----------------------------------------------------------

    def list_available_bundles(self) -> list[BundleSummary]:
        """List valid bundle manifests present under ``manifests/`` (no content loaded).

        Only manifests whose ``{area_id}__{profile}`` stem names an allowed area and an
        allowed profile are reported, so a manifest belonging to a rejected/pending area
        (e.g. ``obour_city_nuca``) is never surfaced as an available bundle. This is a
        filename-level probe only; manifest content is neither loaded nor validated.
        """
        out: list[BundleSummary] = []
        directory = self.manifests_dir
        if not directory.is_dir():
            return out
        for entry in sorted(directory.glob("*.json")):
            bundle_id = entry.stem
            if "__" not in bundle_id:
                continue
            area_id, _, profile = bundle_id.partition("__")
            if area_id not in ALLOWED_AREA_IDS or profile not in ALLOWED_PROFILES:
                continue
            out.append(
                BundleSummary(
                    bundle_id=bundle_id,
                    area_id=area_id,
                    profile=profile,
                    manifest_relative_path=f"{MANIFESTS_SUBDIR}/{entry.name}",
                    manifest_exists=True,
                )
            )
        return out

    def discover_declared_bundles(self) -> list[BundleSummary]:
        """List the (area, profile) bundles the manifest contract expects.

        A bundle is *declared* when its Phase 8.4 output directory exists; this is a
        directory-level probe only and never asserts that the bundle is complete. The
        iteration is confined to allowed areas (so ``obour_city_nuca`` is never probed)
        and allowed profiles, which is exactly the set of bundle trees that exist under
        ``phase8_4/`` in the generated outputs.
        """
        out: list[BundleSummary] = []
        for area_id in sorted(ALLOWED_AREA_IDS):
            for profile in sorted(ALLOWED_PROFILES):
                phase_dir = self.ml_root / PHASE_DIRS["8.4"] / area_id / profile
                if not phase_dir.is_dir():
                    continue
                out.append(
                    BundleSummary(
                        bundle_id=self.bundle_id(area_id, profile),
                        area_id=area_id,
                        profile=profile,
                        manifest_relative_path=self.manifest_relative_path(area_id, profile),
                        manifest_exists=self.manifest_path_for(area_id, profile).exists(),
                    )
                )
        return out

    # -- manifest loading ---------------------------------------------------

    def load_manifest(self, area_id: str, profile: str) -> MLArtifactManifest:
        """Load and parse a bundle manifest; raises if the area/profile is not permitted."""
        self._ensure_allowed_area(area_id)
        self._ensure_allowed_profile(profile)
        path = self.manifest_path_for(area_id, profile)
        raw = _load_manifest_json(str(path))
        try:
            return MLArtifactManifest.model_validate(raw)
        except Exception as exc:  # pydantic ValidationError and friends
            logger.error("Invalid ML artifact manifest structure for %s: %s", path.name, exc)
            raise MLArtifactManifestMissingError(
                "ML artifact bundle manifest does not match the expected schema."
            ) from exc

    # -- validation ---------------------------------------------------------

    def validate_bundle(
        self, area_id: str, profile: str, *, deep_origin_check: bool = True
    ) -> ArtifactValidationResult:
        """Validate a requested (area, profile) bundle. Never raises for logical issues."""
        if area_id in REJECTED_AREA_IDS or area_id not in ALLOWED_AREA_IDS:
            return self._rejected_result(
                area_id,
                profile,
                "rejected_area_id" if area_id in REJECTED_AREA_IDS else "unsupported_area_id",
                (
                    f"Study area '{area_id}' is explicitly rejected (pending boundary); "
                    if area_id in REJECTED_AREA_IDS
                    else f"Study area '{area_id}' is not permitted; "
                )
                + f"permitted areas: {sorted(ALLOWED_AREA_IDS)}.",
            )
        if profile not in ALLOWED_PROFILES:
            return self._rejected_result(
                area_id,
                profile,
                "unsupported_profile",
                f"Profile '{profile}' is not permitted; permitted profiles: {sorted(ALLOWED_PROFILES)}.",
            )
        try:
            manifest = self.load_manifest(area_id, profile)
        except MLArtifactManifestMissingError:
            return self._rejected_result(
                area_id,
                profile,
                "manifest_missing",
                f"No manifest found for bundle '{self.bundle_id(area_id, profile)}'.",
                status="missing",
            )
        except MLArtifactPathError as exc:
            return self._rejected_result(area_id, profile, "unsafe_manifest_path", str(exc))
        return self.validate_manifest(manifest, deep_origin_check=deep_origin_check)

    def get_validated_bundle(
        self, area_id: str, profile: str, *, deep_origin_check: bool = True
    ) -> tuple[MLArtifactManifest, ArtifactValidationResult]:
        """Return a bundle only after it validates as a complete, consistent bundle.

        Raises :class:`MLArtifactValidationError` when the bundle is not complete, so
        that incomplete or cross-run artifact sets are never silently consumed.
        """
        manifest = self.load_manifest(area_id, profile)
        result = self.validate_manifest(manifest, deep_origin_check=deep_origin_check)
        if not result.valid:
            raise MLArtifactValidationError(
                f"ML artifact bundle '{self.bundle_id(area_id, profile)}' is not valid "
                f"(status='{result.status}', {len(result.errors)} error(s)).",
                result,
            )
        return manifest, result

    def get_artifact_metadata(
        self, manifest: MLArtifactManifest, phase: str, artifact_key: str
    ) -> ArtifactCheck | None:
        """Return filesystem metadata for one declared artifact without loading content."""
        block = manifest.feasibility if phase == "8.7" else manifest.phases.get(phase)
        if block is None:
            return None
        ref = block.artifacts.get(artifact_key)
        if ref is None:
            return None
        try:
            path = self.resolve_artifact_path(ref.relative_path)
        except MLArtifactPathError:
            return ArtifactCheck(
                artifact_key=artifact_key,
                phase=phase,
                relative_path=ref.relative_path,
                required=ref.required,
                status="unreadable",
            )
        exists = path.exists()
        size = path.stat().st_size if exists else None
        return ArtifactCheck(
            artifact_key=artifact_key,
            phase=phase,
            relative_path=ref.relative_path,
            required=ref.required,
            declared_exists=ref.exists,
            actual_exists=exists,
            declared_size_bytes=ref.size_bytes,
            actual_size_bytes=size,
            size_ok=(ref.size_bytes == size) if (ref.size_bytes is not None and size is not None) else None,
            declared_sha256=ref.sha256,
            status="not_checked" if exists else "missing",
        )

    # -- internal validators ------------------------------------------------

    @staticmethod
    def _rejected_result(
        area_id: str,
        profile: str,
        code: str,
        message: str,
        *,
        status: str = "invalid",
    ) -> ArtifactValidationResult:
        return ArtifactValidationResult(
            valid=False,
            status=status,  # type: ignore[arg-type]
            area_id=area_id,
            profile=profile,
            errors=[ArtifactValidationIssue(code=code, severity="error", message=message)],
            warnings=[],
            checked_artifacts=[],
            bundle_metadata={"bundle_id": MLArtifactService.bundle_id(area_id, profile)},
        )

    def validate_manifest(
        self, manifest: MLArtifactManifest, *, deep_origin_check: bool = True
    ) -> ArtifactValidationResult:
        """Fail-closed validation of a loaded manifest against the filesystem."""
        errors: list[ArtifactValidationIssue] = []
        warnings: list[ArtifactValidationIssue] = []
        checks: list[ArtifactCheck] = []

        def err(code: str, message: str, phase: str | None = None, key: str | None = None) -> None:
            errors.append(
                ArtifactValidationIssue(code=code, severity="error", message=message, phase=phase, artifact_key=key)
            )

        def warn(code: str, message: str, phase: str | None = None, key: str | None = None) -> None:
            warnings.append(
                ArtifactValidationIssue(code=code, severity="warning", message=message, phase=phase, artifact_key=key)
            )

        flags = {
            "structural": False,
            "incompatible": False,
            "missing_required": False,
            "content_stale": False,
            "order_stale": False,
            "incomplete": False,
        }

        area_id = manifest.area_id
        profile = manifest.profile

        # 1. Manifest structure and supported schema version.
        if manifest.manifest_schema_version not in SUPPORTED_MANIFEST_SCHEMA_VERSIONS:
            flags["structural"] = True
            err(
                "unsupported_manifest_schema_version",
                f"Manifest schema version '{manifest.manifest_schema_version}' is not supported; "
                f"supported versions: {sorted(SUPPORTED_MANIFEST_SCHEMA_VERSIONS)}.",
            )

        # 2. Allowed area IDs (reject obour_city_nuca explicitly).
        if area_id in REJECTED_AREA_IDS:
            flags["structural"] = True
            err(
                "rejected_area_id",
                f"Study area '{area_id}' is explicitly rejected (pending boundary); "
                f"permitted areas: {sorted(ALLOWED_AREA_IDS)}.",
            )
        elif area_id not in ALLOWED_AREA_IDS:
            flags["structural"] = True
            err(
                "unsupported_area_id",
                f"Study area '{area_id}' is not permitted; permitted areas: {sorted(ALLOWED_AREA_IDS)}.",
            )

        # 3. Allowed profiles.
        if profile not in ALLOWED_PROFILES:
            flags["structural"] = True
            err(
                "unsupported_profile",
                f"Profile '{profile}' is not permitted; permitted profiles: {sorted(ALLOWED_PROFILES)}.",
            )

        # 4. Declared bundle status.
        if manifest.bundle_status != "complete":
            flags["incomplete"] = True
            warn("bundle_marked_incomplete", "Manifest declares bundle_status='incomplete'.")

        # 5. Identity consistency between the manifest and its compatibility block.
        compat = manifest.compatibility
        if compat is None:
            warn(
                "compatibility_block_absent",
                "Manifest has no compatibility block; cross-phase area/profile compatibility cannot be verified.",
            )
        else:
            if compat.area_id != area_id or compat.profile != profile:
                flags["incompatible"] = True
                err(
                    "incompatible_bundle_identity",
                    f"Compatibility block declares area/profile "
                    f"'{compat.area_id}/{compat.profile}' but the manifest is "
                    f"'{area_id}/{profile}'.",
                )

        # 6. Per-phase artifact existence, size and checksum.
        for phase in ("8.4", "8.5", "8.6"):
            block = manifest.phases.get(phase)
            if block is not None:
                self._validate_phase_block(phase, block, checks, err, warn, flags)
        if manifest.feasibility is not None:
            self._validate_phase_block("8.7", manifest.feasibility, checks, err, warn, flags)

        # 7. Required artifacts must be declared for every phase.
        for phase, specs in PHASE_ARTIFACT_SPECS.items():
            block = manifest.feasibility if phase == "8.7" else manifest.phases.get(phase)
            declared = set(block.artifacts.keys()) if block is not None else set()
            for key, spec in specs.items():
                if spec["required"] and key not in declared:
                    flags["missing_required"] = True
                    err(
                        "required_artifact_not_declared",
                        f"Required artifact '{key}' for Phase {phase} is not declared in the manifest.",
                        phase=phase,
                        key=key,
                    )

        # 8. Cross-phase compatibility (8.4 <-> 8.5 <-> 8.6) and origin-id consistency.
        self._validate_cross_phase(manifest, err, warn, flags, deep_origin_check=deep_origin_check)

        status = self._derive_status(flags)
        bundle_metadata = {
            "manifest_schema_version": manifest.manifest_schema_version,
            "bundle_id": manifest.bundle_id,
            "area_id": area_id,
            "profile": profile,
            "declared_bundle_status": manifest.bundle_status,
            "manifest_generated_at_utc": manifest.generated_at_utc,
            "feature_names": compat.feature_names if compat else manifest.profile_metadata.feature_names,
            "feature_count": manifest.profile_metadata.feature_count,
            "alignment_key": compat.alignment_key if compat else manifest.profile_metadata.alignment_key,
            "n_clustered_origins": compat.n_clustered_origins if compat else manifest.profile_metadata.n_clustered_origins,
            "stability_confidence": manifest.profile_metadata.stability_confidence,
            "phase_generated_at_utc": {
                "8.4": compat.phase8_4_generated_at_utc if compat else None,
                "8.5": compat.phase8_5_generated_at_utc if compat else None,
                "8.6": compat.phase8_6_generated_at_utc if compat else None,
                "8.7": compat.phase8_7_generated_at_utc if compat else None,
            },
            "phase8_7_project_status": compat.phase8_7_project_status if compat else None,
            "phases_present": sorted(manifest.phases.keys()),
            "feasibility_scope": manifest.feasibility.scope if manifest.feasibility else None,
            "feasibility_available": bool(manifest.feasibility and manifest.feasibility.available),
            "upstream_dependencies": list(manifest.upstream_dependencies),
            "error_count": len(errors),
            "warning_count": len(warnings),
        }

        return ArtifactValidationResult(
            valid=status == "complete",
            status=status,  # type: ignore[arg-type]
            area_id=area_id,
            profile=profile,
            errors=errors,
            warnings=warnings,
            checked_artifacts=checks,
            bundle_metadata=bundle_metadata,
        )

    def _validate_phase_block(
        self,
        phase: str,
        block: PhaseArtifactBlock,
        checks: list[ArtifactCheck],
        err: Any,
        warn: Any,
        flags: dict[str, bool],
    ) -> None:
        for key, ref in block.artifacts.items():
            required = bool(ref.required)
            try:
                path = self.resolve_artifact_path(ref.relative_path)
            except MLArtifactPathError as exc:
                flags["structural"] = True
                err("unsafe_artifact_path", str(exc), phase=phase, key=key)
                continue

            actual_exists = path.exists()
            actual_size: int | None = None
            actual_sha: str | None = None
            status: str = "not_checked"
            size_ok: bool | None = None
            checksum_ok: bool | None = None

            if not actual_exists:
                status = "missing"
                if required:
                    flags["missing_required"] = True
                    err(
                        "required_artifact_missing",
                        f"Required artifact '{key}' (Phase {phase}) is missing at '{ref.relative_path}'.",
                        phase=phase,
                        key=key,
                    )
                else:
                    flags["incomplete"] = True
                    warn(
                        "optional_artifact_missing",
                        f"Optional artifact '{key}' (Phase {phase}) is missing at '{ref.relative_path}'; "
                        "the bundle is therefore not complete.",
                        phase=phase,
                        key=key,
                    )
            else:
                try:
                    actual_size = path.stat().st_size
                    actual_sha = sha256_of_file(path)
                except OSError as exc:
                    status = "unreadable"
                    flags["structural"] = True
                    err(
                        "artifact_unreadable",
                        f"Artifact '{key}' (Phase {phase}) could not be read: {exc}.",
                        phase=phase,
                        key=key,
                    )
                    checks.append(
                        ArtifactCheck(
                            artifact_key=key,
                            phase=phase,
                            relative_path=ref.relative_path,
                            required=required,
                            declared_exists=ref.exists,
                            actual_exists=True,
                            declared_size_bytes=ref.size_bytes,
                            declared_sha256=ref.sha256,
                            status="unreadable",
                        )
                    )
                    continue

                if ref.size_bytes is not None:
                    size_ok = ref.size_bytes == actual_size
                    if not size_ok:
                        flags["content_stale"] = True
                        (err if required else warn)(
                            "artifact_size_mismatch",
                            f"Artifact '{key}' (Phase {phase}) size {actual_size} does not match "
                            f"the manifest value {ref.size_bytes}.",
                            phase=phase,
                            key=key,
                        )
                elif required:
                    warn(
                        "artifact_size_unavailable",
                        f"Artifact '{key}' (Phase {phase}) has no recorded size; integrity is unverified.",
                        phase=phase,
                        key=key,
                    )

                if ref.sha256 is not None:
                    checksum_ok = ref.sha256.strip().lower() == actual_sha.lower()
                    if not checksum_ok:
                        flags["content_stale"] = True
                        (err if required else warn)(
                            "artifact_checksum_mismatch",
                            f"Artifact '{key}' (Phase {phase}) SHA-256 does not match the manifest "
                            "(the file changed after the manifest was generated).",
                            phase=phase,
                            key=key,
                        )
                elif required:
                    warn(
                        "artifact_checksum_unavailable",
                        f"Artifact '{key}' (Phase {phase}) has no recorded SHA-256; integrity is unverified.",
                        phase=phase,
                        key=key,
                    )

                if ref.exists is False:
                    warn(
                        "artifact_presence_changed",
                        f"Artifact '{key}' (Phase {phase}) was recorded as absent but now exists.",
                        phase=phase,
                        key=key,
                    )

                if size_ok is False:
                    status = "size_mismatch"
                elif checksum_ok is False:
                    status = "checksum_mismatch"
                else:
                    status = "ok"

            checks.append(
                ArtifactCheck(
                    artifact_key=key,
                    phase=phase,
                    relative_path=ref.relative_path,
                    required=required,
                    declared_exists=ref.exists,
                    actual_exists=actual_exists,
                    declared_size_bytes=ref.size_bytes,
                    actual_size_bytes=actual_size,
                    size_ok=size_ok,
                    declared_sha256=ref.sha256,
                    actual_sha256=actual_sha,
                    checksum_ok=checksum_ok,
                    status=status,  # type: ignore[arg-type]
                )
            )

    def _validate_cross_phase(
        self,
        manifest: MLArtifactManifest,
        err: Any,
        warn: Any,
        flags: dict[str, bool],
        *,
        deep_origin_check: bool,
    ) -> None:
        compat = manifest.compatibility

        # -- Feature-definition consistency across phases -------------------
        feature_sets: list[tuple[str, list[str]]] = []
        for phase in ("8.4", "8.5", "8.6"):
            block = manifest.phases.get(phase)
            if block is not None and block.feature_names:
                feature_sets.append((phase, list(block.feature_names)))
        if compat is not None and compat.feature_names:
            feature_sets.append(("compatibility", list(compat.feature_names)))
        if manifest.profile_metadata.feature_names:
            feature_sets.append(("profile_metadata", list(manifest.profile_metadata.feature_names)))

        if len(feature_sets) >= 2:
            reference_phase, reference = feature_sets[0]
            reference_sorted = sorted(reference)
            for phase, names in feature_sets[1:]:
                if sorted(names) != reference_sorted:
                    flags["incompatible"] = True
                    err(
                        "incompatible_feature_definitions",
                        f"Feature definitions differ between '{reference_phase}' and '{phase}'; "
                        "artifacts from different profiles/runs must not be combined.",
                        phase=phase,
                    )
        declared_count = manifest.profile_metadata.feature_count
        if declared_count is not None and manifest.profile_metadata.feature_names:
            if declared_count != len(manifest.profile_metadata.feature_names):
                flags["incompatible"] = True
                err(
                    "inconsistent_feature_count",
                    f"Declared feature_count {declared_count} does not match the "
                    f"{len(manifest.profile_metadata.feature_names)} recorded feature names.",
                )

        # -- Profile consistency --------------------------------------------
        internal = manifest.profile_metadata.profile_internal
        expected_internal = {
            "dimension_level": "dimension",
            "indicator_level": "indicator",
        }.get(manifest.profile)
        if internal is not None and expected_internal is not None and internal != expected_internal:
            flags["incompatible"] = True
            err(
                "incompatible_profile",
                f"profile_internal '{internal}' is inconsistent with profile '{manifest.profile}'.",
            )

        # -- Alignment key ---------------------------------------------------
        if compat is not None:
            if compat.alignment_key is not None and compat.alignment_key != REQUIRED_ALIGNMENT_KEY:
                flags["incompatible"] = True
                err(
                    "incompatible_alignment_key",
                    f"Cross-phase alignment key '{compat.alignment_key}' is not the required "
                    f"'{REQUIRED_ALIGNMENT_KEY}'.",
                )
            elif compat.alignment_key is None and (manifest.phases.get("8.5") or manifest.phases.get("8.6")):
                warn(
                    "alignment_key_unavailable",
                    "Cross-phase alignment key is not recorded; origin-id consistency cannot be confirmed from metadata.",
                )

        # -- Origin count consistency across phases -------------------------
        if compat is not None:
            counts = {
                "8.4 n_clustered_origins": compat.n_clustered_origins,
                "8.5 included_in_profile": compat.n_phase8_5_included_origins,
                "8.6 n_labelled_origins": compat.n_phase8_6_labelled_origins,
            }
            present = {k: v for k, v in counts.items() if v is not None}
            if len(set(present.values())) > 1:
                flags["incompatible"] = True
                err(
                    "incompatible_origin_counts",
                    "Cross-phase origin counts disagree "
                    + ", ".join(f"{k}={v}" for k, v in present.items())
                    + "; artifacts from different runs must not be combined.",
                )
            elif len(present) < 3:
                warn(
                    "origin_count_partial",
                    "Cross-phase origin counts are only partially recorded "
                    f"({', '.join(f'{k}={v}' for k, v in present.items()) or 'none'}); "
                    "full origin consistency cannot be confirmed from metadata.",
                )

        # -- Phase ordering / staleness -------------------------------------
        if compat is not None:
            gen84 = _parse_timestamp(compat.phase8_4_generated_at_utc)
            gen85 = _parse_timestamp(compat.phase8_5_generated_at_utc)
            gen86 = _parse_timestamp(compat.phase8_6_generated_at_utc)
            if gen84 is not None and gen85 is not None and gen85 < gen84:
                flags["order_stale"] = True
                warn(
                    "stale_phase_ordering",
                    "Phase 8.5 was generated before Phase 8.4; the validation may not match the "
                    "clustering it references.",
                    phase="8.5",
                )
            if gen85 is not None and gen86 is not None and gen86 < gen85:
                flags["order_stale"] = True
                warn(
                    "stale_phase_ordering",
                    "Phase 8.6 was generated before Phase 8.5; the explainability may not match the "
                    "validation it references.",
                    phase="8.6",
                )
            if gen84 is not None and gen86 is not None and gen86 < gen84:
                flags["order_stale"] = True
                warn(
                    "stale_phase_ordering",
                    "Phase 8.6 was generated before Phase 8.4.",
                    phase="8.6",
                )

        # -- Bounded origin-id consistency check on the join anchor ----------
        if deep_origin_check:
            self._check_origin_id_anchor(manifest, err, warn, flags)

    def _check_origin_id_anchor(
        self,
        manifest: MLArtifactManifest,
        err: Any,
        warn: Any,
        flags: dict[str, bool],
    ) -> None:
        block = manifest.phases.get("8.4")
        if block is None:
            return
        ref = block.artifacts.get("clusters")
        if ref is None or not ref.relative_path.endswith(".csv"):
            return
        try:
            path = self.resolve_artifact_path(ref.relative_path)
        except MLArtifactPathError:
            return
        if not path.exists():
            return
        stats = _read_id_column_stats(path)
        if stats is None:
            warn(
                "origin_id_check_unavailable",
                "The Phase 8.4 clusters artifact could not be scanned for the origin_id column; "
                "per-row origin-id consistency was not verified.",
                phase="8.4",
                key="clusters",
            )
            return
        expected = manifest.compatibility.n_clustered_origins if manifest.compatibility else None
        if expected is None:
            expected = manifest.profile_metadata.n_clustered_origins
        if stats["n_null"]:
            flags["incompatible"] = True
            err(
                "origin_id_nulls",
                f"The Phase 8.4 clusters artifact contains {stats['n_null']} null origin_ids; "
                "a cross-phase join cannot be trusted.",
                phase="8.4",
                key="clusters",
            )
        if stats["n_duplicate"]:
            flags["incompatible"] = True
            err(
                "origin_id_duplicates",
                f"The Phase 8.4 clusters artifact contains {stats['n_duplicate']} duplicate origin_ids.",
                phase="8.4",
                key="clusters",
            )
        if expected is not None and stats["n_unique"] != expected:
            flags["incompatible"] = True
            err(
                "incompatible_origin_ids",
                f"The Phase 8.4 clusters artifact holds {stats['n_unique']} unique origin_ids but the "
                f"manifest declares {expected}; cross-phase joins would mix different origin sets.",
                phase="8.4",
                key="clusters",
            )

    @staticmethod
    def _derive_status(flags: dict[str, bool]) -> str:
        if flags["structural"]:
            return "invalid"
        if flags["incompatible"]:
            return "incompatible"
        if flags["missing_required"]:
            return "missing"
        if flags["content_stale"]:
            return "stale"
        if flags["order_stale"]:
            return "stale"
        if flags["incomplete"]:
            return "incomplete"
        return "complete"


@lru_cache(maxsize=1)
def get_ml_artifact_service() -> MLArtifactService:
    """Return a cached MLArtifactService instance for dependency injection."""
    return MLArtifactService()
