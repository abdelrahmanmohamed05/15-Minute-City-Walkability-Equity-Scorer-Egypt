"""Bundle builder for the Phase 9.4 ML artifact manifest layer.

This module composes a versioned :class:`~app.schemas.ml_artifacts.MLArtifactManifest`
for each available ``(area, profile)`` bundle from the Phase 8 outputs that already
exist on disk. It is deliberately constrained:

* Read-only with respect to Phase 8: no Phase 8.4/8.5/8.6/8.7 file is ever written,
  moved, re-derived, retrained or overwritten.
* No fabrication: every populated field is read from a real artifact; a field that
  is absent in the source is represented as ``None`` (or an empty collection), never
  guessed.
* Integrity from real bytes: ``size_bytes`` and ``sha256`` are computed from the
  actual file contents (streamed).
* Honest completeness: a bundle is marked ``complete`` only when every declared
  artifact (required and optional) exists; otherwise it is ``incomplete`` and the
  missing artifacts are reported explicitly.

Phase 8.7 is a project-level supervised-prediction *feasibility assessment* (no model
is trained). It is therefore modeled as a single shared ``feasibility`` block rather
than duplicated per area/profile, and it is never treated as an independent target or
as evidence of predictive validity.

The builder is intentionally *not* invoked here; it exists so that manifests can be
generated on demand later. It writes manifests only under
``data/processed/ml/manifests/``.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.schemas.ml_artifacts import (
    ArtifactReference,
    BundleBuildResult,
    ManifestCompatibility,
    MLArtifactManifest,
    PhaseArtifactBlock,
    ProfileMetadata,
)
from app.services.ml_artifact_service import (
    MANIFEST_SCHEMA_VERSION,
    MLArtifactPathError,
    MLArtifactService,
    PHASE_ARTIFACT_SPECS,
    PHASE_SCOPES,
    _sanitize_json_value,
    artifact_relative_path,
    clear_manifest_cache,
    sha256_of_file,
)

logger = logging.getLogger(__name__)

#: Human-readable safeguards attached to every generated manifest (provenance only).
_BUNDLE_SAFEGUARD_NOTES = [
    "Exploratory clustering only: Phase 8.4 cluster labels are not ground truth.",
    "Phase 8.5 stability metrics describe internal consistency, not scientific validity.",
    "Phase 8.7 is an assessment-only supervised-prediction feasibility review; no model is trained.",
    "walkability_score is never used as a target, feature or explanatory variable.",
]


class MLArtifactBuilder:
    """Build (and optionally persist) ML artifact bundle manifests from Phase 8 outputs."""

    def __init__(self, data_root: Path | None = None, ml_root: Path | None = None) -> None:
        # Reuse the read-only, path-safe service for resolution and checksums.
        self.service = MLArtifactService(data_root=data_root, ml_root=ml_root)
        self.data_root = self.service.data_root
        self.ml_root = self.service.ml_root

    # -- low-level read-only helpers ---------------------------------------

    def _read_phase_json(
        self, phase: str, area_id: str, profile: str, suffix: str
    ) -> dict[str, Any] | None:
        """Read a Phase 8 JSON metadata document, or ``None`` when it is unavailable.

        Never raises for a missing/malformed/unreadable file: an unavailable source of
        metadata must be represented explicitly as ``None`` rather than fabricated.
        """
        relative_path = artifact_relative_path(phase, area_id, profile, suffix)
        try:
            path = self.service.resolve_artifact_path(relative_path)
        except MLArtifactPathError:
            return None
        if not path.is_file():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Skipping unreadable Phase %s metadata '%s': %s", phase, relative_path, exc)
            return None
        if not isinstance(raw, dict):
            return None
        return _sanitize_json_value(raw)

    def _make_reference(self, phase: str, artifact_key: str, spec: dict[str, Any], area_id: str, profile: str) -> ArtifactReference:
        """Build an :class:`ArtifactReference` from the real file on disk."""
        relative_path = artifact_relative_path(phase, area_id, profile, spec["suffix"])
        reference = ArtifactReference(
            artifact_key=artifact_key,
            phase=phase,
            relative_path=relative_path,
            role=spec.get("role"),
            required=bool(spec["required"]),
            exists=False,
        )
        try:
            path = self.service.resolve_artifact_path(relative_path)
        except MLArtifactPathError:
            return reference
        if not path.is_file():
            return reference
        try:
            size = path.stat().st_size
            digest = sha256_of_file(path)
        except OSError as exc:
            logger.warning("Could not measure artifact '%s': %s", relative_path, exc)
            return reference
        reference.exists = True
        reference.size_bytes = size
        reference.sha256 = digest
        return reference

    def _build_phase_block(self, phase: str, area_id: str, profile: str) -> PhaseArtifactBlock:
        """Assemble one phase block: real artifact references plus available metadata."""
        specs = PHASE_ARTIFACT_SPECS[phase]
        artifacts = {
            key: self._make_reference(phase, key, spec, area_id, profile)
            for key, spec in specs.items()
        }
        config, reproducibility, generated_at, feature_names = self._phase_metadata(phase, area_id, profile)
        available = all(artifacts[key].exists for key, spec in specs.items() if spec["required"])
        return PhaseArtifactBlock(
            phase=phase,
            scope=PHASE_SCOPES[phase],
            available=available,
            artifacts=artifacts,
            config=config,
            reproducibility=reproducibility,
            generated_at_utc=generated_at,
            feature_names=feature_names,
        )

    def _build_project_feasibility_block(self) -> PhaseArtifactBlock:
        """Assemble the single, shared project-level Phase 8.7 feasibility block.

        Phase 8.7 is a project-wide supervised-prediction feasibility assessment, not an
        (area, profile) output: its artifacts live exactly once under ``phase8_7/`` and
        are referenced identically by every bundle. Building the block here (rather than
        per bundle with an area-specific path) keeps the project-level artifacts
        represented a single time instead of being falsely duplicated as separate
        area-specific outputs. No 8.7 path depends on ``area_id`` or ``profile``.
        """
        return self._build_phase_block("8.7", area_id="", profile="")

    def _phase_metadata(
        self, phase: str, area_id: str, profile: str
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None, list[str] | None]:
        """Return ``(config, reproducibility, generated_at_utc, feature_names)`` for a phase.

        Every element is read verbatim from the corresponding Phase 8 metadata document
        and is ``None`` when the document (or the specific field) is unavailable.
        """
        if phase == "8.4":
            summary = self._read_phase_json(phase, area_id, profile, "summary.json") or {}
            reproducibility = summary.get("reproducibility")
            return (
                summary.get("config"),
                reproducibility,
                (reproducibility or {}).get("generated_at_utc"),
                summary.get("feature_names"),
            )
        if phase == "8.5":
            metadata = self._read_phase_json(phase, area_id, profile, "validation_metadata.json") or {}
            reproducibility = metadata.get("reproducibility")
            return (
                metadata.get("config"),
                reproducibility,
                (reproducibility or {}).get("generated_at_utc"),
                (metadata.get("reference") or {}).get("feature_names"),
            )
        if phase == "8.6":
            metadata = self._read_phase_json(phase, area_id, profile, "explainability_metadata.json") or {}
            reproducibility = metadata.get("reproducibility")
            return (
                metadata.get("config"),
                reproducibility,
                (reproducibility or {}).get("generated_at_utc"),
                (metadata.get("reference") or {}).get("feature_names"),
            )
        # Phase 8.7 (project-level): the suffix is used verbatim.
        metadata = self._read_phase_json(phase, area_id, profile, "phase8_7_assessment_metadata.json") or {}
        reproducibility = {
            "generated_at_utc": metadata.get("generated_at_utc"),
            "software_versions": metadata.get("software_versions"),
        } if metadata else None
        return (
            metadata.get("config"),
            reproducibility,
            metadata.get("generated_at_utc"),
            None,
        )

    # -- manifest assembly --------------------------------------------------

    @staticmethod
    def _phase_artifact_paths(blocks: dict[str, PhaseArtifactBlock], feasibility: PhaseArtifactBlock) -> list[str]:
        """Ordered ML-root-relative paths the bundle is composed of (real files only)."""
        paths: list[str] = []
        for phase in ("8.4", "8.5", "8.6"):
            block = blocks.get(phase)
            if block is None:
                continue
            for ref in block.artifacts.values():
                paths.append(ref.relative_path)
        for ref in feasibility.artifacts.values():
            paths.append(ref.relative_path)
        return paths

    def build_manifest(self, area_id: str, profile: str) -> BundleBuildResult:
        """Build the :class:`MLArtifactManifest` for one ``(area, profile)`` bundle.

        Fails closed on an unsupported area/profile. Never writes anything and never
        mutates a Phase 8 output; the result reports completeness honestly.
        """
        self.service._ensure_allowed_area(area_id)
        self.service._ensure_allowed_profile(profile)

        # Metadata documents are read once, read-only. Absent documents -> {} -> None fields.
        summary = self._read_phase_json("8.4", area_id, profile, "summary.json") or {}
        preprocessing = self._read_phase_json("8.4", area_id, profile, "preprocessing.json") or {}
        validation_metadata = self._read_phase_json("8.5", area_id, profile, "validation_metadata.json") or {}
        explainability_metadata = self._read_phase_json("8.6", area_id, profile, "explainability_metadata.json") or {}
        stability_aware = self._read_phase_json("8.6", area_id, profile, "stability_aware_interpretation.json") or {}
        assessment_metadata = self._read_phase_json("8.7", area_id, profile, "phase8_7_assessment_metadata.json") or {}
        area_readiness = self._read_phase_json("8.7", area_id, profile, "phase8_7_area_readiness.json") or {}

        blocks = {phase: self._build_phase_block(phase, area_id, profile) for phase in ("8.4", "8.5", "8.6")}
        feasibility = self._build_project_feasibility_block()

        profile_metadata = ProfileMetadata(
            profile=profile,
            profile_internal=summary.get("profile"),
            feature_names=summary.get("feature_names"),
            feature_count=summary.get("n_features"),
            scaler=preprocessing.get("scaler") or (summary.get("config") or {}).get("scaler"),
            alignment_key=(explainability_metadata.get("alignment") or {}).get("alignment_key"),
            n_clustered_origins=summary.get("n_clustered_origins"),
            n_input_origins=summary.get("n_input_origins"),
            recommended_configuration=summary.get("recommended_configuration"),
            stability_confidence=(stability_aware.get("stability_aware_interpretation") or {}).get("confidence"),
            extra={
                "baseline_preserved": summary.get("baseline_preserved"),
                "origin_ids_preserved": preprocessing.get("origin_ids_preserved"),
                "exploratory_caveats": summary.get("exploratory_caveats"),
            },
        )

        compatibility = ManifestCompatibility(
            area_id=area_id,
            profile=profile,
            alignment_key=(explainability_metadata.get("alignment") or {}).get("alignment_key"),
            feature_names=summary.get("feature_names"),
            n_clustered_origins=summary.get("n_clustered_origins"),
            n_phase8_5_included_origins=((validation_metadata.get("coverage") or {}).get("cohort") or {}).get("included_in_profile"),
            n_phase8_6_labelled_origins=(explainability_metadata.get("alignment") or {}).get("n_labelled_origins"),
            phase8_4_generated_at_utc=(summary.get("reproducibility") or {}).get("generated_at_utc"),
            phase8_5_generated_at_utc=(validation_metadata.get("reproducibility") or {}).get("generated_at_utc"),
            phase8_6_generated_at_utc=(explainability_metadata.get("reproducibility") or {}).get("generated_at_utc"),
            phase8_7_generated_at_utc=assessment_metadata.get("generated_at_utc"),
            phase8_7_project_status=(area_readiness.get("project") or {}).get("status"),
        )

        missing_required: list[str] = []
        missing_optional: list[str] = []
        for phase in ("8.4", "8.5", "8.6"):
            self._collect_missing(blocks[phase], missing_required, missing_optional)
        self._collect_missing(feasibility, missing_required, missing_optional)

        bundle_status = "complete" if not missing_required and not missing_optional else "incomplete"

        notes = list(_BUNDLE_SAFEGUARD_NOTES)
        if missing_required:
            notes.append("Bundle incomplete: missing required artifacts: " + ", ".join(sorted(missing_required)) + ".")
        if missing_optional:
            notes.append("Bundle incomplete: missing optional artifacts: " + ", ".join(sorted(missing_optional)) + ".")
        if not feasibility.available:
            notes.append(
                "Project-level Phase 8.7 feasibility artifacts are incomplete; supervised-prediction "
                "feasibility context is unavailable (no model is trained regardless)."
            )

        manifest = MLArtifactManifest(
            manifest_schema_version=MANIFEST_SCHEMA_VERSION,
            bundle_id=self.service.bundle_id(area_id, profile),
            generated_at_utc=datetime.now(timezone.utc).isoformat(),
            generated_by="ml_artifact_builder",
            area_id=area_id,
            profile=profile,
            bundle_status=bundle_status,  # type: ignore[arg-type]
            profile_metadata=profile_metadata,
            phases=blocks,
            feasibility=feasibility,
            upstream_dependencies=self._phase_artifact_paths(blocks, feasibility),
            compatibility=compatibility,
            notes=notes,
        )

        return BundleBuildResult(
            bundle_id=manifest.bundle_id,
            area_id=area_id,
            profile=profile,
            bundle_status=manifest.bundle_status,
            manifest=manifest,
            missing_required=sorted(missing_required),
            missing_optional=sorted(missing_optional),
            notes=notes,
            written=False,
            manifest_relative_path=self.service.manifest_relative_path(area_id, profile),
        )

    @staticmethod
    def _collect_missing(
        block: PhaseArtifactBlock, missing_required: list[str], missing_optional: list[str]
    ) -> None:
        for key, ref in block.artifacts.items():
            if ref.exists:
                continue
            label = f"{block.phase}:{key}"
            if ref.required:
                missing_required.append(label)
            else:
                missing_optional.append(label)

    # -- discovery / persistence -------------------------------------------

    def build_all(self, *, persist: bool = False, overwrite: bool = False) -> list[BundleBuildResult]:
        """Build manifests for every declared bundle.

        A bundle is *declared* when its Phase 8.4 output directory exists. When
        ``persist`` is true the manifest is written under ``manifests/`` (only when it
        does not already exist, unless ``overwrite`` is true). Phase 8 outputs are never
        touched. This method is not executed by the Phase 9.4 task itself.
        """
        results: list[BundleBuildResult] = []
        for summary in self.service.discover_declared_bundles():
            result = self.build_manifest(summary.area_id, summary.profile)
            if persist:
                result.written = self.persist_manifest(result, overwrite=overwrite)
            results.append(result)
        return results

    def persist_manifest(self, result: BundleBuildResult, *, overwrite: bool = False) -> bool:
        """Write one built manifest under ``manifests/``. Returns True when written.

        The manifest directory is the only location ever written; existing manifests
        are left untouched unless ``overwrite`` is explicitly requested.
        """
        relative_path = self.service.manifest_relative_path(result.area_id, result.profile)
        try:
            target = self.service.resolve_artifact_path(relative_path)
        except MLArtifactPathError as exc:  # pragma: no cover - defensive
            logger.error("Refusing to write manifest outside the ML artifact root: %s", exc)
            return False
        if target.exists() and not overwrite:
            logger.info("Manifest already exists, not overwriting: %s", relative_path)
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = _sanitize_json_value(result.manifest.model_dump(mode="json"))
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        # The manifest bytes changed on disk; drop any cached copy so later loads are fresh.
        clear_manifest_cache()
        logger.info("Wrote ML artifact bundle manifest: %s", relative_path)
        return True


__all__ = ["MLArtifactBuilder"]
