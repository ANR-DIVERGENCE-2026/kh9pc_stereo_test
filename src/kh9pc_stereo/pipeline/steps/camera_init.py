"""Step 1: initial cameras from the image corners."""

from kh9pc_stereo.camera import cam_gen, write_sample_tsai
from kh9pc_stereo.files import atomic_output, skip_existing
from kh9pc_stereo.pipeline.config import PipelineConfig
from kh9pc_stereo.plotting import orthos_figure, save_figure
from kh9pc_stereo.scenes import camera_letter
from kh9pc_stereo.stereo import mapproject


def run(config: PipelineConfig) -> None:
    """Fit an initial OpticalBar camera to each image from its corners, and mapproject the image with it.

    :param config: pipeline configuration
    """
    overwrite, bin_dir, threads = config.overwrite, config.asp_bin_dir, config.threads
    seed_dem = config.path("init", "seed_ref_dem")
    sample_tsai = config.path("camera-init", "sample_tsai")

    if not skip_existing(sample_tsai, overwrite):
        with atomic_output(sample_tsai) as tmp:
            write_sample_tsai(tmp, config.sub_res)

    for entity_id in config.entity_ids:
        image = config.path("init", "image", entity_id=entity_id)
        camera = config.path("camera-init", "camera", entity_id=entity_id)
        map_image = config.path("camera-init", "map_image", entity_id=entity_id)

        if not skip_existing(camera, overwrite):
            with atomic_output(camera) as tmp:
                cam_gen(image, sample_tsai, seed_dem, tmp, bin_dir, threads)

        # The blurred DEM attenuates the misalignment of the initial cameras
        if not skip_existing(map_image, overwrite):
            with atomic_output(map_image) as tmp:
                mapproject(image, camera, seed_dem, config.gsd, tmp, bin_dir, threads)

    for camera, name in [("F", "Forward"), ("A", "Aft")]:
        camera_plot = config.path("camera-init", "camera_plot", camera=camera)
        if not skip_existing(camera_plot, overwrite):
            map_images = [
                config.path("camera-init", "map_image", entity_id=e)
                for e in config.entity_ids
                if camera_letter(e) == camera
            ]
            title = f"{name} camera orthoimages (initial cameras, sub{config.sub_res})"
            with atomic_output(camera_plot) as tmp:
                save_figure(orthos_figure(map_images, title, alpha=1), tmp)
