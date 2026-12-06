---
venue: IROS
year: 2022
repo: MobileRoboticsSkoltech__3D-plane-segmentation
url: https://github.com/MobileRoboticsSkoltech/3D-plane-segmentation
commit: 9248a08
paper: "EVOPS Benchmark: Evaluation of Plane Segmentation from RGBD and LiDAR Data"
languages: C++, Python (glue), MATLAB (unused)
ros: none
upstream_docker: per-method Dockerfiles; CAPE, peac, cpf_segmentation build and run (Ubuntu 18.04); DDPFF broken (gcc:latest now PEP 668, pip install open3d refused); PCL*/TAMS depend on prebuilt pavelmokeev/pcllib (not rebuilt)
replication_files: CLAUDE.md, Dockerfile, docker/build_methods.sh, docker/compat_std.h, docker/evops_demo.py, docker/evops013_eval.py, docker/run_demo.sh
base_image: ubuntu:22.04
gpu_required: "no"
data: downloaded 1 EVOPS-annotated ICL-NUIM frame (depth from prime-slam/PlaneDetector + GT from prime-slam/algo-runner, <1 MB) and 5 EVOPS CARLA LiDAR scans extracted from carla_res.7z (260 MB download); TUM/ICL/KITTI annotation folders on Google Drive are 404
demo: runs CAPE, PEAC, DDPFF, PCL RG, PCL CC, TAMS on an annotated ICL-NUIM frame (+ PCL RG on 5 CARLA scans), evaluates with EVOPS (paper-era 0.1.3 and current 1.0.0) and prints them next to paper Table II
run_command: docker build --progress=plain -t osrr/mobileroboticsskoltech__3d-plane-segmentation:demo . && docker run --rm --name osrr_evops osrr/mobileroboticsskoltech__3d-plane-segmentation:demo
result: partial
result_detail: "all 6 Table II methods built and evaluated on 1 annotated ICL frame (paper-era EVOPS metrics): ranking/trends match (CAPE/PEAC best precision, PCLRG/TAMS high recall+noise, DDPFF worst; e.g. CAPE P0.40/R0.12/IoU0.72 vs paper 0.55/0.23/0.64), values off by 0.0-0.3; TUM/full ICL data unavailable; CPF segfaults on 22.04 (works in upstream image), STORM-IRIT not built"
fixes: single Ubuntu 22.04 image with apt PCL 1.12.1 instead of pcllib-from-source; -Dpcl_isnan=std::isnan; force-include <fstream>/using std::ofstream for PCL_*/TAMS mains; -DPCL_NO_PRECOMPILE for PCL CC (Eigen assertion in non-NDEBUG Debian libpcl); CPF --vis flag (inverted) to disable viewer; PEAC built target-only (plane_fitter needs OpenNI2) and ini passed explicitly; installed evops 0.1.3 next to 1.0.0 to reproduce the paper-era metric definitions; recovered EVOPS GT frame from authors' side repos since Drive folders are gone
image_size: 3.06 GB
build_minutes: 12
work_minutes: 75
date: "2026-12-06"
---

## Summary

The repository is the EVOPS collection of Dockerized classical plane-segmentation methods (CAPE, PEAC, DDPFF, PCL region
growing, PCL connected components, TAMS, CPF, STORM-IRIT). One Ubuntu 22.04 image now builds 7 of them from the
unmodified sources (only compiler flags were needed) and installs the EVOPS metrics package. The default `docker run`
runs the 6 methods from the paper's Table II on an EVOPS-annotated ICL-NUIM frame, scores them with the paper-era EVOPS
metrics and with the current ones, and prints the scores next to Table II. It also runs PCL RG on 5 annotated CARLA LiDAR
scans. It ends with `[demo] RESULT: PASS`. The result is **partial** because the benchmark data is mostly gone. The
TUM, ICL-NUIM and KITTI annotation folders linked from evops.netlify.app now return 404. Only one annotated RGB-D
frame (ICL living room, found in the authors' side repos) and the CARLA archive are still available. So Table II can only
be checked qualitatively on a single frame. The TUM rows cannot be checked at all.

## Repository

- Each method folder has its own CMake project, `scripts/` I/O glue and Dockerfile (`utils/pcl_Dockerfile` builds PCL 1.12.1 from source for the PCL-based ones).
- Metrics and dataset live outside the repo: `pip install evops` (prime-slam/evops-metrics) and evops.netlify.app/dataset.
- The paper (arXiv 2204.05799) evaluates the classical methods only on RGB-D (Table II, ICL and TUM). For LiDAR it reports only a learned DSNet baseline (Table IV), which was skipped (learned).

## Steps

1. Read the READMEs, Dockerfiles and scripts. Downloaded the paper from arXiv. Table II column order is Precision, Recall, USR, OSR, Missed, Noise, IoU, DICE (checked against the rendered PDF page).
2. Data: gdown on the three Drive folders failed ("Failed to retrieve folder contents"), and the folders return HTTP 404 even in a browser-UA curl. The CARLA file `carla_res.7z` (260 MB: 2404 pcd+npy pairs, unorganized ~23k points, labels 0 = non-planar) still downloads. Searched the prime-slam org: `algo-runner/python/examples/data/metrics_example_ground_truth.png` is an EVOPS colour GT (16 planes, 640x480). `PlaneDetector/src/test/data/depth.png` is the matching ICL-NUIM depth: back-projecting with fx=481.2, fy=480 gives planar GT segments (RMS 2-13 mm), and algo-runner's `0.ply` is the same frame.
3. Upstream Dockerfiles, built as-is: CAPE OK (it ran on the ICL frame and produced labels_0.csv), peac OK, cpf_segmentation OK (runs with `--entrypoint ./segmentation_test icl.pcd --vis`; without `--vis` it opens a viewer). DDPFF FAILED: `error: externally-managed-environment` (gcc:latest is now Debian bookworm). The PCL*/TAMS Dockerfiles depend on `pavelmokeev/pcllib:latest` (still on Docker Hub) and were not rebuilt.
4. Own root Dockerfile on ubuntu:22.04 (apt PCL 1.12.1, which is the version the PCL CMakeLists ask for). Errors and fixes:
   - PEAC: `'pcl_isnan' was not declared` -> `-Dpcl_isnan=std::isnan`.
   - PCL RG/CC, TAMS: `'ofstream' was not declared in this scope` -> `-include docker/compat_std.h` (`#include <fstream>`, `using std::ofstream`).
   - PCL CC at runtime: `Eigen ... variable_if_dynamic ... Assertion 'v == T(Value)' failed` -> `-DPCL_NO_PRECOMPILE`, so the templates compile in Release (NDEBUG) instead of using Debian's assert-enabled precompiled instance.
   - CPF: builds but segfaults inside `_GLOBAL__sub_I_segmentation_test.cpp` (gdb backtrace), also at -O0 and without the extra flags. Not fixed. It is opt-in in the demo; the upstream 18.04 image works.
5. Metrics: with evops 1.0.0 `full_statistics` (IoU >= 0.8 matching), the IoU/DICE values are averaged only over matched planes (always >0.8), and USR/OSR are near 0. These cannot be compared with the paper. The authors' wrapper (algo-runner) uses the paper-era API: `multi_value(pred, gt, 0.8)` (both-sided 80% overlap; USR/OSR from any intersection) plus `mean(pred, gt, iou|dice)` (mean over predicted planes of the best IoU). evops==0.1.3 is installed with `--target /opt/evops/evops013` and run in a subprocess (`docker/evops013_eval.py`). Both sets are printed. ev0.1.3 is the comparable one: for example CAPE USR 0.80 = paper 0.80.
6. Inputs: the ICL depth scale is 5000 (TUM format), giving 1.64-3.43 m. CAPE gets the depth in mm plus a calib_params.xml with ICL intrinsics. PEAC, PCL CC and TAMS get an organized 640x480 PCD. DDPFF gets result.ply. PCL RG gets the organized PCD for ICL and the raw unorganized PCD for CARLA.

## Result

Full default run (53 s, CPU only):

```
[demo] ===== ICL-NUIM (1 EVOPS frame) vs paper Table II (ICL, full sequences) =====
[demo] ev0.1.3 = paper-era EVOPS (multi_value 0.8 + mean best-IoU/DICE, as in algo-runner); ev1.0.0 = current EVOPS full_statistics (IoU>=0.8 matching)
method            Prec  Recall     USR     OSR  Missed   Noise     IoU    DICE  planes  time s
CAPE ev0.1.3      0.40    0.12    0.80    0.12    0.88    0.60    0.72    0.82       5    0.11
CAPE ev1.0.0      0.40    0.12    0.20    0.00    0.69    0.40    0.93    0.96       5    0.11
CAPE paper        0.55    0.23    0.80    0.29    0.63    0.31    0.64    0.70
PEAC ev0.1.3      0.25    0.12    0.62    0.44    0.88    0.75    0.60    0.69       8    0.21
PEAC ev1.0.0      0.25    0.12    0.25    0.00    0.56    0.50    0.96    0.98       8    0.21
PEAC paper        0.50    0.38    0.74    0.57    0.61    0.49    0.64    0.70
DDPFF ev0.1.3     0.03    0.12    0.16    0.62    0.88    0.97    0.10    0.12      58    0.21
DDPFF ev1.0.0     0.03    0.12    0.02    0.06    0.69    0.91    0.91    0.95      58    0.21
DDPFF paper       0.10    0.34    0.27    0.83    0.65    0.89    0.16    0.20
PCLRG ev0.1.3     0.14    0.81    0.06    0.88    0.19    0.86    0.15    0.17      95    1.82
PCLRG ev1.0.0     0.14    0.81    0.00    0.00    0.19    0.86    0.91    0.95      95    1.82
PCLRG paper       0.21    0.69    0.17    0.64    0.30    0.78    0.25    0.28
PCLCC ev0.1.3     0.22    0.12    0.78    0.12    0.88    0.78    0.36    0.43       9    0.11
PCLCC ev1.0.0     0.22    0.12    0.11    0.00    0.75    0.67    0.90    0.95       9    0.11
PCLCC paper       0.31    0.17    0.47    0.12    0.82    0.63    0.52    0.60
TAMS ev0.1.3      0.22    0.75    0.18    0.81    0.25    0.78    0.25    0.28      55    1.67
TAMS ev1.0.0      0.22    0.75    0.00    0.00    0.25    0.78    0.89    0.94      55    1.67
TAMS paper        0.24    0.57    0.28    0.74    0.42    0.75    0.28    0.31

[demo] ===== CARLA synthetic LiDAR: 5 EVOPS scans, unorganized clouds (ev0.1.3 metrics, thr 0.8; not in paper tables) =====
method/scan       Prec  Recall     USR     OSR  Missed   Noise     IoU    DICE  planes    gt  time s
PCLRG 000000      0.00    0.00    0.40    0.02    1.00    1.00    0.21    0.28      25   130    0.16
PCLRG 000400      0.05    0.01    0.43    0.02    0.99    0.95    0.21    0.28      21   126    0.16
PCLRG 000800      0.06    0.01    0.50    0.03    0.99    0.94    0.28    0.36      16    88    0.16
PCLRG 001200      0.07    0.02    0.50    0.08    0.98    0.93    0.26    0.35      28   133    0.16
PCLRG 001600      0.05    0.01    0.45    0.05    0.99    0.95    0.27    0.36      22   175    0.16
PCLRG mean        0.05    0.01    0.46    0.04    0.99    0.95    0.24    0.32

[demo] metrics written to /out/metrics.json
[demo] methods evaluated on ICL: 6 (6 of the paper's 6 in Table II)
[demo] RESULT: PASS
```

Comparison with Table II (ICL), using paper-era metrics on 1 frame against the paper's full ICL sequences:
- The qualitative picture matches. CAPE has the highest precision with low recall and USR 0.80 (paper 0.80). PEAC is close to CAPE. PCLRG and TAMS give the highest recall (0.81/0.75 vs paper 0.69/0.57) with high OSR and noise and low IoU (0.15/0.25 vs 0.25/0.28). DDPFF is the worst (P 0.03 vs 0.10, IoU 0.10 vs 0.16). PCLCC finds few planes, with high USR and missed.
- Absolute values differ by 0.0-0.3 (CAPE/PEAC recall 0.12 vs 0.23/0.38). On one frame with 16 GT planes, each plane is worth 0.06 recall, and the both-sided 0.8 overlap is a hard cutoff: CAPE built on Ubuntu 18.04 (upstream image) gets P 0.60 / R 0.19 on the same frame versus P 0.40 / R 0.12 for the 22.04 build.
- Upstream CPF on the ICL frame (not in Table II): 157 segments, P 0.01, R 0.06 (it segments objects, not only planes).
- CARLA LiDAR with PCL RG (not in the paper's tables): about 0.05 precision, 0.99 missed. These indoor-tuned methods fail on sparse LiDAR, which matches the paper's statement that classical methods are lacking for LiDAR.

## How to reproduce

```
cd 3D-plane-segmentation   # with the replication files
docker build --progress=plain -t osrr/mobileroboticsskoltech__3d-plane-segmentation:demo .
docker run --rm --name osrr_evops -v $PWD/out:/out osrr/mobileroboticsskoltech__3d-plane-segmentation:demo
# options: -e METHODS=CAPE,PEAC  -e CARLA_SCANS=0  -e CARLA_METHODS=PCLRG  (CPF opt-in: METHODS=...,CPF segfaults on 22.04)
# out/metrics.json and out/icl_<METHOD>.npy are written when /out is mounted
```

## Limitations / notes

- Only 1 annotated RGB-D frame is available (ICL living room). The TUM, ICL and KITTI EVOPS annotations on Google Drive are gone (404), so TUM Table II rows and per-sequence averages cannot be reproduced.
- Method parameters are the upstream defaults (CAPE defaults, PEAC `plane_fitter_pcd.ini`, DDPFF compiled-in config). The authors' exact parameters and depth scaling for the benchmark are unknown. algo-runner hints that they may have treated ICL depth as mm (1000) instead of 5000; set `ICL_DEPTH_SCALE=1000` to try that.
- STORM-IRIT (needs CGAL 5.0.2, Meshlab normals and a 3-stage pipeline) was not built. It is not in Table II either. CPF only runs in the upstream 18.04 image.
- Timing is not comparable to Table III (different CPU, single frame). The PCL RG/TAMS times are ~2 s here vs 20 s in the paper.
- No GPU used or needed.
