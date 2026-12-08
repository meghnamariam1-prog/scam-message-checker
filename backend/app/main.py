"""FastAPI app. Run with:  uvicorn app.main:create_app --factory --app-dir backend"""

import logging
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from app.agent import run_agent
from app.config import Settings
from app.db import Database
from app.dburl import resolve_database_url

log = logging.getLogger(__name__)
_UNSET = object()
MAX_TEXT_CHARS = 2000


class CheckRequest(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                           max_length=MAX_TEXT_CHARS)]


def _load_classifier(settings: Settings):
    from app.classifier import OnnxClassifier
    from app.model_store import download_model, model_present

    try:
        if not model_present(settings.model_dir) and settings.model_s3_uri:
            download_model(settings.model_s3_uri, settings.model_dir, settings.aws_region)
        return OnnxClassifier.from_dir(settings.model_dir)
    except Exception:
        log.exception("Classifier not loaded from %s", settings.model_dir)
        return None


def _load_llm(settings: Settings):
    if settings.llm_provider != "bedrock":
        return None
    from app.llm import BedrockLLM
    return BedrockLLM(settings.bedrock_model_id, settings.aws_region)


def create_app(classifier=_UNSET, llm=_UNSET, database_url=None, static_dir=None) -> FastAPI:
    settings = Settings.from_env()
    app = FastAPI(title="Scam Message Checker", version="0.1.0")
    app.state.classifier = _load_classifier(settings) if classifier is _UNSET else classifier
    app.state.llm = _load_llm(settings) if llm is _UNSET else llm
    app.state.db = Database(database_url or resolve_database_url())

    @app.get("/api/health")
    def health(request: Request):
        s = request.app.state
        return {"status": "ok", "model_loaded": s.classifier is not None,
                "llm_enabled": s.llm is not None}

    @app.post("/api/check")
    def check(body: CheckRequest, request: Request):
        s = request.app.state
        if s.classifier is None:
            raise HTTPException(503, "Classifier model is not loaded")
        return run_agent(body.text, s.classifier, s.llm, s.db)

    @app.get("/api/stats")
    def stats(request: Request):
        by_label = request.app.state.db.counts_by_label()
        return {"total_checks": sum(by_label.values()), "by_label": by_label}

    static = Path(static_dir or settings.static_dir)
    if static.is_dir():
        app.mount("/", StaticFiles(directory=static, html=True), name="static")
    return app
