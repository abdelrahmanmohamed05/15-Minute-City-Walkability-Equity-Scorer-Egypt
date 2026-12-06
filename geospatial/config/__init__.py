"""Centralized configuration package for geospatial data collection and EDA."""

from geospatial.config.loader import (
    OSMTagConfig,
    StudyAreaConfig,
    get_project_root,
    load_osm_tags,
    load_study_areas,
)

__all__ = [
    "OSMTagConfig",
    "StudyAreaConfig",
    "get_project_root",
    "load_osm_tags",
    "load_study_areas",
]
