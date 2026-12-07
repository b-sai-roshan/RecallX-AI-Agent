"""File discovery, text extraction, embedding, and FAISS index management."""

from indexing.embedding import EmbeddingEngine, TextChunk, chunk_text
from indexing.extractor import DocumentExtractor, ExtractionResult
from indexing.index_manager import IndexManager
from indexing.scanner import ApprovedFolderScanner, DiscoveredFile

__all__ = [
    "ApprovedFolderScanner",
    "DiscoveredFile",
    "DocumentExtractor",
    "ExtractionResult",
    "EmbeddingEngine",
    "TextChunk",
    "chunk_text",
    "IndexManager",
]
