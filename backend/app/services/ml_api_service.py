"""Read-only ML API service for the Phase 9.5.1 backend integration layer.

This service is a thin, read-only façade over the Phase 8.4/8.5/8.6 (area/profile)
and Phase 8.7 (project-level) ML artifacts. It reuses the existing
:class:`~app.services.ml_artifact_service.MLArtifactService` for safe path
resolution and fail-closed manifest validation, and it never writes, re-derives,
retrains or mutates any Phase 8 artifact or manifest.

Design constraints
------------------
* A bundle manifest is validated before any of its artifact data is served; only a
  ``complete`` (``valid``) bundle is ever returned.
* Paths always come from the manifest through the path-safe resolver; absolute
  local filesystem paths are never exposed to callers.
* JSON is parsed defensively and CSVs are streamed with a bounded row limit, so no
  unrelated large file is read wholesale and no mutable artifact content is cached
  indefinitely (artifacts are read from disk per request).
* Project-level Phase 8.7 handling is kept separate from area/profile bundles: the
  project-level artifacts are read once from ``feasibility/`` and never duplicated per
  area or per profile.
* No scientific value is created here: the service returns the stored Phase 8
  outputs verbatim, including the neutral cluster labels, confidence states, the
  ``not_ready`` supervised-feasibility verdict and every recorded limitation.
"""

from __future__ import annotations

import csv
import json
import logging
import re
from pathlib import Path
from typing import Any

from app.schemas.ml_api import (
    MLArtifactProvenance,
    MLAvailabilityArtifact,
    MLAvailabilityProfile,
    MLAvailabilityResponse,
    MLClusterAssignment,
    MLClustersResponse,
    MLClusterSizeEntry,
    MLExplainabilityResponse,
    MLSupervisedFeasibilityResponse,
    MLTable,
    MLValidationResponse,
)
from app.schemas.ml_artifacts import (
    ArtifactReference,
    ArtifactValidationResult,
    MLArtifactManifest,
    PhaseArtifactBlock,
)
from app.services.data_loader import (
    AreaNotFoundError,
    AreaPendingError,
    DataService,
    get_data_service,
)
from app.services.ml_artifact_service import (
    ALLOWED_AREA_IDS,
    ALLOWED_PROFILES,
    MLArtifactError,
    MLArtifactManifestMissingError,
    MLArtifactService,
    MLArtifactUnsupportedAreaError,
    PHASE_ARTIFACT_SPECS,
    _sanitize_json_value,
    artifact_relative_path,
    get_ml_artifact_service,
)

logger = logging.getLogger(__name__)

#: Maximum number of CSV rows streamed per artifact (bounded-memory read).
MAX_CSV_ROWS = 50_000

#: Logical project-level phase identifier.
PROJECT_PHASE = "8.7"

#: Area/profile phases handled as per-bundle data.
BUNDLE_PHASES = ("8.4", "8.5", "8.6")

#: Project-level artifact keys surfaced by the supervised-feasibility endpoint.
PROJECT_RESPONSE_KEYS = (
    "assessment_metadata",
    "area_readiness",
    "target_feasibility_assessment",
    "leakage_assessment",
    "external_target_inventory",
)


class MLProfileValidationError(ValueError):
    """Raised when a requested ML profile query value is not permitted (422)."""


class MLProjectArtifactInconsistencyError(MLArtifactError):
    """Raised when the available bundle manifests disagree about the shared project-level
    Phase 8.7 artifacts, or when a manifest's Phase 8.7 block fails its contract/filesystem
    check. Failing closed here avoids silently trusting one arbitrarily chosen manifest's
    feasibility block (HTTP 409)."""


def _parse_bool(value: Any) -> bool | None:
    """Parse a CSV boolean cell without coercing unknown text into a value."""
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in ("true", "1", "yes", "y", "t"):
        return True
    if text in ("false", "0", "no", "n", "f"):
        return False
    return None


def _parse_int(value: Any) -> int | None:
    """Parse a CSV integer cell, returning None when it is not a clean integer."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except (TypeError, ValueError):
        return None


def _parse_float(value: Any) -> float | None:
    """Parse a CSV float cell, returning None when it is not numeric."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Public-response path sanitization
# ---------------------------------------------------------------------------

#: Sentinel returned when a value cannot be represented without exposing a
#: filesystem location; the enclosing object key or array item is then removed.
_DROP = object()

#: A leading absolute-path introducer: a Windows drive ("C:\" / "C:/"), a UNC
#: prefix ("\\") or a POSIX root ("/"). The drive alternative requires a single
#: letter so a URL scheme (e.g. "https:") is never mistaken for a path.
_ABS_LEADING_PATTERN = re.compile(r"^(?:[A-Za-z]:[\\/]|\\\\|/)")

#: An absolute Windows drive or UNC path embedded in a larger string. The
#: negative lookbehind keeps it from matching inside a URL scheme ("https://").
#: The character class deliberately stops at prose/CSV/markup punctuation
#: (quotes, brackets, comma, semicolon, angle brackets, pipe) so surrounding text
#: is never swallowed into the candidate path.
_ABS_EMBEDDED_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/][^\r\n\"'`()\[\],;<>|]*"
    r"|\\\\[^\r\n\"'`()\[\],;<>|]*"
)


def _is_absolute_path_text(text: str) -> bool:
    """True when ``text`` is a single absolute filesystem path token."""
    return bool(_ABS_LEADING_PATTERN.match(text))


def _to_ml_relative_path(text: str, ml_root_resolved: Path) -> str | None:
    """Return the ML-root-relative POSIX path when ``text`` resolves inside the root.

    Returns ``None`` when the value is not an absolute path, cannot be resolved,
    or lies outside the project ML data root. In those cases the caller must omit
    the value rather than expose or fabricate a filesystem location.
    """
    try:
        candidate = Path(text)
        if not candidate.is_absolute():
            return None
        resolved = candidate.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    try:
        relative = resolved.relative_to(ml_root_resolved)
    except ValueError:
        return None
    return relative.as_posix() or None


def _mask_embedded_absolute_paths(value: str, ml_root_resolved: Path) -> str:
    """Replace absolute paths embedded in free text, preserving surrounding prose.

    Each candidate is shortened from the end until it names an artifact that both
    lies inside the ML data root and exists on disk, so trailing prose is never
    absorbed into a fabricated path. A candidate that cannot be verified inside the
    root is removed rather than exposed.
    """

    def _replace(match: "re.Match[str]") -> str:
        token = match.group(0)
        trimmed = token.rstrip()
        tail = token[len(trimmed):]
        for end in range(len(trimmed), 0, -1):
            candidate = trimmed[:end].rstrip()
            if not candidate:
                break
            relative = _to_ml_relative_path(candidate, ml_root_resolved)
            if relative is not None and (ml_root_resolved / relative).is_file():
                return relative + trimmed[end:] + tail
        return ""

    return _ABS_EMBEDDED_PATTERN.sub(_replace, value)


def _sanitize_public_string(value: str, ml_root_resolved: Path) -> Any:
    """Return ``value`` with absolute filesystem locations removed.

    A whole-value absolute path is converted to an ML-root-relative POSIX path
    when it verifiably lies inside the ML data root, and otherwise dropped. Any
    embedded Windows/UNC absolute path is likewise converted or removed. Plain
    text, already-relative paths and non-path strings are returned unchanged; a
    value that becomes empty after removal is dropped.
    """
    stripped = value.strip()
    if stripped and _is_absolute_path_text(stripped):
        relative = _to_ml_relative_path(stripped, ml_root_resolved)
        return relative if relative is not None else _DROP
    if _ABS_EMBEDDED_PATTERN.search(value):
        cleaned = _mask_embedded_absolute_paths(value, ml_root_resolved)
        # Collapse the whitespace a removed token left behind only for single-line
        # values; multi-line free text (e.g. the Markdown report) keeps its layout.
        if "\n" not in cleaned and "\r" not in cleaned:
            cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
            return cleaned if cleaned else _DROP
        return cleaned if cleaned.strip() else _DROP
    return value


def _sanitize_public_json(value: Any, ml_root_resolved: Path) -> Any:
    """Recursively strip absolute filesystem locations from nested JSON output.

    Dictionaries, lists and strings are walked to arbitrary depth; any key or
    array item whose value sanitizes to the drop sentinel is removed. Numbers,
    booleans and ``None`` are returned unchanged, so no scientific value, label,
    confidence state or limitation is altered.
    """
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            sanitized = _sanitize_public_json(item, ml_root_resolved)
            if sanitized is _DROP:
                continue
            cleaned[str(key)] = sanitized
        return cleaned
    if isinstance(value, list):
        out: list[Any] = []
        for item in value:
            sanitized = _sanitize_public_json(item, ml_root_resolved)
            if sanitized is _DROP:
                continue
            out.append(sanitized)
        return out
    if isinstance(value, str):
        return _sanitize_public_string(value, ml_root_resolved)
    return value


class MLAPIService:
    """Read-only API service over the Phase 8 ML artifacts."""

    def __init__(
        self,
        data_service: DataService | None = None,
        artifact_service: MLArtifactService | None = None,
    ) -> None:
        self.data = data_service or get_data_service()
        self.artifacts = artifact_service or get_ml_artifact_service()

    # -- request identifier validation --------------------------------------

    def _require_area(self, area_id: str) -> None:
        """Validate that ``area_id`` is a configured, active, ML-permitted area.

        Raises :class:`AreaNotFoundError` (unknown area -> 404),
        :class:`AreaPendingError` (pending boundary -> 409) or
        :class:`MLArtifactUnsupportedAreaError` (no permitted ML bundle -> 404).
        """
        self.data._require_active_area(area_id)
        if area_id not in ALLOWED_AREA_IDS:
            raise MLArtifactUnsupportedAreaError(
                f"Study area '{area_id}' has no permitted ML artifact bundle; "
                f"permitted areas: {sorted(ALLOWED_AREA_IDS)}."
            )

    def _require_profile(self, profile: str) -> None:
        """Strictly validate a requested profile query value (422 on failure)."""
        if profile not in ALLOWED_PROFILES:
            raise MLProfileValidationError(
                f"Profile '{profile}' is not permitted; permitted profiles: {sorted(ALLOWED_PROFILES)}."
            )

    # -- manifest / block access --------------------------------------------

    @staticmethod
    def _block(manifest: MLArtifactManifest, phase: str) -> PhaseArtifactBlock | None:
        return manifest.feasibility if phase == PROJECT_PHASE else manifest.phases.get(phase)

    def _validated_bundle(
        self, area_id: str, profile: str
    ) -> tuple[MLArtifactManifest, ArtifactValidationResult]:
        """Return a bundle only after its manifest validates (fail-closed)."""
        return self.artifacts.get_validated_bundle(area_id, profile)

    @staticmethod
    def _ref_role(manifest: MLArtifactManifest, phase: str, key: str) -> str | None:
        block = MLAPIService._block(manifest, phase)
        if block is None:
            return None
        ref = block.artifacts.get(key)
        return ref.role if ref is not None else None

    def _provenance(
        self, manifest: MLArtifactManifest, phase: str, keys: list[str]
    ) -> list[MLArtifactProvenance]:
        """Build provenance entries for the requested artifact keys of one phase."""
        block = self._block(manifest, phase)
        if block is None:
            return []
        out: list[MLArtifactProvenance] = []
        for key in keys:
            ref = block.artifacts.get(key)
            if ref is None:
                continue
            out.append(
                MLArtifactProvenance(
                    phase=phase,
                    artifact_key=key,
                    relative_path=ref.relative_path,
                    role=ref.role,
                    required=ref.required,
                    exists=ref.exists,
                    size_bytes=ref.size_bytes,
                    sha256=ref.sha256,
                    generated_at_utc=block.generated_at_utc,
                )
            )
        return out

    def _bundle_provenance(self, manifest: MLArtifactManifest) -> list[MLArtifactProvenance]:
        out: list[MLArtifactProvenance] = []
        for phase in BUNDLE_PHASES:
            block = manifest.phases.get(phase)
            if block is not None:
                out.extend(self._provenance(manifest, phase, list(block.artifacts.keys())))
        return out

    # -- artifact readers (defensive, bounded) ------------------------------

    def _read_json_ref(self, ref: ArtifactReference) -> dict[str, Any] | None:
        """Read and sanitize a JSON artifact. Required artifacts fail closed."""
        path = self.artifacts.resolve_artifact_path(ref.relative_path)
        if not path.is_file():
            if ref.required:
                raise MLArtifactError(
                    f"Required ML artifact '{ref.artifact_key}' (Phase {ref.phase}) is unavailable."
                )
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.error("Could not read ML artifact '%s': %s", ref.artifact_key, exc)
            if ref.required:
                raise MLArtifactError(
                    f"Required ML artifact '{ref.artifact_key}' (Phase {ref.phase}) could not be read."
                ) from exc
            return None
        sanitized = _sanitize_json_value(raw) if isinstance(raw, dict) else None
        if sanitized is None:
            return None
        # Recursively strip absolute filesystem locations from the nested Phase 8
        # metadata before it leaves the service; provenance (keys, phases, relative
        # paths, SHA256, sizes, timestamps) and all scientific values are preserved.
        return _sanitize_public_json(sanitized, self.artifacts.ml_root_resolved)

    def _sanitize_cell(self, value: str) -> str:
        """Sanitize one CSV cell while preserving column alignment.

        An absolute path that lies inside the ML data root becomes its relative POSIX
        form; any other absolute or embedded filesystem location is removed (empty
        cell) rather than exposed. Plain identifiers, labels and numbers are returned
        unchanged, so column order and value semantics are preserved.
        """
        result = _sanitize_public_string(value, self.artifacts.ml_root_resolved)
        return "" if result is _DROP else result

    def _read_csv_ref(self, ref: ArtifactReference) -> MLTable:
        """Stream a CSV artifact with a bounded row limit, preserving column order."""
        path = self.artifacts.resolve_artifact_path(ref.relative_path)
        if not path.is_file():
            if ref.required:
                raise MLArtifactError(
                    f"Required ML artifact '{ref.artifact_key}' (Phase {ref.phase}) is unavailable."
                )
            return MLTable()
        columns: list[str] = []
        rows: list[dict[str, Any]] = []
        truncated = False
        try:
            with path.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.DictReader(handle)
                columns = [self._sanitize_cell(str(name)) for name in (reader.fieldnames or [])]
                for index, row in enumerate(reader):
                    if index >= MAX_CSV_ROWS:
                        truncated = True
                        break
                    rows.append(
                        {
                            self._sanitize_cell(str(key)): (
                                "" if value is None else self._sanitize_cell(str(value))
                            )
                            for key, value in row.items()
                        }
                    )
        except OSError as exc:
            logger.error("Could not read ML artifact '%s': %s", ref.artifact_key, exc)
            if ref.required:
                raise MLArtifactError(
                    f"Required ML artifact '{ref.artifact_key}' (Phase {ref.phase}) could not be read."
                ) from exc
            return MLTable()
        return MLTable(columns=columns, rows=rows, row_count=len(rows), truncated=truncated)

    def _json_from_block(self, block: PhaseArtifactBlock | None, key: str) -> dict[str, Any] | None:
        if block is None:
            return None
        ref = block.artifacts.get(key)
        if ref is None:
            return None
        return self._read_json_ref(ref)

    def _csv_from_block(self, block: PhaseArtifactBlock | None, key: str) -> MLTable:
        if block is None:
            return MLTable()
        ref = block.artifacts.get(key)
        if ref is None:
            return MLTable()
        return self._read_csv_ref(ref)

    # -- project-level Phase 8.7 access (deterministic, canonical) ----------

    def _canonical_project_refs(self) -> dict[str, ArtifactReference]:
        """Deterministic project-level artifact references from the Phase 9.4 contract.

        Paths come from ``PHASE_ARTIFACT_SPECS["8.7"]`` via ``artifact_relative_path``
        (which is area/profile-independent for a project-level phase), so resolution
        never depends on manifest listing order or on which manifest is seen first.
        """
        refs: dict[str, ArtifactReference] = {}
        for key, spec in PHASE_ARTIFACT_SPECS[PROJECT_PHASE].items():
            refs[key] = ArtifactReference(
                artifact_key=key,
                phase=PROJECT_PHASE,
                relative_path=artifact_relative_path(PROJECT_PHASE, "", "", spec["suffix"]),
                role=spec.get("role"),
                required=bool(spec["required"]),
            )
        return refs

    @staticmethod
    def _project_ref_signature(
        refs: dict[str, ArtifactReference],
    ) -> tuple[tuple[str, str, str | None, bool], ...]:
        """Contract-relevant signature of an artifact-reference map (order-independent)."""
        return tuple(
            sorted(
                (key, ref.relative_path, ref.role, bool(ref.required))
                for key, ref in refs.items()
            )
        )

    def _consensus_project_refs(self) -> dict[str, ArtifactReference] | None:
        """Cross-check every available manifest's Phase 8.7 block, deterministically.

        Resolution is canonical (the Phase 9.4 contract, not a chosen manifest). Every
        available bundle is then validated: it must declare a project-level Phase 8.7
        block whose artifact references match the canonical contract exactly, and each
        referenced artifact must exist on disk with the size recorded in the manifest.
        Any disagreement or failed check raises
        :class:`MLProjectArtifactInconsistencyError` rather than silently trusting one
        arbitrarily chosen manifest. Returns the agreed references, or ``None`` when no
        manifest exists (the canonical contract still governs in that case).
        """
        canonical = self._canonical_project_refs()
        canonical_signature = self._project_ref_signature(canonical)
        summaries = self.artifacts.list_available_bundles()
        if not summaries:
            return None
        consensus: dict[str, ArtifactReference] | None = None
        for summary in summaries:
            try:
                manifest = self.artifacts.load_manifest(summary.area_id, summary.profile)
            except MLArtifactError as exc:
                raise MLProjectArtifactInconsistencyError(
                    f"Bundle '{summary.bundle_id}' manifest could not be loaded: {exc}"
                ) from exc
            block = manifest.feasibility
            if block is None:
                raise MLProjectArtifactInconsistencyError(
                    f"Bundle '{summary.bundle_id}' declares no project-level Phase 8.7 "
                    "feasibility block; the shared project-level artifacts cannot be confirmed."
                )
            if self._project_ref_signature(block.artifacts) != canonical_signature:
                raise MLProjectArtifactInconsistencyError(
                    f"Bundle '{summary.bundle_id}' Phase 8.7 artifact references disagree with "
                    "the canonical Phase 9.4 project-level contract."
                )
            for key in canonical:
                check = self.artifacts.get_artifact_metadata(manifest, PROJECT_PHASE, key)
                if check is None or not check.actual_exists:
                    raise MLProjectArtifactInconsistencyError(
                        f"Bundle '{summary.bundle_id}' Phase 8.7 artifact '{key}' is missing on disk."
                    )
                if check.size_ok is False:
                    raise MLProjectArtifactInconsistencyError(
                        f"Bundle '{summary.bundle_id}' Phase 8.7 artifact '{key}' size differs "
                        "from the manifest (stale project-level artifact)."
                    )
            consensus = dict(block.artifacts)
        return consensus

    def _read_project_json(self, key: str) -> dict[str, Any] | None:
        ref = self._canonical_project_refs().get(key)
        if ref is None:
            return None
        return self._read_json_ref(ref)

    def _read_project_text(self, key: str) -> str | None:
        ref = self._canonical_project_refs().get(key)
        if ref is None:
            return None
        path = self.artifacts.resolve_artifact_path(ref.relative_path)
        if not path.is_file():
            return None
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            logger.error("Could not read ML artifact '%s': %s", key, exc)
            return None
        # The report is free Markdown; strip any embedded absolute filesystem
        # location (converted to an ML-relative path when inside the root) so no
        # machine-specific path is exposed in prose.
        sanitized = _sanitize_public_string(text, self.artifacts.ml_root_resolved)
        return None if sanitized is _DROP else sanitized

    def _project_provenance(
        self,
        keys: list[str],
        consensus: dict[str, ArtifactReference] | None,
        generated_at: str | None,
    ) -> list[MLArtifactProvenance]:
        """Build provenance from the canonical contract, measuring presence/size on disk.

        ``sha256`` is carried only from the cross-checked consensus block (identical
        across all manifests); it is ``None`` when no manifest is available. No absolute
        filesystem path is ever exposed.
        """
        refs = self._canonical_project_refs()
        out: list[MLArtifactProvenance] = []
        for key in keys:
            ref = refs.get(key)
            if ref is None:
                continue
            try:
                path = self.artifacts.resolve_artifact_path(ref.relative_path)
                exists = path.is_file()
                size_bytes = path.stat().st_size if exists else None
            except (MLArtifactError, OSError):
                exists, size_bytes = False, None
            consensus_ref = consensus.get(key) if consensus else None
            out.append(
                MLArtifactProvenance(
                    phase=PROJECT_PHASE,
                    artifact_key=key,
                    relative_path=ref.relative_path,
                    role=ref.role,
                    required=ref.required,
                    exists=exists,
                    size_bytes=size_bytes,
                    sha256=consensus_ref.sha256 if consensus_ref is not None else None,
                    generated_at_utc=generated_at,
                )
            )
        return out

    def _area_limitations(self, area_id: str) -> tuple[list[str], list[str]]:
        """Return the recorded area-relevant and project-wide scientific limitations.

        Read verbatim from the Phase 8.7 area-readiness artifact
        (``validation_caveats.per_area[area_id]`` and ``validation_caveats.global``);
        no new limitation is inferred and no existing warning is removed.
        """
        data = self._read_project_json("area_readiness")
        if not data:
            return [], []
        caveats = data.get("validation_caveats") or {}
        per_area = caveats.get("per_area") or {}
        area_list = per_area.get(area_id)
        global_list = caveats.get("global") or []
        return (
            list(area_list) if isinstance(area_list, list) else [],
            list(global_list) if isinstance(global_list, list) else [],
        )

    # -- A. availability ----------------------------------------------------

    def _availability_profile(
        self, area_id: str, profile: str, result: ArtifactValidationResult
    ) -> MLAvailabilityProfile:
        metadata = result.bundle_metadata or {}
        available = bool(result.valid)
        manifest: MLArtifactManifest | None = None
        if available:
            # Validated already; loading yields the profile metadata fields that the
            # validation bundle_metadata does not carry (internal profile, inputs, config).
            manifest = self.artifacts.load_manifest(area_id, profile)
        pm = manifest.profile_metadata if manifest is not None else None

        artifacts = [
            MLAvailabilityArtifact(
                phase=check.phase,
                artifact_key=check.artifact_key,
                relative_path=check.relative_path,
                role=self._ref_role(manifest, check.phase, check.artifact_key) if manifest else None,
                required=check.required,
                declared_exists=check.declared_exists,
                actual_exists=check.actual_exists,
                status=check.status,
            )
            for check in result.checked_artifacts
        ]

        feature_names = metadata.get("feature_names")
        if not feature_names and pm is not None and pm.feature_names:
            feature_names = list(pm.feature_names)

        provenance = self._bundle_provenance(manifest) if manifest is not None else []

        return MLAvailabilityProfile(
            profile=profile,
            available=available,
            validation_status=result.status,
            valid=bool(result.valid),
            bundle_id=metadata.get("bundle_id") or MLArtifactService.bundle_id(area_id, profile),
            manifest_schema_version=metadata.get("manifest_schema_version"),
            manifest_generated_at_utc=metadata.get("manifest_generated_at_utc"),
            profile_internal=pm.profile_internal if pm is not None else None,
            feature_names=list(feature_names or []),
            feature_count=metadata.get("feature_count"),
            alignment_key=metadata.get("alignment_key"),
            n_clustered_origins=metadata.get("n_clustered_origins"),
            n_input_origins=pm.n_input_origins if pm is not None else None,
            stability_confidence=metadata.get("stability_confidence"),
            recommended_configuration=pm.recommended_configuration if pm is not None else None,
            phases_present=list(metadata.get("phases_present") or []),
            phase_generated_at_utc=dict(metadata.get("phase_generated_at_utc") or {}),
            phase8_7_project_status=metadata.get("phase8_7_project_status"),
            artifacts=artifacts,
            provenance=provenance,
            errors=list(result.errors),
            warnings=list(result.warnings),
        )

    def get_availability(self, area_id: str) -> MLAvailabilityResponse:
        """Return the ML artifact availability for one area (validated manifests only)."""
        self._require_area(area_id)
        profiles = [
            self._availability_profile(area_id, profile, self.artifacts.validate_bundle(area_id, profile))
            for profile in sorted(ALLOWED_PROFILES)
        ]
        limitations, global_limitations = self._area_limitations(area_id)
        return MLAvailabilityResponse(
            area_id=area_id,
            profiles=profiles,
            available_profiles=[p.profile for p in profiles if p.available],
            limitations=limitations,
            global_limitations=global_limitations,
        )

    # -- B. clustering results (Phase 8.4) ----------------------------------

    def get_clusters(self, area_id: str, profile: str) -> MLClustersResponse:
        """Return the stored Phase 8.4 exploratory cluster assignments."""
        self._require_area(area_id)
        self._require_profile(profile)
        manifest, _ = self._validated_bundle(area_id, profile)
        block = manifest.phases.get("8.4")

        assignments: list[MLClusterAssignment] = []
        if block is not None and "clusters" in block.artifacts:
            table = self._read_csv_ref(block.artifacts["clusters"])
            for row in table.rows:
                assignments.append(
                    MLClusterAssignment(
                        origin_id=str(row.get("origin_id", "")),
                        cluster_label=str(row.get("cluster_label", "")),
                        is_noise=_parse_bool(row.get("is_noise")),
                    )
                )

        size_table = self._csv_from_block(block, "cluster_size_summary")
        sizes = [
            MLClusterSizeEntry(
                cluster_label=str(row.get("cluster_label", "")),
                is_noise=_parse_bool(row.get("is_noise")),
                n_origins=_parse_int(row.get("n_origins")),
                fraction=_parse_float(row.get("fraction")),
            )
            for row in size_table.rows
        ]

        pm = manifest.profile_metadata
        return MLClustersResponse(
            area_id=area_id,
            profile=profile,
            bundle_id=manifest.bundle_id,
            profile_internal=pm.profile_internal,
            origin_id_alignment_key=pm.alignment_key or "origin_id",
            n_features=pm.feature_count,
            feature_names=list(pm.feature_names or []),
            n_clustered_origins=len(assignments),
            n_noise=sum(1 for a in assignments if a.is_noise is True),
            cluster_size_summary=sizes,
            selected_configuration=pm.recommended_configuration,
            assignments=assignments,
            provenance=self._provenance(manifest, "8.4", list(block.artifacts.keys())) if block else [],
            safeguards=list(manifest.notes),
        )

    # -- C. explainability (Phase 8.6) --------------------------------------

    def get_explainability(self, area_id: str, profile: str) -> MLExplainabilityResponse:
        """Return the stored Phase 8.6 explainability outputs verbatim."""
        self._require_area(area_id)
        self._require_profile(profile)
        manifest, _ = self._validated_bundle(area_id, profile)
        block = manifest.phases.get("8.6")

        metadata = self._json_from_block(block, "explainability_metadata") or {}
        safeguards = metadata.get("limits_and_safeguards")
        if not isinstance(safeguards, list) or not safeguards:
            safeguards = list(manifest.notes)

        return MLExplainabilityResponse(
            area_id=area_id,
            profile=profile,
            bundle_id=manifest.bundle_id,
            profile_label=metadata.get("profile_label"),
            explainability_metadata=metadata,
            cluster_interpretation_summaries=self._json_from_block(
                block, "cluster_interpretation_summaries"
            ),
            stability_aware_interpretation=self._json_from_block(
                block, "stability_aware_interpretation"
            ),
            cluster_feature_profiles=self._csv_from_block(block, "cluster_feature_profiles"),
            area_wide_feature_profile=self._csv_from_block(block, "area_wide_feature_profile"),
            feature_distinction_metrics=self._csv_from_block(block, "feature_distinction_metrics"),
            feature_distinction_ranking=self._csv_from_block(block, "feature_distinction_ranking"),
            geographic_context=self._csv_from_block(block, "geographic_context"),
            provenance=self._provenance(manifest, "8.6", list(block.artifacts.keys())) if block else [],
            safeguards=list(safeguards),
        )

    # -- D. spatial validation (Phase 8.5) ----------------------------------

    def get_validation(self, area_id: str, profile: str) -> MLValidationResponse:
        """Return the stored Phase 8.5 spatial-fold validation outputs verbatim."""
        self._require_area(area_id)
        self._require_profile(profile)
        manifest, _ = self._validated_bundle(area_id, profile)
        block = manifest.phases.get("8.5")

        metadata = self._json_from_block(block, "validation_metadata") or {}

        return MLValidationResponse(
            area_id=area_id,
            profile=profile,
            bundle_id=manifest.bundle_id,
            profile_label=metadata.get("profile_label"),
            validation_metadata=metadata,
            validation_coverage=self._json_from_block(block, "validation_coverage"),
            stability_summary=self._json_from_block(block, "stability_summary"),
            gap_comparison=self._csv_from_block(block, "gap_comparison"),
            spatial_fold_validation=self._csv_from_block(block, "spatial_fold_validation"),
            cluster_profiles=self._csv_from_block(block, "cluster_profiles"),
            cluster_sizes=self._csv_from_block(block, "cluster_sizes"),
            geographic_summary=self._csv_from_block(block, "geographic_summary"),
            provenance=self._provenance(manifest, "8.5", list(block.artifacts.keys())) if block else [],
            safeguards=list(manifest.notes),
        )

    # -- E. project-level supervised feasibility (Phase 8.7) ----------------

    def get_supervised_feasibility(self) -> MLSupervisedFeasibilityResponse:
        """Return the shared project-level Phase 8.7 assessment outputs.

        This endpoint is project-level only; the service never fabricates an
        area-specific copy. Resolution is deterministic and canonical (the Phase 9.4
        contract), and every available manifest is cross-checked first so disagreement
        fails closed rather than silently choosing one manifest. The recorded
        ``readiness_status`` is preserved verbatim (currently ``not_ready``).
        """
        consensus = self._consensus_project_refs()
        metadata = self._read_project_json("assessment_metadata")
        area_readiness = self._read_project_json("area_readiness")
        target_feasibility = self._read_project_json("target_feasibility_assessment")
        leakage = self._read_project_json("leakage_assessment")
        inventory = self._read_project_json("external_target_inventory")

        if metadata is None and area_readiness is None and target_feasibility is None and leakage is None:
            raise MLArtifactManifestMissingError(
                "Project-level Phase 8.7 supervised-feasibility artifacts are unavailable."
            )

        project = (area_readiness or {}).get("project") or {}
        safeguards = (area_readiness or {}).get("safeguards")
        if not isinstance(safeguards, list):
            safeguards = []

        return MLSupervisedFeasibilityResponse(
            scope="project_level",
            readiness_status=project.get("status"),
            area_readiness=area_readiness or {},
            target_feasibility_assessment=target_feasibility or {},
            leakage_assessment=leakage or {},
            external_target_inventory=inventory or {},
            assessment_metadata=metadata or {},
            feasibility_report_markdown=self._read_project_text("feasibility_report"),
            provenance=self._project_provenance(
                list(PROJECT_RESPONSE_KEYS),
                consensus,
                (metadata or {}).get("generated_at_utc"),
            ),
            safeguards=list(safeguards),
        )


def get_ml_api_service() -> MLAPIService:
    """Return an MLAPIService for FastAPI dependency injection.

    The instance is cheap and holds no mutable artifact content: every artifact is
    re-read from disk per request, so no artifact content is cached indefinitely.
    """
    return MLAPIService()


# Explicit re-exports so the endpoint module and the error-handler registration in
# ``main.py`` can import every exception it needs from a single place.
__all__ = [
    "MLAPIService",
    "MLProfileValidationError",
    "MLProjectArtifactInconsistencyError",
    "get_ml_api_service",
    "AreaNotFoundError",
    "AreaPendingError",
    "MLArtifactError",
    "MLArtifactManifestMissingError",
    "MLArtifactUnsupportedAreaError",
]
