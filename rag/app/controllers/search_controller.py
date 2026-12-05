from fastapi import APIRouter

from app.dependencies import SearchServiceDep
from app.search.schemas import SearchRequest, SearchResponse

router = APIRouter(prefix="/search", tags=["search"])


@router.post("", summary="Techniki ATT&CK pasujące do opisu komponentu, zagrożenia lub incydentu")
def search(service: SearchServiceDep, request: SearchRequest) -> SearchResponse:
    return service.search(request)
