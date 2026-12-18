"""Configuration of the reference pipeline, read from a TOML file.

The defaults of the tool options are the current recipe (see docs/methods/generic_chain.md);
a configuration file only needs the inputs and what it changes.
"""

import tomllib
from functools import cached_property
from pathlib import Path

import geopandas as gpd
from pydantic import BaseModel, ConfigDict, DirectoryPath, FilePath, field_validator
from pyproj import CRS
from shapely.geometry.base import BaseGeometry

from kh9pc_stereo.pipeline.layout import OUTPUTS, Step
from kh9pc_stereo.scenes import (
    camera_letter,
    find_overlapping_pairs,
    pass_id,
    read_entity_ids,
    read_footprints,
    sort_forward_first,
    stereo_pairs,
)


class _Section(BaseModel):
    """Base of the configuration models, which reject unknown keys to catch typos."""

    model_config = ConfigDict(extra="forbid", use_attribute_docstrings=True)


class GcpSettings(_Section):
    """GCPs from matching each mapprojected image to an orthoimage with gcp_gen."""

    res: float = 12
    """Pixel size at which gcp_gen matches the mapprojected images to the orthoimage (m), whatever sub_res, but
    never finer than the images. At 6 m, SIFT finds under 2 % of inliers; at 12 m, both detectors work and the GCPs,
    in pixels of the images, agree with those of sub16 within 1 px (docs/reports/2026-12-10_gcp_resolution.md)"""
    ortho_margin: float = 12000
    """Around the footprints, above the error of the initial cameras (m)"""
    sigma: float = 30
    """Ground sigma of the GCPs in bundle_adjust (m)"""
    inlier_threshold_m: float = 2400
    """Inlier threshold of the homography filter of gcp_gen, on the ground (m). It absorbs the error of the initial
    cameras, which is a ground distance; the ASP default of 200 px only suits sub16 (2400 m)"""
    gcp_gen_options: list[str] = ["--individually-normalize"]
    detectors: dict[str, list[str]] = {
        "obalog": ["--ip-per-tile", "2000", "--ip-per-image", "0"],
        "sift": ["--ip-detect-method", "1", "--ip-per-tile", "1000", "--ip-per-image", "0"],
    }
    """One gcp_gen run per detector, whose GCPs are merged"""


class BundleAdjustSettings(_Section):
    """Joint adjustment of all the cameras of the strip."""

    match_min_overlap: float = 20
    """Image pairs overlapping by more than this percentage of their first image are matched"""
    match_options: list[str] = ["--ip-per-image", "100000", "--ip-inlier-factor", "1000"]
    """Matching runs on its own so that the matches can be filtered on the ground before the adjustment"""
    options: list[str] = [
        "--solve-intrinsics",
        "--intrinsics-to-float", "other_intrinsics",
        "--intrinsics-to-share", "none",
        "--heights-from-dem-uncertainty", "150",
        "--remove-outliers-params", "75 3 1000 1000",
        "--num-iterations", "250",
        "--gcp-robust-threshold", "3",
    ]


class StereoSettings(_Section):
    """Stereo on each pair and DEM gridding."""

    parallel_stereo_options: list[str] = [
        "--alignment-method", "none",
        "--stereo-algorithm", "asp_mgm",
        "--subpixel-mode", "9",
        # The dense matches are what the refine step turns into GCPs
        "--num-matches-from-disparity", "40000",
        "--edge-buffer-size", "0",
    ]
    point2dem_options: list[str] = ["--errorimage"]


class RefineSettings(_Section):
    """Camera refinement with dense GCPs from the distortion of each pair DEM against the reference DEM."""

    correlator_options: list[str] = [
        "--alignment-method", "none",
        "--stereo-algorithm", "asp_mgm",
        "--subpixel-mode", "9",
        "--ip-per-tile", "500",
    ]
    dem2gcp_options: list[str] = ["--max-pairwise-matches", "50000", "--max-num-gcp", "20000"]
    gcp_sigma: float = 50
    """Ground sigma of the dense GCPs (m)"""
    bundle_adjust_options: list[str] = [
        "--solve-intrinsics",
        "--intrinsics-to-float", "all",
        "--intrinsics-to-share", "none",
        "--max-pairwise-matches", "10000",
        "--heights-from-dem-uncertainty", "150",
        "--remove-outliers-params", "75 3 100 100",
        "--num-iterations", "100",
    ]


class PipelineConfig(_Section):
    """Inputs, settings and output directory of one run of the pipeline, on one strip."""

    output_dir: Path
    images_dir: DirectoryPath
    scenes_metadata_file: FilePath
    entity_id_file: FilePath | None = None
    """Text file with the entity ids of the scenes of one pass, one per line (see scenes.find_strips); all the
    images of `images_dir` if not given"""
    ref_dem_file: FilePath
    unstable_mask_file: FilePath
    ortho_file: Path
    """Recent orthoimage for the GCPs, in any CRS, of which the first band is used. Not checked on reading, so that
    a strip configuration can name one still to be created; step 0 checks that it covers the footprints"""
    asp_bin_dir: DirectoryPath | None = None
    """Directory of the ASP binaries; those on the PATH if not given"""
    threads: int = 0
    """Threads of each ASP tool, set by the --threads option of the command line; 0 for every core of the machine"""

    sub_res: int = 16
    pair_min_overlap: float = 40
    """Forward/aft pairs overlapping by more than this percentage of the forward image are processed in stereo"""
    ref_margin: float = 5000
    """Margin of the reference DEMs around the footprints (m)"""
    seed_sigma: float = 10
    """Blur of the seed DEM (pixels)"""
    dem_res_factor: int = 4
    """Resolution of the reference and output DEMs, in multiples of the image ground sample distance"""

    gcp: GcpSettings = GcpSettings()
    bundle_adjust: BundleAdjustSettings = BundleAdjustSettings()
    stereo: StereoSettings = StereoSettings()
    refine: RefineSettings = RefineSettings()

    overwrite: bool = False

    @classmethod
    def from_toml(cls, config_file: str | Path) -> "PipelineConfig":
        """Read a configuration from a TOML file."""
        with open(config_file, "rb") as file:
            return cls.model_validate(tomllib.load(file))

    @field_validator(
        "output_dir", "images_dir", "scenes_metadata_file", "ref_dem_file", "unstable_mask_file", "ortho_file",
        "asp_bin_dir", mode="before",
    )
    @classmethod
    def _not_empty(cls, path):
        """Reject empty paths, which would otherwise mean the current directory."""
        if path == "":
            raise ValueError("path left empty")
        return path

    @property
    def gsd(self) -> float:
        """Ground sample distance of the downsampled images (m)."""
        # About 0.75 m at full resolution, per the ASP KH-9 example
        return 0.75 * self.sub_res

    @property
    def gcp_res(self) -> float:
        """Pixel size of the GCP matching and of the orthoimage (m)."""
        return max(self.gcp.res, self.gsd)

    @property
    def dem_res(self) -> float:
        """Resolution of the reference and output DEMs (m)."""
        return self.dem_res_factor * self.gsd

    @cached_property
    def entity_ids(self) -> list[str]:
        """Scenes of the strip, forward ones first, read lazily so that a project can leave them unset."""
        if self.entity_id_file is None:
            entity_ids = [image.stem for image in self.images_dir.glob("*.tif")]
        else:
            entity_ids = read_entity_ids(self.entity_id_file)
        if len(passes := {pass_id(e) for e in entity_ids}) > 1:
            raise ValueError(f"one strip per configuration, but the images come from {', '.join(sorted(passes))}")
        # ASP names the match file of an image pair after the order of the images it was given
        return sort_forward_first(entity_ids)

    @cached_property
    def footprints(self) -> gpd.GeoDataFrame:
        """Footprints of the images, indexed by entity id."""
        return read_footprints(self.scenes_metadata_file, self.entity_ids)

    @cached_property
    def crs(self) -> CRS:
        """Projection of all the outputs: the UTM zone of the footprints."""
        return self.footprints.estimate_utm_crs()

    @cached_property
    def ortho_bounds(self) -> tuple[float, float, float, float]:
        """Extent of the orthoimage, in `crs`: the footprints plus the GCP ortho margin."""
        return tuple(self.footprints.to_crs(self.crs).buffer(self.gcp.ortho_margin).total_bounds)

    @cached_property
    def pairs(self) -> gpd.GeoDataFrame:
        """All the overlapping image pairs, sorted by pair id and indexed by it, from the footprints."""
        return find_overlapping_pairs(self.footprints)

    @cached_property
    def pair_images(self) -> dict[str, tuple[str, str]]:
        """The (forward, aft) entity ids of each stereo pair, by pair id: forward/aft pairs over `pair_min_overlap`.

        Their order, by pair id, gives the indices accepted by --pair.
        """
        stereo = stereo_pairs(self.pairs, self.pair_min_overlap)
        return dict(zip(stereo.index, zip(stereo["left"], stereo["right"])))

    @cached_property
    def stereo_area(self) -> BaseGeometry:
        """Area seen by both forward and aft images, in `crs`."""
        footprints = self.footprints.to_crs(self.crs)
        letters = footprints.index.map(camera_letter)
        return footprints[letters == "F"].union_all().intersection(footprints[letters == "A"].union_all())

    def path(self, step: Step, name: str, **wildcards: str) -> Path:
        """Resolve one output path of a step.

        :param step: step producing the output
        :param name: name of the output in `OUTPUTS`
        :param wildcards: values of the wildcards of the template, such as `entity_id` or `pair_id`
        :return: the resolved path
        """
        return self.output_dir / OUTPUTS[step][name].format(**wildcards)
