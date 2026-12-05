"""Składanie serwisu przy starcie: dane ATT&CK -> model -> indeksy -> wyszukiwarka -> LLM."""

import logging
from dataclasses import dataclass
from pathlib import Path

from app.analyze.service import AnalyzeService
from app.attack.knowledge_base import KnowledgeBase
from app.attack.parser import load_knowledge_base
from app.attack.source import bundle_path
from app.core.config import Settings
from app.llm.base import LLMClient
from app.search.documents import asset_documents, technique_documents
from app.search.embedder import Embedder, SentenceTransformerEmbedder
from app.search.index import build_index
from app.search.service import SearchService

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Services:
    knowledge_base: KnowledgeBase
    search: SearchService
    analyze: AnalyzeService


def build_services(
    knowledge_base: KnowledgeBase,
    embedder: Embedder,
    index_dir: Path | None,
    llm: LLMClient | None = None,
    include_procedures: bool = True,
    asset_candidates: int = 3,
    llm_candidates: int = 20,
    query_expansion: bool = True,
) -> Services:
    technique_index = build_index(
        "techniques",
        technique_documents(knowledge_base, include_procedures),
        embedder,
        index_dir,
    )
    asset_index = build_index("assets", asset_documents(knowledge_base), embedder, index_dir)
    search = SearchService(knowledge_base, embedder, technique_index, asset_index, asset_candidates)
    analyze = AnalyzeService(knowledge_base, search, llm, llm_candidates, query_expansion)
    return Services(knowledge_base=knowledge_base, search=search, analyze=analyze)


def build_llm(settings: Settings) -> LLMClient | None:
    if settings.gemini_api_key is None:
        logger.info("LLM wyłączony: brak RAG_GEMINI_API_KEY, /api/analyze zwróci same wyniki")
        return None
    from app.llm.gemini import GeminiClient, create_client

    client = create_client(settings.gemini_api_key.get_secret_value(), settings.gemini_timeout_s)
    logger.info(
        "LLM: Gemini %s, wzbogacanie opisu: %s",
        settings.gemini_model,
        "włączone" if settings.query_expansion else "wyłączone",
    )
    return GeminiClient(client, settings.gemini_model)


def build_services_from_settings(settings: Settings) -> Services:
    knowledge_base = load_knowledge_base(
        bundle_path(settings.data_dir, settings.attack_version), settings.attack_version
    )
    info = knowledge_base.info
    logger.info(
        "ATT&CK for ICS %s: %d technik, %d podtechnik, %d assetów, %d mitygacji",
        info.version,
        info.techniques,
        info.subtechniques,
        info.assets,
        info.mitigations,
    )
    embedder = SentenceTransformerEmbedder(
        model_name=settings.embedding_model,
        revision=settings.embedding_revision,
        device=settings.embedding_device,
        max_seq_length=settings.embedding_max_seq_length,
    )
    return build_services(
        knowledge_base,
        embedder,
        settings.index_dir,
        llm=build_llm(settings),
        include_procedures=settings.include_procedures,
        asset_candidates=settings.asset_candidates,
        llm_candidates=settings.llm_candidates,
        query_expansion=settings.query_expansion,
    )
