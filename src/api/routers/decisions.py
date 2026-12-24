"""Milestone 5. No tool routes can perform an external business action."""
from contextlib import contextmanager
from datetime import date
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query

from src.db.connection import DatabaseSecurityError, QueryExecutionError
from src.config import public_demo
from src.intelligence import memory
from src.intelligence.agent import AgentRequest, AgentResult, Busy, run_agent
from src.intelligence.decisions import Conversion, Display, Optimize, Ranking, convert, optimize
from src.intelligence.investigation import (
    InsufficientHistory, Investigation, InvestigationRequest, investigate,
)
from src.intelligence.replay import ReplayResult, replay


router = APIRouter(prefix="/api/v1/intelligence", tags=["Decision intelligence"])


def require_private_memory():
    if public_demo():
        raise HTTPException(403, detail="Decision memory is disabled in public demos")


@contextmanager
def guarded():
    try:
        yield
    except InsufficientHistory as exc:
        raise HTTPException(422, detail=str(exc)) from None
    except memory.StorageError:
        raise HTTPException(503, detail="Decision storage unavailable") from None
    except Busy:
        raise HTTPException(503, detail="Investigation capacity reached") from None
    except TimeoutError:
        raise HTTPException(504, detail="Investigation deadline exceeded") from None
    except (DatabaseSecurityError, QueryExecutionError):
        raise HTTPException(400, detail="Investigation data unavailable") from None


@router.post("/agent")
def plan_and_investigate(request: AgentRequest) -> AgentResult:
    with guarded():
        return run_agent(request)


@router.post("/investigate")
def run_investigation(request: InvestigationRequest) -> Investigation:
    if request.save:
        require_private_memory()
    with guarded():
        result = investigate(request)
        if request.save:
            result.memory_id = memory.remember(result)
        return result


@router.post("/optimize")
def compare_options(request: Optimize) -> Ranking:
    return optimize(request)


@router.get("/replay")
def historical_replay(cutoff: date = Query(..., ge=date(1901, 1, 1), le=date(2099, 12, 31))) -> ReplayResult:
    with guarded():
        return replay(cutoff)


@router.post("/convert")
def display_amounts(request: Conversion) -> Display:
    return convert(request)


@router.get("/memory")
def read_memory(limit: int = Query(20, ge=1, le=100)) -> list[memory.Record]:
    require_private_memory()
    with guarded():
        return memory.recent(limit)


@router.post("/memory/{memory_id}/decisions", status_code=201)
def append_decision(memory_id: UUID, request: memory.Decision) -> memory.Event:
    require_private_memory()
    with guarded():
        result = memory.record(memory_id, request)
        if result is None:
            raise HTTPException(404, detail="Investigation not found")
        return result
