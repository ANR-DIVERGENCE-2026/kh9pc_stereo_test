"""KH-9 PC scene identifiers, footprints and the pairs they form."""

from collections.abc import Sequence
from pathlib import Path

import geopandas as gpd
import pandas as pd


def strip_letter(entity_id: str) -> str:
    """Strip letter of a scene: "F" for the forward camera, "A" for the aft one."""
    # It sits just before the 3-digit frame number, e.g. D3C1216-200533F014
    return entity_id[-4]


def pair_id(first_id: str, second_id: str) -> str:
    """Identifier of a pair: the first id, then the second one without the mission prefix they share."""
    return f"{first_id}_{second_id.removeprefix(first_id[:-4])}"


def read_footprints(metadata_file: str | Path, entity_ids: Sequence[str]) -> gpd.GeoDataFrame:
    """Read the footprints of some scenes.

    :param metadata_file: path to the vector file of the scene footprints, with an "entity_id" column
    :param entity_ids: ids of the scenes to keep
    :return: their footprints, indexed by entity id, in the order of `entity_ids`
    """
    return gpd.read_file(metadata_file).set_index("entity_id").loc[list(entity_ids)]


def find_overlapping_pairs(footprints: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Find all the scene pairs whose footprints intersect, whatever their strip.

    :param footprints: scene footprints, indexed by entity id; the "left" scene of a pair comes first in this order,
        so forward first when the forward scenes are
    :return: one row per pair, indexed by pair id, with "left", "right", "overlap_percent" (in percent of the area
        of the left scene) and their intersection as geometry, in UTM
    """
    geoms = footprints.geometry.to_crs(footprints.estimate_utm_crs())
    i, j = geoms.sindex.query(geoms, predicate="intersects")
    i, j = i[i < j], j[i < j]
    intersection = geoms.iloc[i].intersection(geoms.iloc[j], align=False).values
    return gpd.GeoDataFrame(
        {
            "left": geoms.index[i],
            "right": geoms.index[j],
            "overlap_percent": 100 * intersection.area / geoms.iloc[i].area.values,
        },
        index=pd.Index([pair_id(left, right) for left, right in zip(geoms.index[i], geoms.index[j])], name="pair_id"),
        geometry=intersection,
        crs=geoms.crs,
    ).sort_index()
