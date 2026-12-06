#!/bin/bash
# Out-of-tree build of every method in /opt/evops/src (sources untouched).
# Compatibility fixes for Ubuntu 22.04 / PCL 1.12 are passed as compiler flags only.
# Writes /opt/evops/build/STATUS (one "<method> OK|FAILED" line each).
S=/opt/evops/src; B=/opt/evops/build; J=${JOBS:-3}
mkdir -p $B; : > $B/STATUS
# PCL >= 1.12 removed the pcl_isnan/pcl_isfinite macros used by PEAC/CPF/TAMS.
COMPAT="-Dpcl_isnan=std::isnan -Dpcl_isfinite=std::isfinite -include /opt/evops/compat_std.h"
build() {  # name srcdir [make targets]   (EXTRA env: additional CXX flags)
    local n=$1 d=$2; shift 2
    echo "=================== building $n"
    if cmake -S $S/$d -B $B/$n -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS="$COMPAT $EXTRA" \
       && make -C $B/$n -j$J "$@"; then echo "$n OK" >> $B/STATUS; else echo "$n FAILED" >> $B/STATUS; fi
}
build cape  CAPE/CAPE
build peac  peac/cpp plane_fitter_pcd
build ddpff DDPFF
build pclrg PCL_RegionGrowing
# Ubuntu's libpcl is built without NDEBUG: its precompiled OrganizedMultiPlaneSegmentation
# instantiation aborts on an Eigen size assertion. Compile the PCL templates in-TU (Release, NDEBUG).
EXTRA="-DPCL_NO_PRECOMPILE" build pclcc PCL_ConnectedComponents
build tams  TAMS
EXTRA="-DPCL_NO_PRECOMPILE" build cpf   cpf_segmentation
cat $B/STATUS
