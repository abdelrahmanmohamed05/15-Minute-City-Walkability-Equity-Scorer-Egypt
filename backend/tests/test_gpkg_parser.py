"""Unit tests for the OGC GeoPackage Binary & WKB parser."""

from __future__ import annotations

import sqlite3
import struct
from pathlib import Path

import pytest

from app.services.data_loader import DatasetMissingError, _read_gpkg_as_geojson
from app.services.gpkg_parser import (
    MalformedGeometryError,
    UnsupportedGeometryError,
    decode_gpkg_geometry,
)


def _gp_header(env_ind: int = 0, empty: bool = False, srs_id: int = 4326) -> bytes:
    flags = ((1 if empty else 0) << 4) | ((env_ind & 0x07) << 1) | 0x01
    env_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env_ind]
    return b"GP" + struct.pack("<BBI", 0, flags, srs_id) + (b"\x00" * env_bytes)


def _wkb_point(x: float, y: float, endian: str = "<", z: float | None = None, m: float | None = None) -> bytes:
    bo = 1 if endian == "<" else 0
    if z is not None and m is not None:
        return struct.pack(f"{endian}BIdddd", bo, 3001, x, y, z, m)
    if z is not None:
        return struct.pack(f"{endian}BIddd", bo, 1001, x, y, z)
    if m is not None:
        return struct.pack(f"{endian}BIddd", bo, 2001, x, y, m)
    return struct.pack(f"{endian}BIdd", bo, 1, x, y)


def test_point_little_and_big_endian() -> None:
    le_blob = _gp_header() + _wkb_point(31.2357, 30.0444, endian="<")
    be_blob = _gp_header() + _wkb_point(31.2357, 30.0444, endian=">")
    assert decode_gpkg_geometry(le_blob) == {"type": "Point", "coordinates": [31.2357, 30.0444]}
    assert decode_gpkg_geometry(be_blob) == {"type": "Point", "coordinates": [31.2357, 30.0444]}


def test_supported_and_unsupported_envelope_indicators() -> None:
    for env_ind in (0, 1, 2, 3, 4):
        blob = _gp_header(env_ind=env_ind) + _wkb_point(31.2, 30.0)
        assert decode_gpkg_geometry(blob) == {"type": "Point", "coordinates": [31.2, 30.0]}

    bad_flags = (5 << 1) | 0x01
    bad_blob = b"GP" + struct.pack("<BBI", 0, bad_flags, 4326) + b"\x00" * 32
    with pytest.raises(UnsupportedGeometryError):
        decode_gpkg_geometry(bad_blob)


def test_null_and_empty_geometries() -> None:
    assert decode_gpkg_geometry(None) is None
    assert decode_gpkg_geometry(_gp_header(empty=True)) is None
    nan_pt = _gp_header() + _wkb_point(float("nan"), float("nan"))
    assert decode_gpkg_geometry(nan_pt) is None


def test_z_m_zm_dimensions() -> None:
    z_geom = decode_gpkg_geometry(_gp_header() + _wkb_point(31.1, 30.2, z=45.5))
    assert z_geom == {"type": "Point", "coordinates": [31.1, 30.2, 45.5]}

    m_geom = decode_gpkg_geometry(_gp_header() + _wkb_point(31.1, 30.2, m=12.0))
    assert m_geom == {"type": "Point", "coordinates": [31.1, 30.2]}

    zm_geom = decode_gpkg_geometry(_gp_header() + _wkb_point(31.1, 30.2, z=45.5, m=12.0))
    assert zm_geom == {"type": "Point", "coordinates": [31.1, 30.2, 45.5]}


def test_multipoint_linestring_polygon_multipolygon_and_collection() -> None:
    p1 = _wkb_point(31.0, 30.0)
    p2 = _wkb_point(31.1, 30.1)
    mp_wkb = struct.pack("<BII", 1, 4, 2) + p1 + p2
    assert decode_gpkg_geometry(_gp_header() + mp_wkb) == {
        "type": "MultiPoint",
        "coordinates": [[31.0, 30.0], [31.1, 30.1]],
    }

    ls_wkb = struct.pack("<BII", 1, 2, 2) + struct.pack("<dddd", 31.0, 30.0, 31.2, 30.2)
    assert decode_gpkg_geometry(_gp_header() + ls_wkb) == {
        "type": "LineString",
        "coordinates": [[31.0, 30.0], [31.2, 30.2]],
    }

    ring = struct.pack("<I", 4) + struct.pack("<8d", 31.0, 30.0, 31.1, 30.0, 31.1, 30.1, 31.0, 30.0)
    poly_wkb = struct.pack("<BII", 1, 3, 1) + ring
    expected_poly = [[[31.0, 30.0], [31.1, 30.0], [31.1, 30.1], [31.0, 30.0]]]
    assert decode_gpkg_geometry(_gp_header() + poly_wkb) == {
        "type": "Polygon",
        "coordinates": expected_poly,
    }

    mpoly_wkb = struct.pack("<BII", 1, 6, 1) + poly_wkb
    assert decode_gpkg_geometry(_gp_header() + mpoly_wkb) == {
        "type": "MultiPolygon",
        "coordinates": [expected_poly],
    }

    gc_wkb = struct.pack("<BII", 1, 7, 2) + p1 + ls_wkb
    assert decode_gpkg_geometry(_gp_header() + gc_wkb) == {
        "type": "GeometryCollection",
        "geometries": [
            {"type": "Point", "coordinates": [31.0, 30.0]},
            {"type": "LineString", "coordinates": [[31.0, 30.0], [31.2, 30.2]]},
        ],
    }


def test_malformed_and_unsupported_wkb() -> None:
    with pytest.raises(MalformedGeometryError):
        decode_gpkg_geometry(b"BAD")
    with pytest.raises(MalformedGeometryError):
        decode_gpkg_geometry(_gp_header() + b"\x01\x01\x00\x00")
    with pytest.raises(MalformedGeometryError):
        decode_gpkg_geometry(_gp_header() + _wkb_point(31.0, 30.0) + b"\x99")
    with pytest.raises(UnsupportedGeometryError):
        decode_gpkg_geometry(_gp_header() + struct.pack("<BI", 1, 99))


def test_read_gpkg_preserves_null_geometries_and_rejects_corrupt(tmp_path: Path) -> None:
    gpkg_path = tmp_path / "sample.gpkg"
    conn = sqlite3.connect(gpkg_path)
    conn.execute("CREATE TABLE gpkg_contents (table_name TEXT, data_type TEXT, srs_id INTEGER)")
    conn.execute("CREATE TABLE gpkg_geometry_columns (table_name TEXT, column_name TEXT)")
    conn.execute("CREATE TABLE pts (fid INTEGER PRIMARY KEY, geom BLOB, label TEXT)")
    conn.execute("INSERT INTO gpkg_contents VALUES ('pts', 'features', 4326)")
    conn.execute("INSERT INTO gpkg_geometry_columns VALUES ('pts', 'geom')")
    conn.execute("INSERT INTO pts VALUES (1, ?, 'valid')", (_gp_header() + _wkb_point(31.2, 30.1),))
    conn.execute("INSERT INTO pts VALUES (2, NULL, 'null_geom')")
    conn.execute("INSERT INTO pts VALUES (3, ?, 'empty_geom')", (_gp_header(empty=True),))
    conn.commit()
    conn.close()

    fc = _read_gpkg_as_geojson(gpkg_path)
    assert len(fc["features"]) == 3
    assert fc["features"][0]["geometry"] == {"type": "Point", "coordinates": [31.2, 30.1]}
    assert fc["features"][1]["geometry"] is None
    assert fc["features"][1]["properties"]["label"] == "null_geom"
    assert fc["features"][2]["geometry"] is None

    # Corrupt row must raise DatasetMissingError instead of silently dropping
    conn = sqlite3.connect(gpkg_path)
    conn.execute("INSERT INTO pts VALUES (4, ?, 'corrupt')", (b"NOT_GP",))
    conn.commit()
    conn.close()
    with pytest.raises(DatasetMissingError):
        _read_gpkg_as_geojson(gpkg_path)
