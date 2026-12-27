"""Optional Hugging Face + FAISS semantic retrieval adapter.

Disabled by default (ENABLE_SEMANTIC_SEARCH=false) so core planning never
requires heavyweight PyTorch/FAISS dependencies.
"""

import logging
from typing import Dict, List

from app.config import Settings

logger = logging.getLogger(__name__)


class OptionalSemanticSearch:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.enabled = False
        self._reason = "Disabled via ENABLE_SEMANTIC_SEARCH=false."

        if settings.enable_semantic_search:
            try:
                import faiss  # noqa: F401
                import sentence_transformers  # noqa: F401

                self.enabled = True
                self._reason = f"Enabled using {settings.hf_embedding_model}."
            except ImportError:
                self.enabled = False
                self._reason = (
                    "ENABLE_SEMANTIC_SEARCH=true, but optional packages "
                    "(sentence-transformers, faiss-cpu) are not installed."
                )
                logger.info(self._reason)

    @property
    def status_reason(self) -> str:
        return self._reason

    def search_similar_tasks(self, _query: str, _tasks: List[Dict]) -> List[Dict]:
        if not self.enabled:
            return []
        return []
