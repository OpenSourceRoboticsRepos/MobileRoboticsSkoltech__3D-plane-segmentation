#!/usr/bin/env python3
"""Paper-era EVOPS metrics (pip evops==0.1.3, installed in /opt/evops/evops013), called the way
prime-slam/algo-runner (the EVOPS authors' evaluation wrapper) does:
  multi_value(pred, gt, 0.8)  -> precision, recall, USR, OSR, missed, noise
  mean(pred, gt, iou|dice)    -> IoU, DICE (mean over predicted planes of best overlap)
Usage: PYTHONPATH=/opt/evops/evops013 python3 evops013_eval.py pred.npy gt.npy [threshold]
Prints one JSON object."""
import json
import sys

import numpy as np
import evops
from evops.metrics import multi_value, mean, iou, dice

pred = np.load(sys.argv[1]).astype(np.int32)
gt = np.load(sys.argv[2]).astype(np.int32)
thr = float(sys.argv[3]) if len(sys.argv) > 3 else 0.8
mv = multi_value(pred, gt, thr)
out = {"evops_version": evops.__version__ if hasattr(evops, "__version__") else "0.1.3",
       "precision": mv["precision"], "recall": mv["recall"], "usr": mv["under_segmented"],
       "osr": mv["over_segmented"], "missed": mv["missed"], "noise": mv["noise"],
       "iou": mean(pred, gt, iou), "dice": mean(pred, gt, dice)}
print(json.dumps({k: (float(v) if not isinstance(v, str) else v) for k, v in out.items()}))
