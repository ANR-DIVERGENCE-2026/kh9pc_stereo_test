"""KH-9 PC scene identifiers, footprints, and the pairs and strips they form."""

from collections.abc import Iterable, Sequence
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

# Anatomy of an entity id, e.g. "D3C1216-200533F014":
#   [:-4] = "D3C1216-200533" -> pass (mission and operation number), shared by the scenes of one acquisition
#   [-4]  = "F"              -> camera, "F" forward or "A" aft
#   [-3:] = "014"            -> frame number


def pass_id(entity_id: str) -> str:
    """Pass of a scene, shared by the forward and aft scenes of one acquisition."""
    return entity_id[:-4]


def camera_letter(entity_id: str) -> str:
    """Camera of a scene: "F" for the forward camera, "A" for the aft one."""
    return entity_id[-4]


def sort_forward_first(entity_ids: Iterable[str]) -> list[str]:
    """Sort entity ids with the forward scenes first."""
    return sorted(entity_ids, key=lambda e: (camera_letter(e) != "F", e))


def pair_id(left_id: str, right_id: str) -> str:
    """Identifier of a pair of scenes of the same pass, e.g. "pair_D3C1216-200533_F014-A015"."""
    return f"pair_{pass_id(left_id)}_{left_id[-4:]}-{right_id[-4:]}"


def strip_id(entity_ids: Sequence[str]) -> str:
    """Identifier of a strip of one pass, by its first and last frames, e.g. "strip_D3C1216-200533_014-016"."""
    frames = [e[-3:] for e in entity_ids]
    return f"strip_{pass_id(entity_ids[0])}_{min(frames)}-{max(frames)}"


def read_entity_ids(entity_id_file: str | Path) -> list[str]:
    """Read the entity ids of a text file with one per line, ignoring blank lines and `#` comments."""
    lines = (line.strip() for line in Path(entity_id_file).read_text().splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def read_footprints(metadata_file: str | Path, entity_ids: Sequence[str] | None = None) -> gpd.GeoDataFrame:
    """Read the footprints of some scenes.

    :param metadata_file: path to the vector file of the scene footprints, with an "entity_id" column
    :param entity_ids: ids of the scenes to keep, all of them if None
    :return: their footprints, indexed by entity id, in the order of `entity_ids`
    """
    footprints = gpd.read_file(metadata_file).set_index("entity_id")
    return footprints if entity_ids is None else footprints.loc[list(entity_ids)]


def find_overlapping_pairs(footprints: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Find all the scene pairs whose footprints intersect, whatever their camera.

    :param footprints: footprints of scenes of one pass, indexed by entity id; the "left" scene of a pair comes first
        in this order, so forward first when the forward scenes are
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


def stereo_pairs(pairs: gpd.GeoDataFrame, min_overlap: float) -> gpd.GeoDataFrame:
    """Keep the forward/aft pairs of `find_overlapping_pairs` that overlap by more than `min_overlap` percent."""
    # With the forward scenes first, a forward/aft pair has the forward scene on the left
    return pairs[
        (pairs["left"].map(camera_letter) == "F")
        & (pairs["right"].map(camera_letter) == "A")
        & (pairs["overlap_percent"] > min_overlap)
    ]


def find_strips(footprints: gpd.GeoDataFrame, pair_min_overlap: float, match_min_overlap: float) -> list[list[str]]:
    """Group scenes into strips: per pass, the scenes of stereo pairs, split where their overlaps no longer link them.

    Two scenes are linked when they overlap by more than `match_min_overlap`, whatever their camera, so that a strip
    is a set of scenes one bundle adjustment can tie together. Missing scenes can thus split a pass into several
    strips. Scenes in no stereo pair are left out.

    :param footprints: scene footprints, indexed by entity id
    :param pair_min_overlap: minimum overlap of a stereo pair, in percent of the forward scene
    :param match_min_overlap: minimum overlap of two linked scenes, in percent of the first one
    :return: the entity ids of each strip, forward first
    """
    strips = []
    for _, pass_footprints in footprints.groupby(footprints.index.map(pass_id)):
        pairs = find_overlapping_pairs(pass_footprints.loc[sort_forward_first(pass_footprints.index)])
        stereo = stereo_pairs(pairs, pair_min_overlap)
        ids = sort_forward_first(set(stereo["left"]) | set(stereo["right"]))
        if not ids:
            continue
        links = pairs[pairs["left"].isin(ids) & pairs["right"].isin(ids)]
        links = links[links["overlap_percent"] > match_min_overlap]
        position = {e: i for i, e in enumerate(ids)}
        edges = (links["left"].map(position), links["right"].map(position))
        graph = coo_matrix((np.ones(len(links)), edges), shape=(len(ids), len(ids)))
        _, labels = connected_components(graph, directed=False)
        strips += [[e for e, label in zip(ids, labels) if label == strip] for strip in np.unique(labels)]
    return strips
