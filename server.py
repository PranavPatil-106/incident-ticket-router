"""Local web server: JSON API plus the built React app in web/dist."""
import json
import threading
import zipfile
from pathlib import Path

import pandas as pd
import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from src.analysis import issues, overview
from src.config import CONFIDENCE_THRESHOLD, MIN_GROUP_SIZE, MODEL_DIR
from src.importer import prepare, read_table, save
from src.predict import predict
from src.report import build_report, excel_report
from src.similar import similar_tickets
from src.train import MODEL_NAMES, select_model, train

WEB_DIR = Path(__file__).resolve().parent / "web" / "dist"
# Training rewrites the model files, so nothing may read them at the same time.
LOCK = threading.Lock()


def _locked(function, *args):
    with LOCK:
        return function(*args)


def _status() -> dict:
    comparison_path = MODEL_DIR / "comparison.json"
    if not comparison_path.is_file():
        return {"trained": False, "models": [], "history": []}
    models = [
        {
            "name": name,
            "method": "embeddings" if name == "Sentence Embeddings" else "tfidf",
            **{key: report[key] for key in ("accuracy", "macro_f1", "thresholds")},
        }
        for name in MODEL_NAMES
        for report in [build_report(name)]
    ]
    history = pd.read_csv(MODEL_DIR / "history.csv").tail(20)
    return {
        "trained": True,
        "active": json.loads(comparison_path.read_text(encoding="utf-8"))["active_model"],
        "models": models,
        "history": history.to_dict("records")[::-1],
    }


async def status(request):
    result = await run_in_threadpool(_locked, _status)
    defaults = {"threshold": CONFIDENCE_THRESHOLD, "min_group_size": MIN_GROUP_SIZE}
    return JSONResponse(result | {"defaults": defaults})


async def predict_one(request):
    body = await request.json()
    text = str(body.get("text", "")).strip()
    if not text:
        raise ValueError("Enter a ticket description.")

    def run():
        return [
            {"model": name, "predictions": predict([text], name, 3)[0]}
            for name in body["models"]
        ]

    return JSONResponse(await run_in_threadpool(_locked, run))


async def similar(request):
    body = await request.json()
    return JSONResponse(await run_in_threadpool(_locked, similar_tickets, str(body["text"])))


def _read_upload(content: bytes, filename: str) -> list[str]:
    frame = read_table(content, filename)
    for column in frame.columns:
        if str(column).strip().lower() in {"description", "short description"}:
            texts = frame[column].fillna("").str.strip()
            if not texts.ne("").any():
                raise ValueError("The file has no ticket descriptions.")
            return texts[texts.ne("")].tolist()
    raise ValueError("The file needs a 'Description' or 'Short description' column.")


async def predict_batch(request):
    """Body is the raw file; its name and the models come from the query string."""
    content = await request.body()
    filename = request.query_params.get("filename", "")
    names = request.query_params.getlist("model")

    def run():
        texts = _read_upload(content, filename)
        results = {name: predict(texts, name) for name in names}
        return [
            {
                "description": text,
                "results": {name: rows[index][0] for name, rows in results.items()},
            }
            for index, text in enumerate(texts)
        ]

    return JSONResponse(await run_in_threadpool(_locked, run))


async def import_tickets(request):
    """Takes both monthly files. Only POST /api/import saves; preview never does."""
    async with request.form() as form:
        files = [form.get("incidents"), form.get("reassigned")]
        if not all(isinstance(file, UploadFile) for file in files):
            raise ValueError("Choose both files: the incident list and the reassigned list.")
        uploads = [(await file.read(), file.filename) for file in files]
    saving = request.url.path == "/api/import"

    def run():
        data, summary = prepare(*uploads)
        return {"saved": save(data), "kept": len(data)} if saving else summary

    return JSONResponse(await run_in_threadpool(_locked, run))


async def analysis(request):
    month = request.query_params.get("month", "")
    function = issues if request.url.path.endswith("/issues") else overview
    return JSONResponse(await run_in_threadpool(_locked, function, month))


async def train_models(request):
    size = int((await request.json())["min_group_size"])
    if not 5 <= size <= 50:
        raise ValueError("Minimum team size must be between 5 and 50.")
    await run_in_threadpool(_locked, lambda: train(min_group_size=size))
    return await status(request)


async def activate(request):
    name = (await request.json())["model"]
    await run_in_threadpool(_locked, select_model, name)
    return await status(request)


async def report(request):
    name = request.query_params["model"]
    return JSONResponse(await run_in_threadpool(_locked, build_report, name))


async def report_excel(request):
    name = request.query_params["model"]
    return Response(
        await run_in_threadpool(_locked, excel_report, name),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="ticket_model_report.xlsx"'},
    )


def _error(request, error):
    if isinstance(error, KeyError):
        error = f"Missing value: {error}"
    elif isinstance(error, zipfile.BadZipFile):
        error = "That file is not a valid .xlsx workbook."
    return JSONResponse({"error": str(error)}, status_code=400)


app = Starlette(
    routes=[
        Route("/api/status", status),
        Route("/api/predict", predict_one, methods=["POST"]),
        Route("/api/similar", similar, methods=["POST"]),
        Route("/api/predict/batch", predict_batch, methods=["POST"]),
        Route("/api/import/preview", import_tickets, methods=["POST"]),
        Route("/api/import", import_tickets, methods=["POST"]),
        Route("/api/analysis", analysis),
        Route("/api/analysis/issues", analysis),
        Route("/api/train", train_models, methods=["POST"]),
        Route("/api/activate", activate, methods=["POST"]),
        Route("/api/report", report),
        Route("/api/report.xlsx", report_excel),
        Mount("/", StaticFiles(directory=WEB_DIR, html=True, check_dir=False)),
    ],
    # Rejects other hostnames, so a website cannot reach this API via DNS tricks.
    middleware=[
        Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    ],
    exception_handlers={
        kind: _error for kind in (ValueError, OSError, KeyError, zipfile.BadZipFile)
    },
)

if __name__ == "__main__":
    if not (WEB_DIR / "index.html").is_file():
        raise SystemExit("Build the UI first: cd web; npm.cmd install; npm.cmd run build")
    print("Ticket Router: http://localhost:8000", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
