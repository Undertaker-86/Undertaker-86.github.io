"""Render KITTI camera views with the LiDAR detector's final validation predictions projected as 3D boxes.
args: project_root kitti_dir images_dir predictions_dir out_frames_dir
The detector only sees LiDAR; the camera image is matched from KITTI by label and used for display only."""
import sys, json, subprocess, h5py, numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
root, kitti, imgs, preds, out = map(Path, sys.argv[1:6])
sys.path.insert(0, str(root / 'problem2_and_3'))
from utils.task1 import get_iou, label2corners

W, H, IH = 1280, 720, 388
BG, INK, INK2, LINE = (10, 12, 15), (236, 238, 241), (150, 156, 166), (40, 45, 54)
GT, PRED, MISS, FP, IGN = (60, 200, 110), (70, 150, 255), (255, 170, 60), (240, 80, 90), (170, 174, 182)
FONT = {b: subprocess.run(['fc-match', '-f', '%{file}', 'DejaVu Sans' + (':bold' if b else '')], capture_output=True, text=True).stdout for b in (False, True)}
F = lambda s, b=False: ImageFont.truetype(FONT[b], s)

def read_pred(p):
    rows = [l.split() for l in p.read_text().splitlines() if l.strip()]
    if not rows: return np.empty((0, 7)), np.empty(0)
    a = np.asarray(rows)[:, 1:].astype(float)
    return np.concatenate((a[:, 10:13], a[:, 7:10], a[:, 13:14]), 1), a[:, 14]

def gt(g):
    """Boxes and KITTI 'hard' eligibility (height >= 25 px, occlusion <= 2, truncation <= 0.5); others are ignored by AP."""
    a = g['target'][()]
    if not a.size: return np.empty((0, 7)), np.empty(0, bool)
    ev = (a[:, 6] - a[:, 4] >= 25) & (a[:, 1] <= 2) & (a[:, 0] <= .5)
    return np.concatenate((a[:, 10:13], a[:, 7:10], a[:, 13:14]), 1), ev

def match(p, t, ev):
    """Greedy match in score order at 3D IoU >= 0.5. Returns per-detection state
    (1 matched evaluated car, 0 false positive, -1 overlaps a not-evaluated car) and per-GT matched flags."""
    st, used = np.zeros(len(p), int), set()
    if len(p) and len(t):
        iou = get_iou(p, t)
        for i in range(len(p)):
            for j in np.argsort(-iou[i]):
                if iou[i, j] < .5: break
                if not ev[j]: st[i] = -1; break
                if j not in used: st[i] = 1; used.add(j); break
    return st, np.array([j in used for j in range(len(t))], bool)

# ---- operating threshold: max F1 over the whole validation split (not tuned on the shown frames)
with h5py.File(root / 'data/project2/project2_val.h5', 'r') as f:
    scores, tps, ngt = [], [], 0
    for k in f.keys():
        t, ev = gt(f[k]); p, s = read_pred(preds / f'{k}.txt'); o = np.argsort(-s); p, s = p[o], s[o]
        st, _ = match(p, t, ev); scores += list(s[st >= 0]); tps += list(st[st >= 0] == 1); ngt += int(ev.sum())
    o = np.argsort(-np.array(scores)); ctp = np.cumsum(np.array(tps)[o]); n = np.arange(1, len(o) + 1)
    f1 = 2 * ctp / (n + ngt); best = int(f1.argmax()); THR = float(np.array(scores)[o][best])
    print(f'threshold {THR:.3f}: precision {ctp[best]/(best+1):.3f} recall {ctp[best]/ngt:.3f}')

def calib(kid):
    d = {l.split(':')[0]: np.array(l.split()[1:], float) for l in (kitti / f'training/calib/{kid}.txt').read_text().splitlines() if ':' in l}
    return d['P2'].reshape(3, 4)

EDGES = [(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]
def draw_box3d(dr, P, box, col, w, sc):
    c = label2corners(box[None])[0]
    for a, b in EDGES:
        pa, pb = c[a], c[b]
        if pa[2] < .3 and pb[2] < .3: continue
        if pa[2] < .3 or pb[2] < .3:  # clip to near plane
            t = (.3 - pa[2]) / (pb[2] - pa[2]); q = pa + t * (pb - pa)
            pa, pb = (q, pb) if pa[2] < .3 else (pa, q)
        uv = [(P @ np.append(x, 1)) for x in (pa, pb)]
        dr.line([(u[0] / u[2] * sc, u[1] / u[2] * sc) for u in uv], fill=col, width=w)
    # heading: cross on the front face (corners 0,1,4,5 have local x = +l/2)
    f = c[[0, 1, 5, 4]]
    if (f[:, 2] > .3).all():
        uv = [(P @ np.append(x, 1)) for x in f]; uv = [(u[0]/u[2]*sc, u[1]/u[2]*sc) for u in uv]
        dr.line([uv[0], uv[2]], fill=col, width=max(1, w - 1)); dr.line([uv[1], uv[3]], fill=col, width=max(1, w - 1))

def bev(dr, ox, oy, bw, bh, pts, gcol, t, pcol, p):
    R, ZM = 25., 45.; s = min(bw / (2 * R), bh / ZM)
    cx, by = ox + bw / 2, oy + bh
    X = lambda x, z: (cx + x * s, by - z * s)
    for r in (10, 20, 30, 40):
        dr.arc([cx - r*s, by - r*s, cx + r*s, by + r*s], 180, 360, fill=LINE)
        dr.text((cx + 3, by - r*s - 13), f'{r} m', font=F(10), fill=INK2)
    m = (np.abs(pts[:, 0]) < R) & (pts[:, 2] < ZM) & (pts[:, 2] > 0)
    for x, z in pts[m][:, [0, 2]]:
        u, v = X(x, z); dr.point((u, v), fill=(120, 126, 136))
    for boxes, cols, w in [(t, gcol, 2), (p, pcol, 2)]:
        for b, col in zip(boxes, cols):
            c = label2corners(b[None])[0][:4][:, [0, 2]]
            dr.polygon([X(*q) for q in c], outline=col, width=w)
    dr.polygon([X(0, 0), X(-1.2, -1.4), X(1.2, -1.4)], fill=INK)

chosen = json.load(open(imgs / 'chosen.json'))
out.mkdir(parents=True, exist_ok=True); log = []
with h5py.File(root / 'data/project2/project2_val.h5', 'r') as f:
    for i, c in enumerate(chosen):
        g = f[c['frame']]; t, ev = gt(g); pts = g['xyz'][()]
        p, s = read_pred(preds / f"{c['frame']}.txt"); o = np.argsort(-s); p, s = p[o], s[o]
        keep = s >= THR; p = p[keep]; st, tmatch = match(p, t, ev)
        gcol = [GT if m else (MISS if e else IGN) for m, e in zip(tmatch, ev)]
        pcol = [PRED if x != 0 else FP for x in st]
        im = Image.open(imgs / f"{c['kitti']}.png").convert('RGB'); sc = W / im.width
        im = im.resize((W, round(im.height * sc)), Image.LANCZOS)
        canvas = Image.new('RGB', (W, H), BG); canvas.paste(im, (0, 0))
        dr = ImageDraw.Draw(canvas); P = calib(c['kitti'])
        for b, col in zip(t, gcol): draw_box3d(dr, P, b, col, 2 if col != IGN else 1, sc)
        for b, col in zip(p, pcol): draw_box3d(dr, P, b, col, 3, sc)
        y0 = IH + 8
        dr.line([(0, IH), (W, IH)], fill=LINE)
        bh = H - y0 - 14; bw = round(bh * 50 / 45)
        bev(dr, 24, y0 + 4, bw, bh, pts, gcol, t, pcol, p)
        tx = 24 + bw + 56
        dr.text((tx, y0 + 10), 'LiDAR-only 3D car detection on KITTI', font=F(22, True), fill=INK)
        dr.text((tx, y0 + 42), f"Validation scene {i + 1} / {len(chosen)}   ·   KITTI frame {c['kitti']}", font=F(15), fill=INK2)
        n_tp, n_gt, n_fp = int((st == 1).sum()), int(ev.sum()), int((st == 0).sum())
        dr.text((tx, y0 + 84), f'{n_tp} / {n_gt}', font=F(46, True), fill=INK)
        dr.text((tx + 190, y0 + 88), 'evaluated cars found', font=F(17), fill=INK2)
        dr.text((tx + 190, y0 + 110), f'3D IoU ≥ 0.5   ·   {n_fp} extra detection{"s" if n_fp != 1 else ""}', font=F(15), fill=INK2)
        ly = y0 + 150
        for col, lab in [(PRED, 'detection'), (GT, 'ground truth, found'), (FP, 'detection, no match'), (MISS, 'ground truth, missed'), (IGN, 'too occluded / small: not evaluated')]:
            dr.rectangle([tx, ly + 4, tx + 18, ly + 16], outline=col, width=3); dr.text((tx + 28, ly), lab, font=F(15), fill=INK); ly += 23
        dr.text((tx, H - 44), 'The detector sees only the LiDAR scan. The camera image is shown', font=F(13), fill=INK2)
        dr.text((tx, H - 26), 'for context; boxes are projected with the KITTI calibration.', font=F(13), fill=INK2)
        canvas.save(out / f'{i:03d}.png')
        log.append({**c, 'gt_cars': n_gt, 'found': n_tp, 'extra': n_fp})
json.dump({'threshold': THR, 'scenes': log}, open(out / 'log.json', 'w'), indent=1)
print(sum(x['found'] for x in log), '/', sum(x['gt_cars'] for x in log), 'found;', sum(x['extra'] for x in log), 'extra')
