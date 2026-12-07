"""KH-9 PC scene identifiers, footprints and the pairs they form."""

from collections.abc import Sequence
from pathlib import Path

import geopandas as gpd
import pandas as pd


def strip_letter(entity_id: str) -> str:
    """Strip letter of a scene: "F" for the forward camera, "A" for the aft one."""
    # It sits just before the 3-digit frame number, e.g. D3C1216-200533F014
    return entity_id[-4]


def pair_id(forward_id: str, aft_id: str) -> str:
    """Identifier of a stereo pair: the forward id, then the aft id without the mission prefix they share."""
    return f"{forward_id}_{aft_id.removeprefix(forward_id[:-4])}"


def read_footprints(metadata_file: str | Path, entity_ids: Sequence[str]) -> gpd.GeoDataFrame:
    """Read the footprints of some scenes.

    :param metadata_file: path to the vector file of the scene footprints, with an "entity_id" column
    :param entity_ids: ids of the scenes to keep
    :return: their footprints, indexed by entity id, in the order of `entity_ids`
    """
    return gpd.read_file(metadata_file).set_index("entity_id").loc[list(entity_ids)]


def find_overlapping_pairs(footprints: gpd.GeoDataFrame, min_overlap: float) -> gpd.GeoDataFrame:
    """Find the scene pairs whose footprints overlap, whatever their strip.

    :param footprints: scene footprints, indexed by entity id
    :param min_overlap: minimum overlap, in percent of the area of the "left" scene
    :return: one row per pair, with "left", "right", "overlap_percent" and their intersection as geometry, in UTM
    """
    geoms = footprints.geometry.to_crs(footprints.estimate_utm_crs())
    pairs = _overlaps(geoms, geoms)
    pairs = pairs[pairs["left"] < pairs["right"]]
    return pairs[pairs["overlap_percent"] > min_overlap]


def find_stereo_pairs(footprints: gpd.GeoDataFrame, min_overlap: float) -> gpd.GeoDataFrame:
    """Find the forward/aft scene pairs that overlap enough for stereo.

    :param footprints: scene footprints, indexed by entity id
    :param min_overlap: minimum overlap, in percent of the area of the forward scene
    :return: one row per pair, indexed by pair id, with "forward", "aft", "overlap_percent" and their
        intersection as geometry, in UTM
    """
    geoms = footprints.geometry.to_crs(footprints.estimate_utm_crs())
    is_forward = geoms.index.map(strip_letter) == "F"
    pairs = _overlaps(geoms[is_forward], geoms[~is_forward]).rename(columns={"left": "forward", "right": "aft"})
    pairs.index = pd.Index([pair_id(f, a) for f, a in zip(pairs["forward"], pairs["aft"])], name="pair_id")
    return pairs[pairs["overlap_percent"] > min_overlap]


def _overlaps(left: gpd.GeoSeries, right: gpd.GeoSeries) -> gpd.GeoDataFrame:
    """Intersecting (left, right) footprints, with their overlap in percent of the left footprint area."""
    i, j = right.sindex.query(left, predicate="intersects")
    intersection = left.iloc[i].intersection(right.iloc[j], align=False).values
    return gpd.GeoDataFrame(
        {
            "left": left.index[i],
            "right": right.index[j],
            "overlap_percent": 100 * intersection.area / left.iloc[i].area.values,
        },
        geometry=intersection,
        crs=left.crs,
    )
