"""Speed of the ASD networks on this machine: milliseconds per face-frame (25 fps video, 3 temporal windows).

    python tools/bench_asd.py            # LR-ASD and Light-ASD, 30 s of synthetic input each
"""
import time

import numpy as np
import torch

from asd_director.asd import ASDScorer

if __name__ == "__main__":
    faces = (np.random.rand(750, 112, 112) * 255).astype(np.uint8)
    audio = (np.random.randn(16000 * 30) * 1000).astype(np.int16)
    for model in ("lr_asd", "light_asd"):
        sc = ASDScorer(model, "talkset", durations=(1, 2, 4))
        sc.score_track(faces[:100], audio[:16000 * 4])  # warm-up
        t = time.time()
        sc.score_track(faces, audio)
        print(f"{model}: {1000 * (time.time() - t) / len(faces):.1f} ms per face-frame on {sc.device} "
              f"({torch.get_num_threads()} CPU threads)")
