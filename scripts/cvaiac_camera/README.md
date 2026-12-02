# CVAIAC project 2: detections on KITTI camera images

The course data holds LiDAR only, but its labels are KITTI's, so each validation frame maps to one KITTI object
frame. These scripts draw the final (96.83 hard AP) validation predictions onto the matching camera images.
Run with the project-2 venv (h5py, shapely, Pillow); `P` is the project-2 checkout, `K` a scratch folder.

    curl -O https://s3.eu-central-1.amazonaws.com/avg-kitti/data_object_{label_2,calib}.zip   # into $K, then unzip
    python match.py  $K $P/data/project2/project2_val.h5 $K/val_to_kitti.json
    python fetch.py  $P/data/project2/project2_val.h5 $K/val_to_kitti.json $K/images 28 4     # HTTP range reads, ~20 MB
    python render.py $P $K $K/images $P/artifacts/problem3_97/augmented_verifier/official/predictions .cache/cvaiac-camera/frames
    ffmpeg -framerate 0.4 -i .cache/cvaiac-camera/frames/%03d.png -vf fps=25,format=yuv420p -c:v libx264 -crf 16 .cache/cvaiac-camera/camera.mp4

Frames are chosen before reading predictions (KITTI-ID order, >= 4 labelled cars, evenly spaced). The score threshold
is the max-F1 point over all 1 712 validation frames; matching follows KITTI hard-difficulty rules at 3D IoU 0.5.
KITTI images: CC BY-NC-SA 3.0, Geiger et al.
