"""Sovereign-LLM-Guard: serves the API and the built dashboard from one process."""

import os
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

import config
from accounts import router as accounts_router
from db import init_db
from proxy.router import router as guard_router

MAX_BODY_BYTES = 2_000_000
CSP = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Sovereign-LLM-Guard",
    description="Privacy proxy for LLM APIs: redacts personal data and blocks prompt injection.",
    version=config.APP_VERSION,
    lifespan=lifespan,
)

if config.CORS_ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ALLOWED_ORIGINS,
        allow_credentials=False,  # API keys only; the login cookie never crosses origins
        allow_methods=["POST"],
        allow_headers=["Authorization", "Content-Type"],
    )


@app.middleware("http")
async def harden(request: Request, call_next):
    length = request.headers.get("content-length", "0")
    if length.isdigit() and int(length) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "The request is too large."}, 413)
    response = await call_next(request)
    path = request.url.path
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["X-Frame-Options"] = "DENY"
    if config.PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if not path.startswith(("/docs", "/redoc")):  # those two load their UI from a CDN
        response.headers["Content-Security-Policy"] = CSP
    if path.startswith(("/api/", "/guard/", "/v1/")):
        response.headers["Cache-Control"] = "no-store"
    elif path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(_request: Request, exc: RequestValidationError):
    """A readable message, and never an echo of the input: it may hold a password."""
    first = exc.errors()[0]
    message = first["msg"].removeprefix("Value error, ")
    if first["type"] != "value_error":
        field = ".".join(str(part) for part in first["loc"][1:])
        message = f"{field}: {message}" if field else message
    return JSONResponse({"detail": message}, 422)


app.include_router(accounts_router)
app.include_router(guard_router)


@app.api_route("/health", methods=["GET", "HEAD"], include_in_schema=False)
async def health():
    return {"status": "healthy", "version": config.APP_VERSION}


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    """Static files, with index.html for every page the browser app routes itself."""
    if path.startswith(("api/", "v1/", "guard/", "assets/")):
        target = (config.FRONTEND_DIST / path).resolve()
        if not path.startswith("assets/") or not target.is_relative_to(config.FRONTEND_DIST) or not target.is_file():
            raise HTTPException(404, "Not found.")
        return FileResponse(target)
    target = (config.FRONTEND_DIST / path).resolve()
    if path and target.is_relative_to(config.FRONTEND_DIST) and target.is_file():
        return FileResponse(target)
    index = config.FRONTEND_DIST / "index.html"
    if not index.is_file():
        raise HTTPException(404, "The site is not built. Run `npm run build` in frontend/, or use `npm run dev`.")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0" if config.PRODUCTION else "127.0.0.1",
        port=int(os.getenv("PORT", "8000")),
        reload=not config.PRODUCTION,
    )
