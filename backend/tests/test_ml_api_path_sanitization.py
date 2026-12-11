"""Focused tests for public-response filesystem-path sanitization.

These exercise the pure sanitization helpers used by the Phase 9.5.1 ML API
service. They assert that no absolute (Windows or POSIX) filesystem location ever
survives sanitization, that in-root paths become ML-relative POSIX paths, that
out-of-root paths are omitted, and that useful provenance and unavailable
software versions are preserved.
"""

import sys
from pathlib import Path

import pytest

from app.services.ml_api_service import (
    _sanitize_public_json,
    _sanitize_public_string,
)


def _ml_root(tmp_path: Path) -> Path:
    """Return a resolved, existing ML data root under the pytest tmp dir."""
    root = tmp_path / "data" / "processed" / "ml"
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def test_whole_value_path_inside_root_becomes_relative(tmp_path: Path) -> None:
    root = _ml_root(tmp_path)
    absolute = root / "clusters" / "obour_city" / "obour_city_clusters.csv"
    assert _sanitize_public_json({"p": str(absolute)}, root) == {
        "p": "clusters/obour_city/obour_city_clusters.csv"
    }


def test_whole_value_path_outside_root_is_dropped(tmp_path: Path) -> None:
    root = _ml_root(tmp_path)
    outside = tmp_path / "elsewhere" / "secret.csv"
    assert _sanitize_public_json({"p": str(outside)}, root) == {}


def test_nested_objects_and_arrays_are_sanitized_recursively(tmp_path: Path) -> None:
    root = _ml_root(tmp_path)
    inside = root / "validation" / "coverage.json"
    payload = {
        "reference": {"source_paths": {"clusters": str(inside)}},
        "inputs": {"list": [str(inside), "plain-label"]},
        "kept_number": 217,
        "kept_bool": True,
    }
    result = _sanitize_public_json(payload, root)
    assert result["reference"]["source_paths"]["clusters"] == "validation/coverage.json"
    assert result["inputs"]["list"] == ["validation/coverage.json", "plain-label"]
    assert result["kept_number"] == 217
    assert result["kept_bool"] is True


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Embedded Windows drive paths are only resolved on Windows.",
)
def test_embedded_windows_path_in_prose_is_converted_and_prose_kept(
    tmp_path: Path,
) -> None:
    root = _ml_root(tmp_path)
    target = root / "clusters" / "a.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("origin_id\n", encoding="utf-8")
    text = f"source: {target} (read-only)"
    assert _sanitize_public_string(text, root) == "source: clusters/a.csv (read-only)"


def test_embedded_out_of_root_path_is_removed(tmp_path: Path) -> None:
    root = _ml_root(tmp_path)
    text = "see C:\\Users\\someone\\secret.csv here"
    result = _sanitize_public_string(text, root)
    assert "C:" not in result
    assert "secret.csv" not in result


def test_url_scheme_is_never_treated_as_a_path(tmp_path: Path) -> None:
    root = _ml_root(tmp_path)
    url = "https://example.com/data.csv"
    assert _sanitize_public_string(url, root) == url


def test_unavailable_software_version_is_preserved(tmp_path: Path) -> None:
    root = _ml_root(tmp_path)
    payload = {
        "reproducibility": {
            "software_versions": {
                "python": "3.13.5",
                "scikit-learn": "unavailable",
            }
        }
    }
    assert _sanitize_public_json(payload, root) == payload
