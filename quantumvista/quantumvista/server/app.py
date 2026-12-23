"""Local JSON API for the checked engines.

Safety rules, enforced here and tested in tests/test_server.py:
  * every /api request except /api/health needs the token printed at start-up (header x-quantumvista-token);
  * the Host header must name this machine (no DNS rebinding);
  * requests that change something must come from this server's own origin;
  * no CORS headers, so other websites cannot read the answers;
  * no answer contains a file path.
"""

from __future__ import annotations

import hmac
import secrets
from pathlib import Path
from typing import Literal, Optional, Tuple

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from ..native import NativeError
from ..qec import evaluate_surface_code_threshold
from ..runner import ENGINES, run_qasm
from ..simulators.cpp_engine import cpp_core_info
from ..verticals.shor_ecdlp import run_shor_ecdlp
from ..verticals.spin_models import lowest_levels

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}
TOKEN_HEADER = "x-quantumvista-token"
ABOUT = ("This is the QuantumVista local API; the web page is https://johnson-durui.github.io/QuantumVista-QShield/ "
         "and the endpoints are GET /api/health and POST /api/circuit/run, /api/shor, /api/qec/surface-code and "
         "/api/spin-chain, each POST with the header x-quantumvista-token printed at start-up.\n")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Noise(Strict):
    gate_1q_error: float = 0.001
    gate_2q_error: float = 0.01
    t1_us: float = 120.0
    t2_us: float = 80.0
    gate_1q_ns: float = 32.0
    gate_2q_ns: float = 160.0
    readout_error: float = 0.0


class CircuitRun(Strict):
    qasm: str = Field(..., max_length=200_000)
    engine: Literal[ENGINES] = "statevector"  # type: ignore[valid-type]
    shots: int = Field(0, ge=0, le=1_000_000)
    seed: int = Field(2026, ge=0, le=2**32 - 1)
    chi_max: int = Field(32, ge=2, le=512)
    noise: Optional[Noise] = None


class Shor(Strict):
    p: int = Field(13, ge=5, le=1021)
    a: int = 0
    b: int = 7
    g: Optional[Tuple[int, int]] = None
    register_bits: int = Field(4, ge=1, le=9)
    secret_d: Optional[int] = None
    public_key: Optional[Tuple[int, int]] = None
    runs: int = Field(20, ge=0, le=1000)
    seed: int = Field(2026, ge=0, le=2**32 - 1)


class SurfaceCode(Strict):
    distance: int = Field(5, ge=3, le=15)
    p: float = Field(0.05, gt=0.0, lt=0.5)
    trials: int = Field(5000, ge=100, le=100_000)
    seed: int = Field(2026, ge=0, le=2**31 - 1)


class SpinChain(Strict):
    n: int = Field(12, ge=5, le=16)
    jxy: float = 0.5
    jz: float = 0.75
    j2z: float = 0.25
    hx: float = 0.45


def create_app(host: str = "127.0.0.1", port: int = 8765, token: Optional[str] = None,
               web_dir: Optional[Path] = None) -> Tuple[FastAPI, str]:
    """The app and its token. Raises NativeCoreUnavailable if the native library is missing."""
    token = token or secrets.token_urlsafe(24)
    core = cpp_core_info()
    web = WEB_DIR if web_dir is None else Path(web_dir)
    allowed_hosts = LOOPBACK | {host}
    allowed_origins = {f"http://{h}:{port}" for h in ("127.0.0.1", "localhost", "[::1]", host)}
    app = FastAPI(title="QuantumVista local API", version=__version__, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host_header = request.headers.get("host", "")
        name = host_header.split("]")[0] + "]" if host_header.startswith("[") else host_header.rsplit(":", 1)[0]
        if name not in allowed_hosts:
            return JSONResponse({"error": "unknown host"}, status_code=400)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin is not None and origin not in allowed_origins:
                return JSONResponse({"error": "cross-origin request refused"}, status_code=403)
        path = request.url.path
        if path.startswith("/api/") and path != "/api/health":
            given = request.headers.get(TOKEN_HEADER, "")
            if not hmac.compare_digest(given.encode(), token.encode()):
                return JSONResponse({"error": f"missing or wrong {TOKEN_HEADER}: use the token printed at start-up"},
                                    status_code=401)
        response: Response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(ValueError)
    async def value_error(_req: Request, exc: ValueError):
        return JSONResponse({"error": str(exc)}, status_code=400)

    @app.exception_handler(NativeError)
    async def native_error(_req: Request, exc: NativeError):
        return JSONResponse({"error": str(exc)}, status_code=400)

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "native_core": core["engine_version"]}

    # Plain `def` endpoints run in a thread pool, off the event loop.
    @app.post("/api/circuit/run")
    def circuit_run(req: CircuitRun) -> dict:
        return run_qasm(req.qasm, req.engine, req.shots, req.seed, req.chi_max,
                        req.noise.model_dump() if req.noise else None)

    @app.post("/api/shor")
    def shor(req: Shor) -> dict:
        if (req.secret_d is None) == (req.public_key is None):
            raise ValueError("give either secret_d or public_key")
        out = run_shor_ecdlp(req.p, req.a, req.b, req.g, req.secret_d, req.register_bits, req.runs, req.seed,
                             public_key=req.public_key)
        out.pop("probability_map")
        return out

    @app.post("/api/qec/surface-code")
    def surface_code(req: SurfaceCode) -> dict:
        if req.distance % 2 == 0:
            raise ValueError("the distance must be odd")
        study = evaluate_surface_code_threshold([req.distance], [req.p], req.trials, req.seed)
        curve = study.pop("curves")[0]
        return {**{k: v for k, v in study.items() if k != "physical_error_rates"}, "distance": curve["distance"],
                "physical_qubits": curve["physical_qubits"], **curve["points"][0]}

    @app.post("/api/spin-chain")
    def spin_chain(req: SpinChain) -> dict:
        out = lowest_levels("heisenberg_chain", **req.model_dump())
        out["hamiltonian"] = ("periodic chain: jxy (XX + YY) + jz ZZ on neighbours, j2z ZZ on second neighbours, "
                              "-hx X on every site")
        out["parameters"] = req.model_dump()
        return out

    @app.get("/{path:path}", include_in_schema=False)
    def static(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "no such API")
        if not (web / "index.html").is_file():
            if path == "":
                return PlainTextResponse(ABOUT)
            return JSONResponse({"error": "not found"}, status_code=404)
        target = (web / (path or "index.html")).resolve()
        try:
            target.relative_to(web.resolve())
        except ValueError:
            return JSONResponse({"error": "not found"}, status_code=404)
        return FileResponse(target if target.is_file() else web / "index.html")

    return app, token
