"""Desk interface server: a small local web app (FastAPI) around the pipeline.

    asd-director ui --sessions sessions/        # then open http://127.0.0.1:8765
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Optional

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from ..director.base import Shot
from ..export import write_edl, write_otio, write_shots_csv
from .data import Jobs, SessionData, discover


def _finite(x: Any) -> Any:
    """NaN/inf (e.g. the AP of a person who never speaks in a short excerpt) are not valid JSON: send null."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _finite(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_finite(v) for v in x]
    if hasattr(x, "item") and getattr(x, "ndim", 1) == 0:   # numpy scalars
        return _finite(x.item())
    return x


class SafeJSONResponse(JSONResponse):
    def render(self, content: Any) -> bytes:
        return json.dumps(_finite(content), ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")

STATIC = Path(__file__).parent / "static"


def create_app(sessions_root: str | Path) -> FastAPI:
    root = Path(sessions_root).resolve()
    app = FastAPI(title="ASD-Director", docs_url=None, redoc_url=None, default_response_class=SafeJSONResponse)
    state = {"sessions": discover(root)}
    jobs = Jobs()

    def get(sid: str) -> SessionData:
        if sid not in state["sessions"]:
            state["sessions"] = discover(root)
        s = state["sessions"].get(sid)
        if s is None:
            raise HTTPException(404, f"unknown session {sid}")
        return s

    def need_analysis(s: SessionData) -> None:
        if not s.analysed:
            raise HTTPException(409, "session not analysed yet")

    @app.get("/api/sessions")
    def sessions():
        state["sessions"] = discover(root)
        return [s.summary() for s in state["sessions"].values()]

    @app.get("/api/sessions/{sid}")
    def meta(sid: str):
        return get(sid).meta()

    @app.get("/api/sessions/{sid}/series")
    def series(sid: str):
        s = get(sid)
        need_analysis(s)
        return s.series()

    @app.get("/api/sessions/{sid}/faces/{cam}")
    def faces(sid: str, cam: str):
        s = get(sid)
        need_analysis(s)
        return s.faces(cam)

    @app.post("/api/sessions/{sid}/direct")
    def run_director(sid: str, body: dict = Body(default={})):
        s = get(sid)
        need_analysis(s)
        return s.run_director(body.get("params", {}), body.get("source", "fused"), body.get("visual_weight"))

    @app.get("/api/sessions/{sid}/oracle")
    def oracle(sid: str):
        s = get(sid)
        need_analysis(s)
        return {"shots": s.oracle_payload()}

    @app.get("/api/sessions/{sid}/benchmark")
    def benchmark(sid: str):
        s = get(sid)
        need_analysis(s)
        return {"rows": s.benchmark()}

    @app.post("/api/sessions/{sid}/analyse")
    def start_analysis(sid: str):
        s = get(sid)
        return jobs.start(s, on_done=lambda: None)

    @app.get("/api/jobs/{sid}")
    def job(sid: str):
        j = jobs.jobs.get(sid)
        if not j:
            return {"state": "none"}
        return {k: v for k, v in j.items() if k != "log"} | {"log": j["log"][-6:]}

    @app.post("/api/sessions/{sid}/export/{kind}")
    def export(sid: str, kind: str, body: dict = Body(default={})):
        s = get(sid)
        need_analysis(s)
        shots = [Shot(x["camera"], int(x["start"]), int(x["end"])) for x in body.get("shots", [])]
        if not shots:
            raise HTTPException(400, "no shots")
        a = s.analysis()
        exp = s.out / "export"
        exp.mkdir(parents=True, exist_ok=True)
        if kind == "edl":
            p = write_edl(shots, s.cfg, a["offsets"], exp / f"{s.id}.edl")
            media = "text/plain"
        elif kind == "otio":
            p = write_otio(shots, s.cfg, a["offsets"], a["durations"], a["n_frames"], exp / f"{s.id}.otio")
            media = "application/json"
        elif kind == "csv":
            p = write_shots_csv(shots, s.cfg, a["offsets"], exp / f"{s.id}_shots.csv")
            media = "text/csv"
        else:
            raise HTTPException(400, f"unknown export {kind}")
        return FileResponse(p, media_type=media, filename=Path(p).name)

    @app.get("/media/{sid}/{path:path}")
    def media(sid: str, path: str):
        s = get(sid)
        rel = Path(path)
        if rel.is_absolute() or ".." in rel.parts:
            raise HTTPException(404)
        f = s.folder / rel
        if not f.is_file():
            raise HTTPException(404)
        return FileResponse(f)

    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app


def serve(sessions_root: str | Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    import threading
    import webbrowser

    import uvicorn
    app = create_app(sessions_root)
    url = f"http://{host}:{port}"
    print(f"ASD-Director desk on {url}  (sessions: {Path(sessions_root).resolve()})", flush=True)
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
