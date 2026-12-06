# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Collection of classical (non-learned) plane-segmentation methods wrapped for the **EVOPS benchmark**
(Kornilova et al., "EVOPS Benchmark: Evaluation of Plane Segmentation from RGBD and LiDAR Data", IROS 2022).
Each top-level folder is an independent method with its own CMake project, `scripts/` (I/O glue that turns the
native output into a per-point `.npy` label array, 0 = not planar) and its own upstream Dockerfile:

| Folder | Method | Input | Native output |
|---|---|---|---|
| `CAPE/CAPE` | CAPE (pedropro) `cape_offline <dir> [params.ini]` | `<dir>/depth_*.png` (mm) + `calib_params.xml` | `output/labels_<i>.csv` (H×W) |
| `peac/cpp` | PEAC / AHC `plane_fitter_pcd <name>.pcd [ini]` | organized PCD in `input/` (m, `unitScaleFactor=1000`) | `output/<name>/<name>.pcd` coloured by plane |
| `DDPFF` | DDPFF `DDPFFAdoptation` | `./result.ply` ascii, 640×480 organized (`IMAGE_WIDTH/HEIGHT` constants) | `planes.txt` (one line of point indices per plane) |
| `PCL_RegionGrowing` | PCL region growing `RegionGrowing <dir>` | every PCD (XYZ) in dir | `output/<name>/<name>.txt` labels |
| `PCL_ConnectedComponents` | PCL organized multi-plane + CC `ConnectedComponents <dir>` | organized PCD XYZRGBA | same |
| `TAMS` | TAMS sub-window region growing `TAMS <dir>` | organized PCD XYZ | same |
| `cpf_segmentation` | CPF `segmentation_test <file> [--vis]` (**`--vis` disables the viewer**, the flag is inverted) | `input/<file>` pcd/ply | `output/<name>/<name>.pcd` XYZL (resampled, not point-aligned) |
| `STORM-IRIT` | multi-scale planar structures (needs CGAL 5, oriented normals, 3 executables) | ply/obj | txt labels |
| `utils/pcl_Dockerfile` | builds PCL 1.12.1 from source (`pavelmokeev/pcllib`) — base of the PCL*/TAMS Dockerfiles | | |

Datasets and metrics are external: annotations at https://evops.netlify.app/dataset (Google Drive; the TUM/ICL/KITTI
folders now return 404, only `carla_res.7z` still downloads), metrics in `pip install evops` (repo prime-slam/evops-metrics;
`evops.metrics.full_statistics(pred, gt, iou|dice, "iou")`, match threshold `evops.metrics.constants.IOU_THRESHOLD_FULL`,
default 0.75; the paper uses 0.8 for synthetic and 0.5 for real data).

## Build (without Docker)

Ubuntu 22.04: `apt install libpcl-dev libopencv-dev libeigen3-dev libboost-all-dev cmake` (PCL 1.12.1 = what the
PCL CMakeLists require), then `cmake -S <method dir> -B build/<m> && make -C build/<m>` for each method
(for PEAC build only target `plane_fitter_pcd`; `plane_fitter` needs an OpenNI2 grabber).

## Docker (replication)

Upstream per-method Dockerfiles are kept untouched. The replication image (root `Dockerfile`) builds CAPE, PEAC, DDPFF,
PCL RG, PCL CC, TAMS and CPF in one Ubuntu 22.04 image, installs `evops==1.0.0`, and bakes in sample data:
one EVOPS-annotated ICL-NUIM frame (depth from prime-slam/PlaneDetector test data, GT from prime-slam/algo-runner
example; depth png scale 5000, fx=481.2 fy=480 cx=319.5 cy=239.5) and 5 CARLA LiDAR scans from `carla_res.7z`.

```bash
docker build --progress=plain -t osrr/mobileroboticsskoltech__3d-plane-segmentation:demo .
docker run --rm --name osrr_evops osrr/mobileroboticsskoltech__3d-plane-segmentation:demo
# env: METHODS=CAPE,PEAC  CARLA_SCANS=0  CARLA_METHODS=PCLRG,CPF  ICL_DEPTH_SCALE=5000; -v $PWD/out:/out keeps labels+metrics.json
```

`docker/evops_demo.py` prepares each method's input in `/tmp/evops_work/<method>`, runs the binary, converts output to
labels, evaluates with EVOPS and prints a table next to the paper's Table II (ICL) plus a LiDAR table; last line
`[demo] RESULT: PASS|FAIL` (PASS = at least 4 of the 6 Table II methods produced evaluable output).

Notes on the replication build (`docker/build_methods.sh`, compiler flags only, no source edits):
`-Dpcl_isnan=std::isnan` (macro removed in PCL 1.12), `-include docker/compat_std.h` (unqualified `ofstream` in the
PCL_*/TAMS mains), `-DPCL_NO_PRECOMPILE` for PCL CC (Ubuntu's libpcl is built without NDEBUG and its precompiled
OrganizedMultiPlaneSegmentation aborts on an Eigen assertion). CPF compiles but segfaults during static init on 22.04;
it runs in the upstream `cpf_segmentation/Dockerfile` image (Ubuntu 18.04, `--entrypoint ./segmentation_test ... --vis`)
and is opt-in in the demo (`METHODS=...,CPF`). Upstream `DDPFF/Dockerfile` fails (`gcc:latest` is now Debian with PEP 668,
`pip install open3d` refused). Metrics are printed twice: `ev0.1.3` (paper-era EVOPS, `/opt/evops/evops013`, via
`docker/evops013_eval.py`: `multi_value(...,0.8)` + mean best IoU/DICE per predicted plane, as in prime-slam/algo-runner)
and `ev1.0.0` (current `full_statistics`); ev0.1.3 is the one comparable to the paper.
