from typing import Annotated

from fastapi import Depends, Request

from app.analyze.service import AnalyzeService
from app.attack.knowledge_base import KnowledgeBase
from app.search.service import SearchService


def get_knowledge_base(request: Request) -> KnowledgeBase:
    return request.app.state.services.knowledge_base


def get_search_service(request: Request) -> SearchService:
    return request.app.state.services.search


def get_analyze_service(request: Request) -> AnalyzeService:
    return request.app.state.services.analyze


KnowledgeBaseDep = Annotated[KnowledgeBase, Depends(get_knowledge_base)]
SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]
AnalyzeServiceDep = Annotated[AnalyzeService, Depends(get_analyze_service)]
