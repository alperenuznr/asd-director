"""Audio-visual active speaker scoring with the vendored Light-ASD / LR-ASD models (MIT)."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

import numpy as np
import python_speech_features
import torch
import torch.nn as nn

WEIGHTS_DIR = Path(__file__).resolve().parents[1] / "weights"

MODELS = {
    # name: (module, weight file per variant)
    "light_asd": ("asd_director.models.light_asd", {"talkset": "light_asd_talkset.model", "ava": "light_asd_ava.model"}),
    "lr_asd": ("asd_director.models.lr_asd", {"talkset": "lr_asd_talkset.model", "ava": "lr_asd_ava.model"}),
}

ACCURATE_DURATIONS = (1, 1, 1, 2, 2, 2, 3, 3, 4, 5, 6)  # same multi-window average as the original demos
FAST_DURATIONS = (1, 2, 4)


def pick_device(device: str = "auto") -> torch.device:
    if device != "auto":
        return torch.device(device)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


class _Net(nn.Module):
    """Container whose parameter names match the released checkpoints ('model.*', 'lossAV.*')."""

    def __init__(self, module_name: str):
        super().__init__()
        import importlib
        mod_model = importlib.import_module(module_name + ".model")
        mod_loss = importlib.import_module(module_name + ".loss")
        self.model = mod_model.ASD_Model()
        self.lossAV = mod_loss.lossAV()


class ASDScorer:
    """Scores a face track: probability (0-1) that the visible face is speaking, per video frame.

    Inputs follow the original training setup: 25 fps grayscale 112x112 face crops and
    13-dim MFCC of 16 kHz audio at 100 Hz (4 audio steps per video frame).
    """

    def __init__(self, model: str = "lr_asd", variant: str = "talkset", device: str = "auto",
                 weights: str | Path | None = None, durations: Sequence[int] = ACCURATE_DURATIONS,
                 max_batch: int = 32):
        if model not in MODELS:
            raise ValueError(f"Unknown ASD model '{model}' (choose: {', '.join(MODELS)})")
        module_name, files = MODELS[model]
        weights = Path(weights) if weights else WEIGHTS_DIR / files[variant]
        self.name = f"{model}:{variant}"
        self.device = pick_device(device)
        self.net = _Net(module_name)
        state = torch.load(str(weights), map_location="cpu")
        state = {k.replace("module.", ""): v for k, v in state.items() if not k.startswith("lossV.")}
        missing, unexpected = self.net.load_state_dict(state, strict=False)
        if [m for m in missing if not m.startswith("lossV")]:
            raise RuntimeError(f"Checkpoint {weights} is missing parameters: {missing[:5]}")
        self.net.to(self.device).eval()
        self.durations = tuple(durations)
        self.max_batch = max_batch
        self.name += ":" + "-".join(str(d) for d in self.durations)

    @staticmethod
    def mfcc(audio_int16: np.ndarray, sr: int = 16000) -> np.ndarray:
        return python_speech_features.mfcc(audio_int16, sr, numcep=13, winlen=0.025, winstep=0.010)

    @torch.no_grad()
    def _forward(self, a: np.ndarray, v: np.ndarray) -> np.ndarray:
        """a: (B, 100*d, 13) MFCC, v: (B, 25*d, 112, 112) uint8 -> (B, 25*d) speaking probability."""
        ta = torch.from_numpy(a.astype(np.float32)).to(self.device)
        tv = torch.from_numpy(v.astype(np.float32)).to(self.device)
        m = self.net.model
        out = m.forward_audio_visual_backend(m.forward_audio_frontend(ta), m.forward_visual_frontend(tv))
        logits = self.net.lossAV.FC(out.squeeze(1) if out.dim() == 3 else out)
        prob = torch.softmax(logits, dim=-1)[:, 1]
        return prob.reshape(v.shape[0], v.shape[1]).cpu().numpy()

    def score_track(self, faces: np.ndarray, audio_int16: np.ndarray, sr: int = 16000) -> np.ndarray:
        """faces: (T, 112, 112) uint8 at 25 fps; audio: int16 samples covering the same span."""
        T = len(faces)
        if T == 0:
            return np.zeros(0)
        feats = self.mfcc(audio_int16, sr)
        length = min((feats.shape[0] - feats.shape[0] % 4) / 100.0, T / 25.0)
        n_v = int(round(length * 25))
        if n_v < 4:
            return np.full(T, 0.5)
        feats = feats[: n_v * 4]
        faces = faces[:n_v]
        runs = []
        for d in self.durations:
            scores = np.zeros(n_v)
            win_v = d * 25
            n_full = n_v // win_v
            # full windows, batched (at most ~400 frames per forward pass to bound memory)
            step = max(1, min(self.max_batch, 400 // win_v))
            for b0 in range(0, n_full, step):
                b1 = min(n_full, b0 + step)
                a = np.stack([feats[i * win_v * 4:(i + 1) * win_v * 4] for i in range(b0, b1)])
                v = np.stack([faces[i * win_v:(i + 1) * win_v] for i in range(b0, b1)])
                scores[b0 * win_v:b1 * win_v] = self._forward(a, v).reshape(-1)
            # tail window (shorter than d seconds)
            tail = n_v - n_full * win_v
            if tail >= 4:
                s0 = n_full * win_v
                a = feats[s0 * 4:(s0 + tail) * 4][None]
                v = faces[s0:s0 + tail][None]
                scores[s0:] = self._forward(a, v).reshape(-1)
            elif tail > 0:
                scores[n_full * win_v:] = scores[n_full * win_v - 1] if n_full else 0.5
            runs.append(scores)
        prob = np.mean(runs, axis=0)
        if n_v < T:
            prob = np.concatenate([prob, np.full(T - n_v, prob[-1])])
        return prob
