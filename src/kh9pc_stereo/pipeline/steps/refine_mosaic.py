"""Step 8: mosaic of the pair DEMs of step 7."""

from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.steps.mosaic import mosaic


def run(config: PipelineConfig) -> None:
    """Mosaic the pair DEMs of step 7 and compare all the DEMs with the reference DEM.

    :param config: pipeline configuration
    """
    mosaic(config, "refine-mosaic", "refine-stereo-dem")
