"""Step 7: stereo DEM of each pair again, with the refined cameras."""

from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.pipeline.steps.stereo_dem import stereo_dems


def run(config: PipelineConfig, pair_id: str | None = None) -> None:
    """Run stereo on each pair with the cameras of the refine adjustment and grid its DEM.

    :param config: pipeline configuration
    :param pair_id: the only pair to process; all the stereo pairs if None
    """
    ids = config.entity_ids
    stereo_dems(
        config,
        "refine-stereo-dem",
        [pair_id] if pair_id else config.pair_images,
        {e: config.path("refine", "camera", entity_id=e) for e in ids},
        {e: config.path("refine", "map_image", entity_id=e) for e in ids},
    )
