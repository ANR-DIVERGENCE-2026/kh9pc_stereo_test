# KH-9 PC: resolution of the GCP matching

Test of 10 December 2026, outside the repository: script, Slurm job and outputs (`results.csv`, logs) under `/mnt/summer/USERS/DEHECQA/DIVERGENCE/tests/iceland-pc/gcp_res_test/`. Iceland strip `D3C1216-200533`, images F014 and F015, sub8 (6 m), ASP 3.8.

## 1. Summary

- **`gcp_gen` can match at a coarser resolution than the images** by averaging only the mapprojected image and the ortho. Given the sub8 raw image and a mapprojected image averaged to 12 m, it writes GCPs in sub8 pixels that agree with those of the sub16 run within 0.2 to 0.7 px (median). No second `cam_gen` and no rescaling of the pixels are needed.
- **At 12 m, both detectors work on a sub8 strip**, including SIFT on F015, where it failed at 6 m.
- **Step 2 now matches at `gcp.res` = 12 m by default**, whatever `sub_res`, and step 0 averages the ortho to that resolution. The sub8 configuration keeps both detectors again.
- **To confirm**: the next sub8 run of the pipeline, against the current sub8 run (OBALoG only, at 6 m).

## 2. Question

Step 2 matched each image to the ortho at the working resolution. At sub8, SIFT fell below 2 % of inliers and failed on F015, so the sub8 configuration kept OBALoG only; the 6 m ESRI ortho cost 1.2 GB and 42 minutes. Finer resolutions would make this worse. The GCPs only need to bring the step 3 adjustment close enough (σ 30 m): the tie points and the refine step carry the precision.

`gcp_gen` reads the camera and DEM of the mapprojected image from its tags. If it goes back to the raw image through them, the matching resolution and the image resolution are independent. Its documentation does not say so explicitly.

## 3. Protocol

For F014 and F015, each detector of the recipe (OBALoG, SIFT):

- the initial mapprojected image of the sub8 run (6 m) and the 6 m ESRI ortho, averaged to 12 m with `gdalwarp -r average` on grids aligned on multiples of 12 m (`gdalwarp` keeps the tags), then equalized;
- `gcp_gen` with the sub8 raw image, the options of step 2 and an inlier threshold of 2400 m / 12 m = 200 px;
- comparison with the GCPs of the sub16 run, their pixels rescaled to sub8 (x' = (x + 0.5) × k − 0.5, k the ratio of image sizes): GCPs of both closer than 12 m on the ground are taken as the same point. A wrong scale would give offsets of thousands of pixels: feeding the unscaled sub16 pixels to the comparison gives a median offset of 4,490 px.

## 4. Results

| Image | Detector | GCPs | x extent (of 42,780 px) | Points shared with sub16 | Median offset (px) | p90 offset (px) |
|---|---|---|---|---|---|---|
| F014 | OBALoG | 3,625 | 189 to 42,121 | 1,391 | 0.7 | 1.3 |
| F014 | SIFT | 979 | 344 to 23,761 | 486 | 0.2 | 0.8 |
| F015 | OBALoG | 3,951 | 8 to 40,084 | 1,646 | 0.7 | 1.2 |
| F015 | SIFT | 896 | 3,226 to 18,700 | 482 | 0.2 | 1.0 |

- The median offsets along x and y are all within 0.2 px of zero: no bias.
- SIFT gives fewer GCPs over a narrower part of the image, but more precise ones, as at sub16.
- The first job, with 16 GB, was killed for lack of memory during the SIFT detection on the ortho (about 300,000 points); the second peaked at 19.5 GB. Step 2 needs at least 24 GB.
- `gcp_gen` starts as many threads as the node has cores (72 here), whatever the Slurm allocation.

## 5. Decision

Implemented in step 2 of the pipeline:

- `GcpSettings.res` (12 m): the matching resolution; `PipelineConfig.gcp_res` never goes finer than the images.
- Step 0 averages the ortho to `gcp_res`; `kh9pc-esri-ortho` downloads at `gcp_res` by default, so one 12 m ortho serves every `sub_res`.
- Step 2 averages the initial mapprojected images to `gcp_res` when it differs from the ground sample distance (unchanged at sub16) and converts the inlier threshold with `gcp_res`.
