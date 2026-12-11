"""bundle_adjust and its output files."""

from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from kh9pc_stereo.asp import run


def bundle_adjust(
    image_files: Sequence[str | Path],
    camera_files: Sequence[str | Path],
    output_dir: str | Path,
    gcp_files: Sequence[str | Path] = (),
    options: Sequence[object] = (),
    bin_dir: str | Path | None = None,
    threads: int = 0,
) -> None:
    """Run bundle_adjust, writing everything under output_dir/run.

    :param image_files: paths to the images
    :param camera_files: paths to their cameras, in the same order
    :param output_dir: path to the output directory
    :param gcp_files: paths to GCP files
    :param options: other bundle_adjust options
    :param bin_dir: directory of the ASP binaries; if None, those on the PATH
    :param threads: threads of the tool; 0 for the ASP default, every core of the machine
    """
    prefix = Path(output_dir) / "run"
    args = [*image_files, *camera_files, *gcp_files, *options, "--threads", threads, "-o", prefix]
    run("bundle_adjust", args, bin_dir)


def link_matches(prefix: str | Path, matches: Mapping[tuple[str | Path, str | Path], str | Path]) -> None:
    """Symlink match files under one prefix, as bundle_adjust --match-files-prefix expects.

    :param prefix: prefix of the links, named <prefix>-<left image stem>__<right image stem>.match
    :param matches: path to the match file of each (left image, right image) pair
    """
    prefix = Path(prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    for (left, right), match in matches.items():
        link = prefix.parent / f"{prefix.name}-{Path(left).stem}__{Path(right).stem}.match"
        link.unlink(missing_ok=True)
        link.symlink_to(Path(match).resolve())


def read_residual_stats(stats_file: str | Path) -> pd.DataFrame:
    """Read a residuals_stats.txt file: mean_px, median_px and count, indexed by image file stem."""
    stats = pd.read_csv(stats_file, comment="#", names=["image", "mean_px", "median_px", "count"], skipinitialspace=True)
    stats.index = [Path(image).stem for image in stats.pop("image")]
    return stats


def read_camera_offsets(offsets_file: str | Path) -> pd.DataFrame:
    """Read a camera_offsets.txt file: horizontal_m and vertical_m camera center changes, indexed by image file stem."""
    offsets = pd.read_csv(offsets_file, comment="#", sep=r"\s+", names=["image", "horizontal_m", "vertical_m"])
    offsets.index = [Path(image).stem for image in offsets.pop("image")]
    return offsets


def read_gcp_report(report_file: str | Path) -> pd.DataFrame:
    """Read a gcp-report.csv file, one row per GCP.

    Columns: lon, lat, ground_offset_m, height_offset_m, height_offset_signed_m (move of the GCP during the
    adjustment), reproj_opt_px (reprojection error against the moved GCP) and reproj_input_px (against the input GCP).
    """
    names = [
        "lon", "lat", "ground_offset_m", "height_offset_m", "height_offset_signed_m", "reproj_opt_px", "reproj_input_px"
    ]
    return pd.read_csv(report_file, comment="#", names=names, skipinitialspace=True)


def read_pointmap(pointmap_file: str | Path) -> pd.DataFrame:
    """Read a residuals_pointmap.csv file, one row per triangulated point.

    Columns: lon, lat, height (above the datum, m), residual_px (mean), count, and kind ("GCP", "from DEM" or "tie").
    """
    rows = [line.split("#", 1) for line in open(pointmap_file) if not line.startswith("#")]
    points = pd.DataFrame(
        [values.split(",")[:5] for values, *_ in rows], columns=["lon", "lat", "height", "residual_px", "count"]
    ).astype(float)
    points["kind"] = [comment[0].strip() if comment else "tie" for _, *comment in rows]
    return points
