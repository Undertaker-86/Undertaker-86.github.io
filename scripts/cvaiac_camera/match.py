"""Map CVAIAC project-2 validation frame IDs to KITTI object training IDs by exact label match.
args: kitti_dir (with training/label_2) project2_val.h5 out.json"""
import h5py, numpy as np, json, sys
from pathlib import Path
kitti, h5, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
index = {}
for p in sorted((kitti/'training/label_2').glob('*.txt')):
    for line in p.read_text().splitlines():
        t = line.split()
        key = tuple(round(float(v), 2) for v in t[4:8] + t[11:14])
        index.setdefault(key, set()).add(p.stem)
res, miss = {}, 0
with h5py.File(h5, 'r') as f:
    for k in f.keys():
        t = f[k]['target'][()]
        if not t.size: continue
        cands = None
        for r in t:
            key = tuple(round(float(v), 2) for v in list(r[3:7]) + list(r[10:13]))
            c = index.get(key, set())
            cands = c if cands is None else cands & c
        if cands and len(cands) == 1: res[k] = cands.pop()
        else: miss += 1
print(len(res), 'matched', miss, 'unmatched')
json.dump(res, open(out, 'w'), indent=0)
