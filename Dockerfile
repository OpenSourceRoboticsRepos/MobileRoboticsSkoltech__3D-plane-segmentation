# EVOPS benchmark (IROS 2022) -- classical plane-segmentation methods + EVOPS metrics, one image.
#
# Builds, from the upstream sources in this repo (unmodified), on Ubuntu 22.04 (apt PCL 1.12.1,
# the version the upstream PCL-based Dockerfiles require):
#   CAPE (cape_offline), PEAC (plane_fitter_pcd), DDPFF (DDPFFAdoptation),
#   PCL RegionGrowing, PCL ConnectedComponents, TAMS, CPF (segmentation_test)
# and installs the EVOPS metrics package (pip evops==1.0.0).
#
# Data (fetched at build time, ~270 MB download, ~10 MB kept):
#   * one EVOPS-annotated ICL-NUIM (living room) RGB-D frame: depth png (prime-slam/PlaneDetector
#     test data) + EVOPS colour-coded ground truth (prime-slam/algo-runner example) -- the only
#     RGB-D annotations still downloadable (EVOPS TUM/ICL/KITTI Google-Drive folders now 404).
#   * EVOPS synthetic LiDAR (CARLA Town10) annotated scans, a few extracted from carla_res.7z.
#
# Build:  docker build --progress=plain -t osrr/mobileroboticsskoltech__3d-plane-segmentation:demo .
# Run:    docker run --rm --name osrr_evops osrr/mobileroboticsskoltech__3d-plane-segmentation:demo
#         -> runs every method on the ICL frame (+ RG/CPF on CARLA scans), evaluates with EVOPS
#            (IoU-match threshold 0.8 as in the paper for ICL), prints a table next to the paper's
#            Table II (ICL) and ends with "[demo] RESULT: PASS|FAIL".
# Options: -e CARLA_SCANS=0 to skip the LiDAR part; -v /some/dir:/out to keep labels/metrics.
# Shell:  docker run --rm -it osrr/mobileroboticsskoltech__3d-plane-segmentation:demo bash
#
# CPU only, no GPU needed. Upstream per-method Dockerfiles (CAPE/Dockerfile, peac/Dockerfile, ...)
# are kept untouched; see CLAUDE.md for their status.

FROM ubuntu:22.04

ARG DEBIAN_FRONTEND=noninteractive
ARG JOBS=3
ENV PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake pkg-config git wget ca-certificates p7zip-full \
        libpcl-dev libopencv-dev libeigen3-dev libboost-all-dev \
        python3 python3-pip python3-numpy python3-scipy python3-opencv \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install "evops==1.0.0" "gdown==5.2.0" \
 && pip3 install --no-deps --target /opt/evops/evops013 "evops==0.1.3"   # paper-era metric definitions (used by algo-runner)

# ---- sample data ----
RUN set -ex; mkdir -p /opt/evops/data/icl && cd /opt/evops/data/icl; \
    wget -q -O depth.png https://raw.githubusercontent.com/prime-slam/PlaneDetector/bcd1212c7c803faf2387bf9b1d4d0a556f042f4a/src/test/data/depth.png; \
    wget -q -O gt.png https://raw.githubusercontent.com/prime-slam/algo-runner/904734aacf7ab3d0b528191542edf2310f9a4133/python/examples/data/metrics_example_ground_truth.png; \
    echo "9db7bdab03041ee94e9c7776337b37f8  depth.png" | md5sum -c; \
    echo "fbb12caffcb2b0759af28ae5c4371860  gt.png" | md5sum -c
ARG CARLA_FRAMES="000000 000400 000800 001200 001600"
RUN set -ex; mkdir -p /opt/evops/data/carla /tmp/c && cd /tmp/c; \
    gdown -q 1_e-ASy5w6NE9yP3z2hk_yRpJm0p2i-EL -O carla_res.7z; \
    for f in ${CARLA_FRAMES}; do echo output/$f.pcd; echo output/$f.npy; done > list.txt; \
    7z x -y carla_res.7z @list.txt >/dev/null; mv output/* /opt/evops/data/carla/; cd / && rm -rf /tmp/c; \
    ls -l /opt/evops/data/carla

# only the method sources (so editing docker/ demo scripts does not invalidate the build cache)
COPY CAPE /opt/evops/src/CAPE
COPY peac /opt/evops/src/peac
COPY DDPFF /opt/evops/src/DDPFF
COPY PCL_RegionGrowing /opt/evops/src/PCL_RegionGrowing
COPY PCL_ConnectedComponents /opt/evops/src/PCL_ConnectedComponents
COPY TAMS /opt/evops/src/TAMS
COPY cpf_segmentation /opt/evops/src/cpf_segmentation
COPY docker/build_methods.sh docker/compat_std.h /opt/evops/
WORKDIR /opt/evops

# ---- build the methods (sources untouched; out-of-tree builds; status in /opt/evops/build/STATUS) ----
RUN JOBS=${JOBS} bash /opt/evops/build_methods.sh

COPY docker/ /opt/evops/docker/
CMD ["bash", "/opt/evops/docker/run_demo.sh"]
