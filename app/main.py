import logging
import os
import sys
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

# Must be set before numpy/onnxruntime are imported.
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
             "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.encoders import jsonable_encoder  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402

from config import api_settings, path_settings  # noqa: E402


def _setup_logging() -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    try:
        os.makedirs(path_settings.logfolder, exist_ok=True)
        handlers.append(RotatingFileHandler(
            os.path.join(path_settings.logfolder, "app.log"),
            maxBytes=5_000_000, backupCount=3, encoding="utf-8",
        ))
    except OSError:
        pass  # read-only filesystem: stdout only
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(name)s - %(message)s",
        handlers=handlers,
    )


_setup_logging()

from routers import route, websocket  # noqa: E402
from services import container  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Fail fast: connect to MongoDB and load model + gallery before serving."""
    container.get_engine()
    yield
    container.shutdown()


app = FastAPI(
    title=api_settings.app_name,
    description=api_settings.description,
    version=api_settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in api_settings.cors_origins.split(",")],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Report invalid requests as 400, like every other client error of the service."""
    return JSONResponse(status_code=400, content={"detail": jsonable_encoder(exc.errors())})


app.include_router(route.public_router)
app.include_router(route.router)
app.include_router(websocket.router)


if __name__ == "__main__":
    import uvicorn

    tls = {}
    if api_settings.use_https or "https" in sys.argv:
        tls = {"ssl_keyfile": api_settings.keypath, "ssl_certfile": api_settings.certpath}
    uvicorn.run(app, host=api_settings.host, port=api_settings.port, **tls)
