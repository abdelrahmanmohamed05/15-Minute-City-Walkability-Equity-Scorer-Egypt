"""Strict, read-only OGC GeoPackage Binary & WKB parser producing GeoJSON geometries."""

from __future__ import annotations

import math
import struct
from typing import Any


class MalformedGeometryError(ValueError):
    """Raised when a GeoPackage binary header or WKB payload is malformed."""


class UnsupportedGeometryError(ValueError):
    """Raised when a GeoPackage geometry uses an unsupported WKB type or envelope."""


_ENVELOPE_SIZES = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}


def _read_coords(
    buf: bytes,
    offset: int,
    endian: str,
    count: int,
    has_z: bool,
    has_m: bool,
) -> tuple[list[list[float]], int]:
    dims = 2 + int(has_z) + int(has_m)
    byte_len = count * dims * 8
    if offset + byte_len > len(buf):
        raise MalformedGeometryError("Truncated WKB coordinate sequence.")
    coords: list[list[float]] = []
    fmt = f"{endian}{dims}d"
    step = dims * 8
    for _ in range(count):
        vals = struct.unpack_from(fmt, buf, offset)
        offset += step
        x, y = vals[0], vals[1]
        if not (math.isfinite(x) and math.isfinite(y)):
            raise MalformedGeometryError("Non-finite coordinate in WKB geometry.")
        if has_z:
            z = vals[2]
            if not math.isfinite(z):
                raise MalformedGeometryError("Non-finite Z coordinate in WKB geometry.")
            coords.append([round(x, 7), round(y, 7), round(z, 4)])
        else:
            coords.append([round(x, 7), round(y, 7)])
    return coords, offset


def _parse_wkb(buf: bytes, offset: int = 0) -> tuple[dict[str, Any] | None, int]:
    if offset + 5 > len(buf):
        raise MalformedGeometryError("Truncated WKB header.")
    byte_order = buf[offset]
    if byte_order == 1:
        endian = "<"
    elif byte_order == 0:
        endian = ">"
    else:
        raise MalformedGeometryError(f"Invalid WKB byte order flag: {byte_order}.")
    offset += 1

    raw_type = struct.unpack_from(f"{endian}I", buf, offset)[0]
    offset += 4

    # Handle PostGIS/EWKB flags as well as ISO/OGC 1000-offset dimension codes
    ewkb_z = bool(raw_type & 0x80000000)
    ewkb_m = bool(raw_type & 0x40000000)
    ewkb_srid = bool(raw_type & 0x20000000)
    if ewkb_srid:
        if offset + 4 > len(buf):
            raise MalformedGeometryError("Truncated EWKB SRID.")
        offset += 4

    clean_type = raw_type & 0x0FFFFFFF
    dim_code = clean_type // 1000
    base_type = clean_type % 1000
    if dim_code not in (0, 1, 2, 3):
        raise UnsupportedGeometryError(f"Unsupported WKB dimension code: {dim_code}.")

    has_z = ewkb_z or dim_code in (1, 3)
    has_m = ewkb_m or dim_code in (2, 3)

    if base_type == 1:  # Point
        dims = 2 + int(has_z) + int(has_m)
        step = dims * 8
        if offset + step > len(buf):
            raise MalformedGeometryError("Truncated WKB Point.")
        vals = struct.unpack_from(f"{endian}{dims}d", buf, offset)
        offset += step
        # WKB represents an empty Point with NaN coordinates
        if math.isnan(vals[0]) and math.isnan(vals[1]):
            return None, offset
        if not (math.isfinite(vals[0]) and math.isfinite(vals[1])):
            raise MalformedGeometryError("Non-finite WKB Point coordinate.")
        if has_z:
            if not math.isfinite(vals[2]):
                raise MalformedGeometryError("Non-finite WKB Point Z coordinate.")
            coord = [round(vals[0], 7), round(vals[1], 7), round(vals[2], 4)]
        else:
            coord = [round(vals[0], 7), round(vals[1], 7)]
        return {"type": "Point", "coordinates": coord}, offset

    if base_type == 2:  # LineString
        if offset + 4 > len(buf):
            raise MalformedGeometryError("Truncated WKB LineString count.")
        n_pts = struct.unpack_from(f"{endian}I", buf, offset)[0]
        offset += 4
        coords, offset = _read_coords(buf, offset, endian, n_pts, has_z, has_m)
        if not coords:
            return None, offset
        return {"type": "LineString", "coordinates": coords}, offset

    if base_type == 3:  # Polygon
        if offset + 4 > len(buf):
            raise MalformedGeometryError("Truncated WKB Polygon ring count.")
        n_rings = struct.unpack_from(f"{endian}I", buf, offset)[0]
        offset += 4
        rings: list[list[list[float]]] = []
        for _ in range(n_rings):
            if offset + 4 > len(buf):
                raise MalformedGeometryError("Truncated WKB Polygon ring length.")
            n_pts = struct.unpack_from(f"{endian}I", buf, offset)[0]
            offset += 4
            ring, offset = _read_coords(buf, offset, endian, n_pts, has_z, has_m)
            rings.append(ring)
        if not rings:
            return None, offset
        return {"type": "Polygon", "coordinates": rings}, offset

    if base_type in (4, 5, 6):  # MultiPoint, MultiLineString, MultiPolygon
        type_names = {4: "MultiPoint", 5: "MultiLineString", 6: "MultiPolygon"}
        expected_child = {4: "Point", 5: "LineString", 6: "Polygon"}[base_type]
        if offset + 4 > len(buf):
            raise MalformedGeometryError(f"Truncated WKB {type_names[base_type]} count.")
        n_geoms = struct.unpack_from(f"{endian}I", buf, offset)[0]
        offset += 4
        parts: list[Any] = []
        for _ in range(n_geoms):
            child, offset = _parse_wkb(buf, offset)
            if child is not None:
                if child["type"] != expected_child:
                    raise MalformedGeometryError(
                        f"Expected {expected_child} inside {type_names[base_type]}, got {child['type']}."
                    )
                parts.append(child["coordinates"])
        if not parts:
            return None, offset
        return {"type": type_names[base_type], "coordinates": parts}, offset

    if base_type == 7:  # GeometryCollection
        if offset + 4 > len(buf):
            raise MalformedGeometryError("Truncated WKB GeometryCollection count.")
        n_geoms = struct.unpack_from(f"{endian}I", buf, offset)[0]
        offset += 4
        geoms: list[dict[str, Any]] = []
        for _ in range(n_geoms):
            child, offset = _parse_wkb(buf, offset)
            if child is not None:
                geoms.append(child)
        if not geoms:
            return None, offset
        return {"type": "GeometryCollection", "geometries": geoms}, offset

    raise UnsupportedGeometryError(f"Unsupported WKB geometry type code: {raw_type}.")


def decode_gpkg_geometry(blob: bytes | None) -> dict[str, Any] | None:
    """Decode an OGC GeoPackage Binary (GP) geometry blob into a GeoJSON geometry dict.

    Returns ``None`` for SQL NULL or explicitly empty GeoPackage geometries.
    Raises ``MalformedGeometryError`` or ``UnsupportedGeometryError`` on invalid payloads.
    """
    if blob is None:
        return None
    if len(blob) < 8 or blob[:2] != b"GP":
        raise MalformedGeometryError("Invalid GeoPackage binary magic header.")

    flags = blob[3]
    is_empty = bool((flags >> 4) & 0x01)
    env_ind = (flags >> 1) & 0x07
    if env_ind not in _ENVELOPE_SIZES:
        raise UnsupportedGeometryError(f"Unsupported GeoPackage envelope indicator: {env_ind}.")

    header_len = 8 + _ENVELOPE_SIZES[env_ind]
    if is_empty:
        return None
    if len(blob) <= header_len:
        raise MalformedGeometryError("GeoPackage binary payload truncated before WKB body.")

    geom, end_offset = _parse_wkb(blob, header_len)
    if end_offset != len(blob):
        raise MalformedGeometryError("Trailing bytes after WKB geometry payload.")
    return geom
