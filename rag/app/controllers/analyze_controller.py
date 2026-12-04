from fastapi import APIRouter

from app.analyze.schemas import AnalyzeRequest, AnalyzeResponse
from app.dependencies import AnalyzeServiceDep

router = APIRouter(prefix="/analyze", tags=["analyze"])


@router.post(
    "",
    summary="Wyszukiwanie + LLM: wybrane techniki z uzasadnieniem (bez LLM: wyniki wyszukiwania)",
)
def analyze(service: AnalyzeServiceDep, request: AnalyzeRequest) -> AnalyzeResponse:
    return service.analyze(request)
