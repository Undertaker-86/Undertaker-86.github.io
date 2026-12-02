"""Pick evenly spaced val frames with >= MIN cars (chosen before looking at predictions), fetch their KITTI images by HTTP range."""
import h5py, json, sys, io, zipfile, urllib.request
from pathlib import Path
h5, mapping, outdir, n, mincars = sys.argv[1], json.load(open(sys.argv[2])), Path(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
URL = 'https://s3.eu-central-1.amazonaws.com/avg-kitti/data_object_image_2.zip'
with h5py.File(h5, 'r') as f:
    elig = sorted((mapping[k], k) for k in mapping if f[k]['target'].shape[0] >= mincars)
step = len(elig) / n
chosen = [elig[int(i * step + step / 2)] for i in range(n)]
class R(io.RawIOBase):
    def __init__(s):
        s.pos = 0; s.size = int(urllib.request.urlopen(urllib.request.Request(URL, method='HEAD')).headers['Content-Length'])
    def seekable(s): return True
    def readable(s): return True
    def tell(s): return s.pos
    def seek(s, o, w=0):
        s.pos = o if w == 0 else s.pos + o if w == 1 else s.size + o; return s.pos
    def readinto(s, b):
        if s.pos >= s.size: return 0
        end = min(s.pos + len(b), s.size) - 1
        d = urllib.request.urlopen(urllib.request.Request(URL, headers={'Range': f'bytes={s.pos}-{end}'})).read()
        b[:len(d)] = d; s.pos += len(d); return len(d)
z = zipfile.ZipFile(io.BufferedReader(R(), 1 << 20))
outdir.mkdir(parents=True, exist_ok=True)
for kid, frame in chosen:
    (outdir / f'{kid}.png').write_bytes(z.read(f'training/image_2/{kid}.png'))
json.dump([{'kitti': kid, 'frame': fr} for kid, fr in chosen], open(outdir / 'chosen.json', 'w'), indent=1)
print(len(elig), 'eligible;', len(chosen), 'fetched')
