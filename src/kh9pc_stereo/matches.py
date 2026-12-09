"""ASP binary match files and their filtering."""

import struct
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import rasterio
from scipy.spatial import cKDTree

# An interest point record: x, y (float32), xi, yi (int32), orientation, scale, interest (float32),
# polarity (int8), octave, scale_lvl (uint32), descriptor size (uint64), then the descriptor (float32)
_DESCRIPTOR_SIZE_OFFSET = 37
_FIXED_SIZE = 45
# Bytes of a record holding its position; ASP changes only these when it converts mapprojected matches to raw pixels
_POSITION_SIZE = 16


def read_match_file(match_file: str | Path) -> tuple[list[bytes], list[bytes]]:
    """Read the interest point records of the left and right images of a match file, the i-th of each matching."""
    data = Path(match_file).read_bytes()
    n_left, n_right = struct.unpack_from("<QQ", data)
    records, offset = [], 16
    for _ in range(n_left + n_right):
        (descriptor_size,) = struct.unpack_from("<Q", data, offset + _DESCRIPTOR_SIZE_OFFSET)
        end = offset + _FIXED_SIZE + 4 * descriptor_size
        records.append(data[offset:end])
        offset = end
    return records[:n_left], records[n_left:]


def write_match_file(match_file: str | Path, left: Sequence[bytes], right: Sequence[bytes]) -> None:
    """Write interest point records, as read by `read_match_file`, to a match file."""
    Path(match_file).write_bytes(struct.pack("<QQ", len(left), len(right)) + b"".join(left) + b"".join(right))


def ip_positions(records: Sequence[bytes]) -> np.ndarray:
    """Pixel positions (x, y) of interest point records, as an (n, 2) array."""
    return np.array([struct.unpack_from("<ff", record) for record in records], dtype=float).reshape(-1, 2)


def filter_matches_on_ground(
    map_match_file: str | Path,
    raw_match_file: str | Path,
    left_map: str | Path,
    right_map: str | Path,
    output_file: str | Path,
    neighbours: int = 30,
    max_nmad: float = 5,
) -> dict[str, float]:
    """Remove the matches whose ground offset between two mapprojected images departs from their neighbours'.

    On images mapprojected onto a smooth DEM, a correct match has the offset of its neighbours: the smooth error of
    the cameras plus a parallax proportional to its height error. Clouds and false matches stand out. No adjusted
    camera is needed.

    :param map_match_file: path to the matches between the mapprojected images
    :param raw_match_file: path to the same matches between the raw images, which is filtered
    :param left_map: path to the mapprojected left image
    :param right_map: path to the mapprojected right image
    :param output_file: path to the filtered raw match file
    :param neighbours: number of neighbours a match is compared with
    :param max_nmad: a match is removed if its offset departs from the median of its neighbours' by more than this
        many NMAD of these departures
    :return: number of matches "n", number kept "kept" and the threshold "threshold_m" (m)
    """
    map_matches = read_match_file(map_match_file)
    raw_matches = read_match_file(raw_match_file)
    # The raw records keep the order, interest values and descriptors of the mapprojected ones: only positions differ
    for map_records, raw_records in zip(map_matches, raw_matches):
        if len(map_records) != len(raw_records) or any(
            m[_POSITION_SIZE:] != r[_POSITION_SIZE:] for m, r in zip(map_records, raw_records)
        ):
            raise ValueError(f"{raw_match_file} does not list the matches of {map_match_file} in the same order")

    ground = []
    for records, map_image in zip(map_matches, (left_map, right_map)):
        with rasterio.open(map_image) as src:
            ground.append(np.column_stack(src.transform * ip_positions(records).T))
    offset = ground[0] - ground[1]
    _, nearest = cKDTree(ground[0]).query(ground[0], neighbours + 1)
    # The first neighbour is the match itself
    departure = np.linalg.norm(offset - np.median(offset[nearest[:, 1:]], axis=1), axis=1)
    # The departure is a distance, so its scale is taken around 0 rather than around its median
    threshold = max_nmad * 1.4826 * float(np.median(departure))
    keep = departure < threshold

    write_match_file(
        output_file,
        [r for r, k in zip(raw_matches[0], keep) if k],
        [r for r, k in zip(raw_matches[1], keep) if k],
    )
    return {"n": len(keep), "kept": int(keep.sum()), "threshold_m": threshold}
