"""PostgreSQL (RDS) in production, SQLite locally and in tests.

Tables
* checks    — one row per check: masked text, label, scores, LLM explanation, tool calls.
* llm_cache — LLM explanation per normalised masked text, so a repeated forward
              never goes to the LLM twice.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import (JSON, Boolean, Column, DateTime, Float, Integer, String, Text,
                        create_engine, func, select)
from sqlalchemy.orm import Session, declarative_base
from sqlalchemy.pool import StaticPool

from app.labels import LABELS

Base = declarative_base()


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Check(Base):
    __tablename__ = "checks"
    id = Column(Integer, primary_key=True, autoincrement=True)
    created_at = Column(DateTime, default=_now, index=True, nullable=False)
    text_hash = Column(String(64), index=True, nullable=False)
    masked_text = Column(Text, nullable=False)
    language = Column(String(16), nullable=False)
    label = Column(String(32), index=True, nullable=False)
    confidence = Column(Float, nullable=False)
    probabilities = Column(JSON, nullable=False)
    llm_label = Column(String(32))
    llm_used = Column(Boolean, nullable=False)
    uncertain = Column(Boolean, nullable=False)
    cached = Column(Boolean, nullable=False)
    red_flags = Column(JSON, nullable=False)
    summary = Column(Text, nullable=False)
    tool_calls = Column(JSON, nullable=False)
    latency_ms = Column(Float, nullable=False)


class LlmCache(Base):
    __tablename__ = "llm_cache"
    text_hash = Column(String(64), primary_key=True)
    label = Column(String(32), nullable=False)
    response = Column(JSON, nullable=False)
    model_id = Column(String(128), nullable=False)
    created_at = Column(DateTime, default=_now, nullable=False)


def _row(obj):
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}


class Database:
    def __init__(self, url: str):
        kwargs = {}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if url in ("sqlite://", "sqlite:///:memory:"):
                kwargs["poolclass"] = StaticPool
        else:
            kwargs["pool_pre_ping"] = True
        self.engine = create_engine(url, **kwargs)
        Base.metadata.create_all(self.engine)

    def add_check(self, **fields) -> int:
        with Session(self.engine) as s:
            row = Check(**fields)
            s.add(row)
            s.commit()
            return row.id

    def get_check(self, check_id: int):
        with Session(self.engine) as s:
            row = s.get(Check, check_id)
            return _row(row) if row else None

    def get_cache(self, text_hash: str):
        with Session(self.engine) as s:
            row = s.get(LlmCache, text_hash)
            return _row(row) if row else None

    def put_cache(self, text_hash: str, label: str, response: dict, model_id: str) -> None:
        with Session(self.engine) as s:
            s.merge(LlmCache(text_hash=text_hash, label=label, response=response,
                             model_id=model_id, created_at=_now()))
            s.commit()

    def counts_by_label(self) -> dict:
        with Session(self.engine) as s:
            rows = s.execute(select(Check.label, func.count()).group_by(Check.label)).all()
        counts = {l: 0 for l in LABELS}
        counts.update({label: n for label, n in rows})
        return counts

    def counts_since(self, days: int) -> dict:
        since = _now() - timedelta(days=days)
        with Session(self.engine) as s:
            rows = s.execute(select(Check.label, func.count())
                             .where(Check.created_at >= since).group_by(Check.label)).all()
        counts = {l: 0 for l in LABELS}
        counts.update({label: n for label, n in rows})
        return counts

    def report_counts(self, label: str, days: int = 30) -> dict:
        since = _now() - timedelta(days=days)
        with Session(self.engine) as s:
            total = s.scalar(select(func.count()).where(Check.label == label))
            recent = s.scalar(select(func.count()).where(Check.label == label,
                                                         Check.created_at >= since))
        return {f"last_{days}_days": recent, "all_time": total}
