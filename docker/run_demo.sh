#!/bin/bash
# Headless EVOPS demo: run the classical plane-segmentation methods on the bundled EVOPS
# samples and evaluate them with the EVOPS metrics package. Ends with "[demo] RESULT: PASS|FAIL".
# Env: METHODS=CAPE,PEAC,... (default all but CPF)  CARLA_SCANS=N (0 = skip LiDAR)  CARLA_METHODS=PCLRG[,CPF]
#      ICL_DEPTH_SCALE=5000 (ICL-NUIM TUM-format depth scale)  EVOPS_OUT=/out
set -o pipefail
echo "[demo] evops $(python3 -c 'import importlib.metadata as m; print(m.version("evops"))'), PCL $(dpkg-query -W -f='${Version}' libpcl-dev 2>/dev/null)"
exec python3 /opt/evops/docker/evops_demo.py "$@"
