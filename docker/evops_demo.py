#!/usr/bin/env python3
"""EVOPS replication demo.

Runs the classical plane-segmentation binaries built from this repository on
  * one EVOPS-annotated ICL-NUIM RGB-D frame (depth + colour-coded GT), and
  * a few EVOPS CARLA (synthetic LiDAR) scans (pcd + npy GT),
converts every method's output to a per-point label array and evaluates it with
the EVOPS metrics package (pip evops==1.0.0).  Prints a table next to the
paper's Table II (ICL row) and a final "[demo] RESULT: PASS|FAIL" line.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

import evops.metrics.constants as C
from evops.metrics import full_statistics, iou, dice

B = Path("/opt/evops/build")
SRC = Path("/opt/evops/src")
DATA = Path(os.environ.get("EVOPS_DATA", "/opt/evops/data"))
OUT = Path(os.environ.get("EVOPS_OUT", "/out"))
WORK = Path("/tmp/evops_work")
# ICL-NUIM (TUM-format) intrinsics; depth png stores metres * DEPTH_SCALE
FX, FY, CX, CY = 481.20, 480.0, 319.5, 239.5
DEPTH_SCALE = float(os.environ.get("ICL_DEPTH_SCALE", "5000"))
TIMEOUT = int(os.environ.get("METHOD_TIMEOUT", "900"))

# Paper (EVOPS, IROS 2022) Table II, ICL rows:
# Precision Recall USR OSR Missed Noise IoU DICE
PAPER_ICL = {
    "CAPE":  [0.55, 0.23, 0.80, 0.29, 0.63, 0.31, 0.64, 0.70],
    "DDPFF": [0.10, 0.34, 0.27, 0.83, 0.65, 0.89, 0.16, 0.20],
    "PCLCC": [0.31, 0.17, 0.47, 0.12, 0.82, 0.63, 0.52, 0.60],
    "PCLRG": [0.21, 0.69, 0.17, 0.64, 0.30, 0.78, 0.25, 0.28],
    "PEAC":  [0.50, 0.38, 0.74, 0.57, 0.61, 0.49, 0.64, 0.70],
    "TAMS":  [0.24, 0.57, 0.28, 0.74, 0.42, 0.75, 0.28, 0.31],
}
COLS = ["precision", "recall", "usr", "osr", "missed", "noise", "iou", "dice"]


# ------------------------------------------------------------------ PCD I/O
def write_pcd(path, xyz, width=None, height=None, rgba=False):
    n = len(xyz)
    width = width or n
    height = height or 1
    fields = "x y z rgba" if rgba else "x y z"
    size = "4 4 4 4" if rgba else "4 4 4"
    typ = "F F F U" if rgba else "F F F"
    cnt = "1 1 1 1" if rgba else "1 1 1"
    hdr = (f"# .PCD v0.7\nVERSION 0.7\nFIELDS {fields}\nSIZE {size}\nTYPE {typ}\n"
           f"COUNT {cnt}\nWIDTH {width}\nHEIGHT {height}\nVIEWPOINT 0 0 0 1 0 0 0\n"
           f"POINTS {n}\nDATA binary\n")
    if rgba:
        dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4"), ("rgba", "<u4")])
    else:
        dt = np.dtype([("x", "<f4"), ("y", "<f4"), ("z", "<f4")])
    arr = np.zeros(n, dtype=dt)
    arr["x"], arr["y"], arr["z"] = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    if rgba:
        arr["rgba"] = 0xFF808080
    with open(path, "wb") as f:
        f.write(hdr.encode())
        f.write(arr.tobytes())


def read_pcd(path):
    with open(path, "rb") as f:
        meta = {}
        while True:
            line = f.readline().decode("ascii", "ignore").strip()
            if not line or line.startswith("#"):
                continue
            k, *v = line.split()
            meta[k] = v
            if k == "DATA":
                break
        body = f.read()
    names = meta["FIELDS"]
    sizes = [int(s) for s in meta["SIZE"]]
    types = meta["TYPE"]
    counts = [int(c) for c in meta.get("COUNT", ["1"] * len(names))]
    n = int(meta["POINTS"][0])
    tmap = {("F", 4): "<f4", ("F", 8): "<f8", ("U", 1): "u1", ("U", 2): "<u2", ("U", 4): "<u4",
            ("I", 1): "i1", ("I", 2): "<i2", ("I", 4): "<i4"}
    if meta["DATA"][0] == "binary":
        dt = np.dtype([(nm if nm != "_" else f"_{i}", tmap[(t, s)], (c,) if c > 1 else ())
                       for i, (nm, s, t, c) in enumerate(zip(names, sizes, types, counts))])
        return np.frombuffer(body[: n * dt.itemsize], dtype=dt)
    if meta["DATA"][0] == "ascii":
        rows = np.loadtxt(body.decode().splitlines(), dtype=np.float64, ndmin=2)
        out = {}
        col = 0
        for nm, s, t, c in zip(names, sizes, types, counts):
            out[nm] = rows[:, col] if c == 1 else rows[:, col:col + c]
            col += c
        return out
    raise ValueError(f"unsupported PCD DATA {meta['DATA']}")


def colors_to_labels(col):
    """Map an (N,) colour code array (0 = no plane) to consecutive labels."""
    labels = np.zeros(len(col), dtype=np.int32)
    for i, c in enumerate(np.unique(col)):
        if c == 0:
            continue
        labels[col == c] = i + 1
    return labels


# ------------------------------------------------------------------ helpers
def run(cmd, cwd, log):
    t0 = time.time()
    with open(log, "w") as f:
        p = subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, timeout=TIMEOUT)
    dt = time.time() - t0
    if p.returncode != 0:
        tail = Path(log).read_text(errors="ignore").splitlines()[-5:]
        raise RuntimeError(f"{cmd[0]} exit {p.returncode}: " + " | ".join(tail))
    return dt


def fresh(name):
    d = WORK / name
    shutil.rmtree(d, ignore_errors=True)
    (d / "input").mkdir(parents=True)
    (d / "output").mkdir()
    return d


CALIB_XML = """<?xml version="1.0"?>
<opencv_storage>
<RGB_intrinsic_params type_id="opencv-matrix"><rows>3</rows><cols>3</cols><dt>d</dt>
  <data>{fx} 0. {cx} 0. {fy} {cy} 0. 0. 1.</data></RGB_intrinsic_params>
<RGB_distortion_coefficients type_id="opencv-matrix"><rows>1</rows><cols>5</cols><dt>d</dt>
  <data>0. 0. 0. 0. 0.</data></RGB_distortion_coefficients>
<IR_intrinsic_params type_id="opencv-matrix"><rows>3</rows><cols>3</cols><dt>d</dt>
  <data>{fx} 0. {cx} 0. {fy} {cy} 0. 0. 1.</data></IR_intrinsic_params>
<IR_distortion_coefficients type_id="opencv-matrix"><rows>1</rows><cols>5</cols><dt>d</dt>
  <data>0. 0. 0. 0. 0.</data></IR_distortion_coefficients>
<Rotation type_id="opencv-matrix"><rows>3</rows><cols>3</cols><dt>d</dt>
  <data>1. 0. 0. 0. 1. 0. 0. 0. 1.</data></Rotation>
<Translation type_id="opencv-matrix"><rows>3</rows><cols>1</cols><dt>d</dt>
  <data>0. 0. 0.</data></Translation>
</opencv_storage>
"""


# ------------------------------------------------------------------ methods (organized RGB-D frame)
def m_cape(depth_m, xyz, name):
    d = fresh("cape")
    cv2.imwrite(str(d / "input/depth_0.png"), np.round(depth_m * 1000).astype(np.uint16))
    (d / "input/calib_params.xml").write_text(CALIB_XML.format(fx=FX, fy=FY, cx=CX, cy=CY))
    t = run([str(B / "cape/cape_offline"), "input"], d, d / "log.txt")
    lab = np.genfromtxt(d / "output/labels_0.csv", delimiter=",")[:, :640]
    return lab.reshape(-1).astype(np.int32), t


def m_peac(depth_m, xyz, name):
    d = fresh("peac")
    write_pcd(d / "input" / f"{name}.pcd", xyz, 640, 480)
    (d / "output" / name).mkdir()
    t = run([str(B / "peac/plane_fitter_pcd"), f"{name}.pcd",
             str(SRC / "peac/cpp/plane_fitter_pcd.ini")], d, d / "log.txt")
    pc = read_pcd(d / "output" / name / f"{name}.pcd")
    rgb = np.ascontiguousarray(pc["rgb"]).view(np.uint32) & 0xFFFFFF
    return colors_to_labels(rgb), t


def m_ddpff(depth_m, xyz, name):
    d = fresh("ddpff")
    with open(d / "result.ply", "w") as f:
        f.write(f"ply\nformat ascii 1.0\nelement vertex {len(xyz)}\nproperty double x\n"
                "property double y\nproperty double z\nproperty double red\nproperty double green\n"
                "property double blue\nend_header\n")
        np.savetxt(f, np.hstack([xyz, np.zeros((len(xyz), 3))]), fmt="%.6f")
    t = run([str(B / "ddpff/DDPFFAdoptation")], d, d / "log.txt")
    lab = np.zeros(len(xyz), dtype=np.int32)
    for i, line in enumerate((d / "planes.txt").read_text().splitlines()):
        idx = np.array([int(x) for x in line.split()], dtype=np.int64)
        if idx.size:
            lab[idx] = i + 1
    return lab, t


def _pcl_dir_method(exe, sub, xyz, name, organized, rgba=False):
    d = fresh(sub)
    if organized:
        write_pcd(d / "input" / f"{name}.pcd", xyz, 640, 480, rgba=rgba)
    else:
        write_pcd(d / "input" / f"{name}.pcd", xyz, rgba=rgba)
    t = run([str(exe), "./input"], d, d / "log.txt")
    lab = np.loadtxt(d / "output" / name / f"{name}.txt", dtype=np.int32)
    return lab, t


def m_pclrg(depth_m, xyz, name, organized=True):
    return _pcl_dir_method(B / "pclrg/RegionGrowing", "pclrg", xyz, name, organized)


def m_pclcc(depth_m, xyz, name):
    return _pcl_dir_method(B / "pclcc/ConnectedComponents", "pclcc", xyz, name, True, rgba=True)


def m_tams(depth_m, xyz, name):
    return _pcl_dir_method(B / "tams/TAMS", "tams", xyz, name, True)


def m_cpf(depth_m, xyz, name, organized=True):
    from scipy.spatial import cKDTree
    d = fresh("cpf")
    write_pcd(d / "input" / f"{name}.pcd", xyz, *( (640, 480) if organized else (None, None)), rgba=True)
    (d / "output" / name).mkdir()
    t = run([str(B / "cpf/segmentation_test"), f"{name}.pcd", "--vis"], d, d / "log.txt")
    pc = read_pcd(d / "output" / name / f"{name}.pcd")
    pts = np.stack([pc["x"], pc["y"], pc["z"]], 1)
    lab_out = np.asarray(pc["label"]).astype(np.int64)
    # CPF returns a (supervoxel-)resampled labelled cloud: transfer labels to the
    # input points by nearest neighbour (max 5 cm), label 0 = not planar.
    dist, nn = cKDTree(pts).query(xyz, k=1)
    lab = lab_out[nn]
    lab[dist > 0.05] = 0
    return colors_to_labels(lab), t


RGBD_METHODS = [("CAPE", m_cape), ("PEAC", m_peac), ("DDPFF", m_ddpff), ("PCLRG", m_pclrg),
                ("PCLCC", m_pclcc), ("TAMS", m_tams), ("CPF", m_cpf)]
AVAILABLE = {"CAPE": B / "cape/cape_offline", "PEAC": B / "peac/plane_fitter_pcd",
             "DDPFF": B / "ddpff/DDPFFAdoptation", "PCLRG": B / "pclrg/RegionGrowing",
             "PCLCC": B / "pclcc/ConnectedComponents", "TAMS": B / "tams/TAMS",
             "CPF": B / "cpf/segmentation_test"}


# ------------------------------------------------------------------ metrics
def evaluate(pred, gt, thr):
    """EVOPS 1.0.0 (current pip) metrics + paper-era EVOPS 0.1.3 metrics (key 'v013')."""
    C.IOU_THRESHOLD_FULL = thr
    pred = np.asarray(pred, dtype=np.int32)
    gt = np.asarray(gt, dtype=np.int32)
    fi = full_statistics(pred, gt, iou, "iou")
    fd = full_statistics(pred, gt, dice, "iou")
    res = {"precision": fi["precision"], "recall": fi["recall"], "usr": fi["usr"],
           "osr": fi["osr"], "missed": fi["missed"], "noise": fi["noise"],
           "iou": fi["mean"], "dice": fd["mean"], "fScore": fi["fScore"],
           "n_pred": int(len(np.unique(pred[pred > 0]))), "n_gt": int(len(np.unique(gt[gt > 0])))}
    tmp = WORK / "eval"
    tmp.mkdir(parents=True, exist_ok=True)
    np.save(tmp / "pred.npy", pred)
    np.save(tmp / "gt.npy", gt)
    env = dict(os.environ, PYTHONPATH="/opt/evops/evops013")
    p = subprocess.run([sys.executable, "/opt/evops/docker/evops013_eval.py", str(tmp / "pred.npy"),
                        str(tmp / "gt.npy"), str(thr)], env=env, capture_output=True, text=True)
    res["v013"] = json.loads(p.stdout) if p.returncode == 0 else {"error": p.stderr[-300:]}
    return res


def fmt_row(name, vals):
    return f"{name:<14}" + "".join(f"{v:>8.2f}" for v in vals)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    results = {"icl": {}, "carla": {}}
    ok_rgbd = 0

    # ---------------- ICL-NUIM frame
    depth = cv2.imread(str(DATA / "icl/depth.png"), cv2.IMREAD_ANYDEPTH).astype(np.float64)
    depth_m = depth / DEPTH_SCALE
    v, u = np.mgrid[0:480, 0:640]
    xyz = np.stack([(u - CX) * depth_m / FX, (v - CY) * depth_m / FY, depth_m], -1).reshape(-1, 3)
    gt_img = cv2.imread(str(DATA / "icl/gt.png"))
    code = (gt_img[..., 2].astype(np.uint32) << 16) | (gt_img[..., 1].astype(np.uint32) << 8) | gt_img[..., 0]
    gt = colors_to_labels(code.reshape(-1))
    print(f"[demo] ICL-NUIM frame: {len(xyz)} px, depth {depth_m.min():.2f}-{depth_m.max():.2f} m, "
          f"{len(np.unique(gt)) - 1} GT planes (EVOPS annotation), IoU-match threshold 0.8")
    # CPF builds on Ubuntu 22.04 but segfaults during static initialisation (works in the upstream
    # Ubuntu 18.04 image cpf_segmentation/Dockerfile); opt in with METHODS=...,CPF
    sel = os.environ.get("METHODS", "CAPE,PEAC,DDPFF,PCLRG,PCLCC,TAMS")
    for name, fn in RGBD_METHODS:
        if sel and name not in sel.split(","):
            continue
        if not AVAILABLE[name].exists():
            print(f"[demo] {name}: binary not built, skipped")
            results["icl"][name] = {"error": "not built"}
            continue
        try:
            lab, t = fn(depth_m, xyz, "icl")
            assert lab.shape == gt.shape, f"label size {lab.shape} != {gt.shape}"
            m = evaluate(lab, gt, 0.8)
            m["time_s"] = t
            results["icl"][name] = m
            np.save(OUT / f"icl_{name}.npy", lab)
            ok_rgbd += 1
            print(f"[demo] {name}: {m['n_pred']} planes in {t:.2f} s")
        except Exception as e:  # noqa
            print(f"[demo] {name}: FAILED: {e}")
            results["icl"][name] = {"error": str(e)}

    hdr = f"{'method':<14}" + "".join(f"{c:>8}" for c in ["Prec", "Recall", "USR", "OSR", "Missed", "Noise", "IoU", "DICE"])
    print("\n[demo] ===== ICL-NUIM (1 EVOPS frame) vs paper Table II (ICL, full sequences) =====")
    print("[demo] ev0.1.3 = paper-era EVOPS (multi_value 0.8 + mean best-IoU/DICE, as in algo-runner);"
          " ev1.0.0 = current EVOPS full_statistics (IoU>=0.8 matching)")
    print(hdr + f"{'planes':>8}{'time s':>8}")
    for name, m in results["icl"].items():
        if "error" in m:
            print(f"{name:<14}  ERROR: {m['error'][:90]}")
            continue
        v = m["v013"]
        if "error" not in v:
            print(fmt_row(name + " ev0.1.3", [v[c] for c in COLS]) + f"{m['n_pred']:>8d}{m['time_s']:>8.2f}")
        print(fmt_row(name + " ev1.0.0", [m[c] for c in COLS]) + f"{m['n_pred']:>8d}{m['time_s']:>8.2f}")
        if name in PAPER_ICL:
            print(fmt_row(name + " paper", PAPER_ICL[name]))

    # ---------------- CARLA LiDAR scans (not in the paper's tables for classical methods)
    n_carla = int(os.environ.get("CARLA_SCANS", "5"))
    scans = sorted((DATA / "carla").glob("*.pcd"))[:n_carla]
    lidar_methods = [m for m in os.environ.get("CARLA_METHODS", "PCLRG").split(",") if m]
    if scans:
        print(f"\n[demo] ===== CARLA synthetic LiDAR: {len(scans)} EVOPS scans, unorganized clouds (ev0.1.3 metrics, thr 0.8; not in paper tables) =====")
        print(f"{'method/scan':<14}" + "".join(f"{c:>8}" for c in ["Prec", "Recall", "USR", "OSR", "Missed", "Noise", "IoU", "DICE"]) + f"{'planes':>8}{'gt':>6}{'time s':>8}")
    for name in lidar_methods:
        if not scans:
            break
        fn = {"PCLRG": m_pclrg, "CPF": m_cpf}[name]
        if not AVAILABLE[name].exists():
            continue
        accum = []
        for s in scans:
            pc = read_pcd(s)
            xyz_l = np.stack([pc["x"], pc["y"], pc["z"]], 1).astype(np.float64)
            gt_l = np.load(s.with_suffix(".npy")).astype(np.int32)
            try:
                lab, t = fn(None, xyz_l, s.stem, organized=False)
                m = evaluate(lab, gt_l, 0.8)
                m["time_s"] = t
                accum.append(m)
                results["carla"].setdefault(name, {})[s.stem] = m
                v = m["v013"] if "error" not in m["v013"] else m
                print(fmt_row(f"{name} {s.stem}", [v[c] for c in COLS]) + f"{m['n_pred']:>8d}{m['n_gt']:>6d}{t:>8.2f}")
            except Exception as e:  # noqa
                print(f"{name} {s.stem}: FAILED: {e}")
                results["carla"].setdefault(name, {})[s.stem] = {"error": str(e)}
        if accum:
            print(fmt_row(f"{name} mean", [np.mean([a["v013"].get(c, a[c]) for a in accum]) for c in COLS]))

    (OUT / "metrics.json").write_text(json.dumps(results, indent=1, default=float))
    print(f"\n[demo] metrics written to {OUT / 'metrics.json'}")
    n_paper = sum(1 for k in PAPER_ICL if k in results["icl"] and "error" not in results["icl"][k])
    ok = n_paper >= 4
    print(f"[demo] methods evaluated on ICL: {ok_rgbd} ({n_paper} of the paper's 6 in Table II)")
    print(f"[demo] RESULT: {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
