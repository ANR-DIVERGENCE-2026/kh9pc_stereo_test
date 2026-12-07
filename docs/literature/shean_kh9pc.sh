#! /bin/bash

cd /Volumes/SHEAN_4TB/v2/casa_grande/
srcdir='/Users/dshean/src/casagrande'
#imgdir='kh9_pc_images/1978_03_25/preprocessed_images_tps'
imgdir='kh9_pc_images/1978_03_25/preprocessed_images'

refdem='aux_dems/CG_reference_dem_large.tif'
refdem_gsd=30
#Create multidirectional hillshade of reference
#hs.sh $refdem

intrinsics='kh9_pc_images/1978_03_25/camera_model_intrinsics.csv'
extrinsics='kh9_pc_images/1978_03_25/camera_model_extrinsics.csv'
footprints='kh9_pc_images/1978_03_25/images_footprint.geojson'

f=$(tail -n 1 $intrinsics | cut -d',' -f1)
op=$(tail -n 1 $intrinsics | cut -d',' -f2)
p=$op
#--focal-length $f --pixel-pitch $p \

#Create downsampled versions, sub2, sub4, etc
#stereo_gui $imglist --create-image-pyramids-only
#Warning: Found a georeference with a positive value of the y pixel component in file: D3C1214-100097F013.tif
#Warning: read_gdal_georeference(): WARNING! Resource file D3C1214-100097F013.tif contains a non-normal georeference.
#gdal_edit.py -a_srs "" -unsetgt -unsetnodata fn.tif

#Original image GSD is approximately 0.75 m
gsd=0.75
sample_tsai="sample.tsai"
#sample_tsai_fwd="sample_fwd.tsai"
#sample_tsai_aft="sample_aft.tsai"
imglist=($(ls $imgdir/D3C*[FA][0-9][0-9][0-9].tif))
imglist_fwd=($(ls $imgdir/D3C*[F][0-9][0-9][0-9].tif))
imglist_aft=($(ls $imgdir/D3C*[A][0-9][0-9][0-9].tif))

sub=16
sub_gsd=$(echo "$gsd * $sub" | bc -l)
sample_tsai="sample_sub${sub}.tsai"
#sample_tsai_fwd="sample_fwd_sub${sub}.tsai"
#sample_tsai_aft="sample_aft_sub${sub}.tsai"
p=$(echo "$op * $sub" | bc -l)
imglist=($(ls $imgdir/D3C*[AF][0-9][0-9][0-9]_sub${sub}.tif))
#imglist_fwd=($(ls $imgdir/D3C*[F][0-9][0-9][0-9]_sub${sub}.tif))
#imglist_aft=($(ls $imgdir/D3C*[A][0-9][0-9][0-9]_sub${sub}.tif))

#img=${imglist[0]}

#for img in "${imglist_fwd[@]}" ; do
for img in "${imglist[@]}" ; do
    llv=$($srcdir/geojson_to_camgen.py $img $footprints | grep -v ^#)
    
    cam_gen --camera-type opticalbar --refine-camera --sample-file $sample_tsai_fwd \
    --reference-dem $refdem --lon-lat-values "$llv" \
    $img --gcp-file ${img%.*}.gcp -o ${img%.*}.tsai

    mapproject --tr $sub_gsd $refdem $img ${img%.*}.tsai ${img%.*}_map.tif
done

#TODO: attempt refining intrinsics per sensor: https://stereopipeline.readthedocs.io/en/latest/bundle_adjustment.html#refining-the-intrinsics-per-sensor
#ba_prefix="$imgdir/ba_noshare_20260407/ba_noshare_20260407"
#ba_prefix="$imgdir/ba_noshare_20260407/ba_noshare_20260407_nogcp"
ba_prefix="$imgdir/ba_noshare_20260407_all/ba_noshare_20260407_all"

imglist=("$imgdir/D3C1214-100097F012_sub16.tif" "$imgdir/D3C1214-100097A013_sub16.tif")

echo "$imgdir/D3C1214-100097F012_sub16.tif" > $imgdir/lists/img.txt
echo "$imgdir/D3C1214-100097A013_sub16.tif" >> $imgdir/lists/img.txt
cat $imgdir/lists/img.txt | sed 's/\.tif/\.tsai/g' > $imgdir/lists/cam.txt
cat $imgdir/lists/img.txt | sed 's/\.tif/\.gcp/g' > $imgdir/lists/cam.txt

ncpu=7

#Note this initial heights-from-dem-uncertainty is likely too high, resulting in strips with large vertical offsets
bundle_adjust ${imglist[@]} \ 
    $(echo ${imglist[@]} | sed 's/\.tif/\.tsai/g') \
    $(echo ${imglist[@]} | sed 's/\.tif/\.gcp/g') \ 
    --threads $ncpu --num-iterations 250 --inline-adjustments \
    --mapprojected-data "$(echo ${imglist[@]} | sed 's/\.tif/\_map.tif/g') $refdem" \
    --heights-from-dem $refdem --heights-from-dem-uncertainty 10000 \ 
    --ip-per-image 100000 --ip-inlier-factor 1000 \
    --remove-outliers-params '75 3 1000 1000' \ 
    --solve-intrinsics --intrinsics-to-float other_intrinsics --intrinsics-to-share none \ 
    -o $ba_prefix

#Review clean matches
#stereo_gui ${imglist[@]} ${ba_prefix}*clean.match

for img in "${imglist[@]}" ; do
    #mapproject --tr $sub_gsd $refdem $img --bundle-adjust-prefix $ba_prefix ${img%.*}_map_ba.tif
    #For inline camera models
    mapproject --tr $sub_gsd $refdem $img ${ba_prefix}-$(basename ${img%.*}).tsai ${ba_prefix}-$(basename ${img%.*})_map_ba_gcp.tif
done

#imglist_ba_map=$(echo ${imglist[@]} | sed 's/\.tif/\._map_ba_gcp.tif/g')

#parallel_stereo $imgdir/D3C1214-100097F012_sub16_map_ba_gcp.tif $imgdir/D3C1214-100097A013_sub16_map_ba_gcp.tif ${ba_prefix}-D3C1214-100097F012_sub16.tsai ${ba_prefix}-D3C1214-100097A013_sub16.tsai --stereo-algorithm asp_mgm stereo_test_map_ba_gcp $refdem

stereo_opt=" --alignment-method none --stereo-algorithm asp_mgm --subpixel-mode 9"
stereo_opt+=" --num-matches-from-disparity 40000"
stereo_opt+=" --edge-buffer-size 0"

#This will not do the overlapping stereo for each camera (ie A013 A014, conv of 4°)
for i in ${imglist_fwd[@]} ; do
    for j in ${imglist_aft[@]} ; do
        img1=${ba_prefix}-$(basename ${i%.*})_map_ba_gcp.tif
        img2=${ba_prefix}-$(basename ${j%.*})_map_ba_gcp.tif
        cam1=${ba_prefix}-$(basename ${i%.*}).tsai
        cam2=${ba_prefix}-$(basename ${j%.*}).tsai
		#Initial run only had one underscore
        #stereo_prefix=${ba_prefix}_stereo/$(basename ${i%.*})_$(basename ${j%.*})/$(basename ${i%.*})_$(basename ${j%.*})
        stereo_prefix=${ba_prefix}_stereo/$(basename ${i%.*})__$(basename ${j%.*})/$(basename ${i%.*})__$(basename ${j%.*})
        mkdir -p -v $stereo_prefix
        log=${stereo_prefix}.log
        parallel_stereo $img1 $img2 $cam1 $cam2 $stereo_opt $stereo_prefix $refdem | tee $log
        point2dem --tr $refdem_gsd ${stereo_prefix}-PC.tif
		
		#Should run the corr mode and dem2gcp for each strip here
    done
done

#for i in */*PC.tif; do point2dem --tr $refdem_gsd $i; done
hs.sh ${ba_prefix}_stereo/*/*DEM.tif

dem_mosaic ${ba_prefix}_stereo/*/*DEM.tif -o ${ba_prefix}_stereo/dem_mos.tif
dem_mosaic ${ba_prefix}_stereo/*/*hs.tif -o ${ba_prefix}_stereo/hs_mos.tif
#warptool.py -te ${ba_prefix}_stereo/hs_mos.tif $refdem

corr_opt=" --alignment-method none --stereo-algorithm asp_mgm --subpixel-mode 9"

#Create corr map for hs mosaic
parallel_stereo --correlator-mode $corr_opt --ip-per-tile 500 \
${ba_prefix}_stereo/hs_mos.tif ${refdem%.*}_hs_warp.tif \
${ba_prefix}_stereo/hs_warp/hs_warp

#Should run for each hs.sh individually
for i in ${ba_prefix}_stereo/*/*DEM_hs.tif ; do
	parallel_stereo --correlator-mode $corr_opt --ip-per-tile 500 \
	$i ${refdem%.*}_hs.tif ${i%.*}_corr/$(basename ${i%.*})_corr
done

#dem=${ba_prefix}_stereo/dem_mos.tif
#refdem_crop=${refdem%.*}_warp.tif
#i=kh9_pc_images/1978_03_25/preprocessed_images/D3C1214-100097F012_sub16.tif
#j=kh9_pc_images/1978_03_25/preprocessed_images/D3C1214-100097A013_sub16.tif

mkdir ${ba_prefix}_stereo/gcp
mkdir ${ba_prefix}_stereo/dense_matches

for i in ${ba_prefix}_stereo/*/*-disp-*.match ; do
	 ln -s $i ${ba_prefix}_stereo/dense_matches/$(echo $i | awk -F '-disp-' '{print "disp-" $NF}')
done

for i in ${imglist_fwd[@]} ; do
    for j in ${imglist_aft[@]} ; do
		cam1=${ba_prefix}-$(basename ${i%.*}).tsai
		cam2=${ba_prefix}-$(basename ${j%.*}).tsai

		#Initial run only had one underscore
        stereo_prefix=${ba_prefix}_stereo/$(basename ${i%.*})_$(basename ${j%.*})/$(basename ${i%.*})_$(basename ${j%.*})
        #stereo_prefix=${ba_prefix}_stereo/$(basename ${i%.*})__$(basename ${j%.*})/$(basename ${i%.*})__$(basename ${j%.*})

		dem=${stereo_prefix}-DEM.tif
		if [ -e $dem ] ; then 
			hs_corr=${stereo_prefix}-DEM_hs_corr/*F.tif
			dense_match=${stereo_prefix}-disp-$(basename ${i%.*})__$(basename ${j%.*}).match
			#out_gcp=${ba_prefix}_stereo/gcp/$(basename ${i%.*})__$(basename ${j%.*})
			#out_gcp=${ba_prefix}_stereo/gcp/$(basename ${i%.*})_$(basename ${j%.*}).gcp
			out_gcp=${stereo_prefix}.gcp

			dem2gcp --warped-dem $dem --ref-dem $refdem --warped-to-ref-disparity $hs_corr --match-file $dense_match \ 
			--left-image $i --right-image $j --left-camera $cam1 --right-camera $cam2 \
			--max-pairwise-matches 50000 --max-num-gcp 20000 --gcp-sigma 5 --output-gcp $out_gcp 
		fi
	done
done

stereo_gui $i $j $out_gcp

camlist=${ba_prefix}*.tsai 
gcplist=${ba_prefix}_stereo/*/*gcp
maplist=${ba_prefix}*map_ba_gcp.tif

#--ip-per-image 100000 --ip-inlier-factor 1000 \
#--mapprojected-data "$maplist $refdem" \

bundle_adjust ${imglist[@]} $camlist $gcplist \ 
    --threads $ncpu --num-iterations 100 --inline-adjustments \
	--match-files-prefix ${ba_prefix}_stereo/dense_matches/disp \
    --heights-from-dem $refdem --heights-from-dem-uncertainty 10 \ 
	--max-pairwise-matches 10000 --remove-outliers-params '75 3 100 100' \ 
    --solve-intrinsics --intrinsics-to-float all --intrinsics-to-share none \ 
    -o kh9_pc_images/1978_03_25/preprocessed_images/ba_noshare_20260407_all_gcp2/ba_noshare_20260407_all_gcp2

