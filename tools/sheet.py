"""Montáž snímků ke kritice: mřížka s popisky (jeden obrázek místo osmi)."""
import json, sys
import cv2
import numpy as np

shots = json.load(open(sys.argv[1]))['shots']
out = sys.argv[2]
cols = int(sys.argv[3]) if len(sys.argv) > 3 else 3
cell = int(sys.argv[4]) if len(sys.argv) > 4 else 520
ims = []
for s in shots:
    im = cv2.imread(s['file'])
    h, w = im.shape[:2]
    sc = cell / max(h, w)
    im = cv2.resize(im, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_AREA)
    pad = np.zeros((cell, cell, 3), np.uint8)
    pad[:im.shape[0], :im.shape[1]] = im
    cv2.putText(pad, s['name'], (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
    ims.append(pad)
while len(ims) % cols:
    ims.append(np.zeros((cell, cell, 3), np.uint8))
rows = [np.hstack(ims[i:i + cols]) for i in range(0, len(ims), cols)]
cv2.imwrite(out, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85])
