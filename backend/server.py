import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path
import time
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .database import Database
from .monitor import Monitor
from .serial_reader import ports

ROOT = Path(__file__).resolve().parents[1]
LOCAL = Path.home() / ("AppData/Local" if os.name == "nt" else ".local/share")
LABELS = ["Walking", "Sitting still", "Hand movement", "Fan running", "Door movement",
          "Doorway walk", "Empty room validation", "Continuous operation"]


class Control(BaseModel):
    action: Literal["record", "stop", "calibrate", "cancel", "sensitivity", "source", "delete"]
    generation: str
    label: str = ""
    source: str = ""
    baud: Literal[115200, 460800, 921600] = 921600
    value: int = Field(default=50, ge=0, le=100)


async def shutdown(app):
    app.state.reader.cancel()
    with suppress(asyncio.CancelledError):
        await app.state.reader
    app.state.monitor.stop(True)


async def watch(app):
    while True:
        app.state.monitor.check()
        await asyncio.sleep(.25)


@asynccontextmanager
async def lifespan(app):
    folder = Path(os.getenv("CDPR_DATA_DIR", LOCAL / "CDPR"))
    folder.mkdir(exist_ok=True, parents=True)
    app.state.db = Database(folder / "monitor.sqlite3")
    app.state.monitor = Monitor(app.state.db)
    app.state.reader = asyncio.create_task(app.state.monitor.run())
    watchdog = asyncio.create_task(watch(app))
    app.state.lock = asyncio.Lock()
    try:
        yield
    finally:
        watchdog.cancel()
        with suppress(asyncio.CancelledError):
            await watchdog
        await shutdown(app)
        app.state.db.db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


def same_origin(headers):
    return headers.get("origin") == "http://" + headers["host"]


@app.middleware("http")
async def local_only(request: Request, call_next):
    from fastapi.responses import Response
    if request.method == "POST" and not same_origin(request.headers):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "connect-src 'self' ws://127.0.0.1:* ws://localhost:*; object-src 'none'; frame-ancestors 'none'")
    return response


@app.websocket("/ws")
async def stream(ws: WebSocket):
    if not same_origin(ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    cursor, generation = 0, None
    try:
        while True:
            m = app.state.monitor
            if generation != m.generation:
                generation, cursor = m.generation, 0
            snapshot = m.snapshot(cursor)
            cursor = m.received
            await ws.send_json(snapshot)
            await asyncio.sleep(.25)
    except (WebSocketDisconnect, OSError):
        pass


@app.get("/api/options")
async def options():
    return dict(ports=await asyncio.to_thread(ports), labels=LABELS)


@app.get("/api/sessions")
async def sessions():
    m = app.state.monitor
    return dict(source=m.source, rows=m.db.sessions(m.source))


@app.get("/api/export/{session}")
async def export(session: int):
    m = app.state.monitor
    if session not in [r["id"] for r in m.db.sessions(m.source) if r["end"]]:
        raise HTTPException(404, "Recording unavailable")

    async def chunks():
        for chunk in m.db.export(m.source, session):
            yield chunk
    prefix = "simulated" if m.sim else "esp32"
    return StreamingResponse(chunks(), media_type="text/csv", headers={
        "Content-Disposition": f'attachment; filename="cdpr-{prefix}-{session}.csv"'})


@app.post("/api/control")
async def control(cmd: Control):
    async with app.state.lock:
        m = app.state.monitor
        m.check()
        if cmd.generation != m.generation:
            raise HTTPException(409, "The source changed. Try again.")
        if m.session and cmd.action != "stop":
            raise HTTPException(409, "Stop the test first.")
        if m.detector.calibration and cmd.action not in ("cancel", "source"):
            raise HTTPException(409, "Finish or cancel calibration first.")
        if cmd.action in ("record", "calibrate") and m.state == "Disconnected":
            raise HTTPException(409, "Waiting for valid CSI packets.")
        if cmd.action == "source":
            if cmd.source != "Simulator" and cmd.source not in ports():
                raise HTTPException(400, "Select a detected serial port.")
            await shutdown(app)
            app.state.monitor = Monitor(m.db, cmd.source, cmd.baud)
            app.state.reader = asyncio.create_task(app.state.monitor.run())
        elif cmd.action == "record":
            if cmd.label not in LABELS or not m.detector.baseline:
                raise HTTPException(400, "Choose a test and calibrate first.")
            m.record(cmd.label)
        elif cmd.action == "stop":
            m.stop()
        elif cmd.action == "calibrate":
            m.detector.calibrate(8 if m.sim else 300)
            m.transition("Calibrating", time.time())
        elif cmd.action == "cancel":
            m.detector.calibration = None
            m.detector.reset()
            m.transition("Uncertain" if m.frame else "Disconnected", time.time())
        elif cmd.action == "sensitivity":
            if m.detector.sensitivity != cmd.value:
                m.detector.sensitivity = cmd.value
                m.detector.gate.reset()
        elif cmd.action == "delete":
            m.db.delete(m.source)
            m.history.clear()
            m.points.clear()
            m.detector = type(m.detector)((3., -95.) if m.sim else None)
            m.generation = str(time.time_ns())
        return {"ok": True}


app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True, check_dir=False))
