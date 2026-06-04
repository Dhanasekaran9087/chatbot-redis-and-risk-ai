"""
Document chunking for RAG pipelines.

Provides multiple chunking strategies:
- Fixed size chunks
- Sentence-based chunks
- Paragraph-based chunks
- Recursive character splitting
- Semantic chunking
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional, Callable
from uuid import uuid4

from pydantic import BaseModel, Field


@dataclass
class Chunk:
    """A document chunk with metadata."""

    id: str
    content: str
    metadata: dict = field(default_factory=dict)

    # Position info
    start_index: int = 0
    end_index: int = 0
    chunk_index: int = 0

    # Source info
    source: Optional[str] = None
    page: Optional[int] = None

    def __post_init__(self):
        if not self.id:
            self.id = str(uuid4())


class ChunkerConfig(BaseModel):
    """Configuration for document chunkers."""

    chunk_size: int = Field(default=512, description="Target chunk size in characters")
    chunk_overlap: int = Field(default=50, description="Overlap between chunks")
    min_chunk_size: int = Field(default=100, description="Minimum chunk size")
    max_chunk_size: int = Field(default=2000, description="Maximum chunk size")

    # Separators for recursive splitting
    separators: List[str] = Field(
        default=["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " "],
        description="Separators in order of priority",
    )

    # Metadata to include
    include_metadata: bool = Field(default=True)
    include_position: bool = Field(default=True)


class BaseChunker(ABC):
    """Abstract base class for document chunkers."""

    def __init__(self, config: ChunkerConfig = None):
        self.config = config or ChunkerConfig()

    @abstractmethod
    def chunk(
        self,
        text: str,
        metadata: Optional[dict] = None,
    ) -> List[Chunk]:
        """Split text into chunks."""
        pass

    def chunk_documents(
        self,
        documents: List[dict],
        content_key: str = "content",
    ) -> List[Chunk]:
        """
        Chunk multiple documents.

        Args:
            documents: List of documents with content and metadata
            content_key: Key for content in document dict

        Returns:
            List of chunks from all documents
        """
        all_chunks = []

        for doc_idx, doc in enumerate(documents):
            content = doc.get(content_key, "")
            metadata = {k: v for k, v in doc.items() if k != content_key}
            metadata["document_index"] = doc_idx

            chunks = self.chunk(content, metadata)
            all_chunks.extend(chunks)

        return all_chunks


class FixedSizeChunker(BaseChunker):
    """Simple fixed-size character chunker."""

    def chunk(
        self,
        text: str,
        metadata: Optional[dict] = None,
    ) -> List[Chunk]:
        """Split text into fixed-size chunks."""
        chunks = []
        metadata = metadata or {}

        start = 0
        chunk_idx = 0

        while start < len(text):
            end = min(start + self.config.chunk_size, len(text))

            # Try to end at a word boundary
            if end < len(text):
                # Look for last space within chunk
                last_space = text.rfind(" ", start, end)
                if last_space > start + self.config.min_chunk_size:
                    end = last_space

            chunk_text = text[start:end].strip()

            if len(chunk_text) >= self.config.min_chunk_size:
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        content=chunk_text,
                        metadata={**metadata, "chunker": "fixed_size"},
                        start_index=start,
                        end_index=end,
                        chunk_index=chunk_idx,
                    )
                )
                chunk_idx += 1

            # Move start with overlap
            start = end - self.config.chunk_overlap
            if start <= chunks[-1].start_index if chunks else 0:
                start = end  # Prevent infinite loop

        return chunks


class SentenceChunker(BaseChunker):
    """Sentence-based chunker that groups sentences to target size."""

    SENTENCE_ENDINGS = re.compile(r'(?<=[.!?])\s+')

    def chunk(
        self,
        text: str,
        metadata: Optional[dict] = None,
    ) -> List[Chunk]:
        """Split text into sentence-based chunks."""
        chunks = []
        metadata = metadata or {}

        # Split into sentences
        sentences = self.SENTENCE_ENDINGS.split(text)
        sentences = [s.strip() for s in sentences if s.strip()]

        current_chunk = []
        current_length = 0
        chunk_idx = 0
        start_idx = 0

        for sentence in sentences:
            sentence_length = len(sentence)

            # If adding this sentence exceeds max size, save current chunk
            if current_length + sentence_length > self.config.chunk_size and current_chunk:
                chunk_text = " ".join(current_chunk)
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        content=chunk_text,
                        metadata={**metadata, "chunker": "sentence"},
                        start_index=start_idx,
                        end_index=start_idx + len(chunk_text),
                        chunk_index=chunk_idx,
                    )
                )
                chunk_idx += 1

                # Keep overlap (last sentence)
                if self.config.chunk_overlap > 0 and current_chunk:
                    overlap_sentences = []
                    overlap_length = 0
                    for s in reversed(current_chunk):
                        if overlap_length + len(s) <= self.config.chunk_overlap:
                            overlap_sentences.insert(0, s)
                            overlap_length += len(s) + 1
                        else:
                            break
                    current_chunk = overlap_sentences
                    current_length = overlap_length
                    start_idx = start_idx + len(chunk_text) - overlap_length
                else:
                    current_chunk = []
                    current_length = 0
                    start_idx = start_idx + len(chunk_text) + 1

            current_chunk.append(sentence)
            current_length += sentence_length + 1

        # Don't forget the last chunk
        if current_chunk:
            chunk_text = " ".join(current_chunk)
            if len(chunk_text) >= self.config.min_chunk_size:
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        content=chunk_text,
                        metadata={**metadata, "chunker": "sentence"},
                        start_index=start_idx,
                        end_index=start_idx + len(chunk_text),
                        chunk_index=chunk_idx,
                    )
                )

        return chunks


class RecursiveChunker(BaseChunker):
    """
    Recursive character text splitter.

    Tries to split on larger separators first, then recursively
    splits on smaller separators if chunks are still too large.
    """

    def chunk(
        self,
        text: str,
        metadata: Optional[dict] = None,
    ) -> List[Chunk]:
        """Split text recursively using multiple separators."""
        chunks = []
        metadata = metadata or {}

        raw_chunks = self._split_recursive(text, self.config.separators)

        # Create Chunk objects with metadata
        current_pos = 0
        for idx, chunk_text in enumerate(raw_chunks):
            chunk_text = chunk_text.strip()
            if len(chunk_text) >= self.config.min_chunk_size:
                start_idx = text.find(chunk_text, current_pos)
                if start_idx == -1:
                    start_idx = current_pos

                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        content=chunk_text,
                        metadata={**metadata, "chunker": "recursive"},
                        start_index=start_idx,
                        end_index=start_idx + len(chunk_text),
                        chunk_index=idx,
                    )
                )
                current_pos = start_idx + len(chunk_text)

        return chunks

    def _split_recursive(
        self,
        text: str,
        separators: List[str],
    ) -> List[str]:
        """Recursively split text."""
        if not text:
            return []

        # If text is small enough, return it
        if len(text) <= self.config.chunk_size:
            return [text]

        # Try each separator
        for sep in separators:
            if sep in text:
                splits = text.split(sep)

                # Merge small splits and split large ones
                result = []
                current = ""

                for split in splits:
                    # If adding this split is within limit, add it
                    if len(current) + len(split) + len(sep) <= self.config.chunk_size:
                        current = current + sep + split if current else split
                    else:
                        # Save current if it exists
                        if current:
                            result.append(current)

                        # If split itself is too large, recurse
                        if len(split) > self.config.chunk_size:
                            # Use remaining separators
                            remaining_seps = separators[separators.index(sep) + 1:]
                            if remaining_seps:
                                result.extend(self._split_recursive(split, remaining_seps))
                            else:
                                # Force split
                                result.extend(self._force_split(split))
                        else:
                            current = split

                if current:
                    result.append(current)

                # Add overlap
                if self.config.chunk_overlap > 0:
                    result = self._add_overlap(result)

                return result

        # No separator found, force split
        return self._force_split(text)

    def _force_split(self, text: str) -> List[str]:
        """Force split text at chunk_size boundaries."""
        result = []
        start = 0

        while start < len(text):
            end = min(start + self.config.chunk_size, len(text))

            # Try to end at word boundary
            if end < len(text):
                last_space = text.rfind(" ", start, end)
                if last_space > start:
                    end = last_space

            result.append(text[start:end])
            start = end

        return result

    def _add_overlap(self, chunks: List[str]) -> List[str]:
        """Add overlap between chunks."""
        if len(chunks) <= 1:
            return chunks

        result = []
        for i, chunk in enumerate(chunks):
            if i > 0 and self.config.chunk_overlap > 0:
                # Add end of previous chunk as prefix
                prev_chunk = chunks[i - 1]
                overlap_text = prev_chunk[-self.config.chunk_overlap:]

                # Try to start at word boundary
                first_space = overlap_text.find(" ")
                if first_space > 0:
                    overlap_text = overlap_text[first_space + 1:]

                chunk = overlap_text + " " + chunk

            result.append(chunk)

        return result


class ParagraphChunker(BaseChunker):
    """Paragraph-based chunker that preserves paragraph structure."""

    def chunk(
        self,
        text: str,
        metadata: Optional[dict] = None,
    ) -> List[Chunk]:
        """Split text by paragraphs, merging small ones."""
        chunks = []
        metadata = metadata or {}

        # Split by double newlines (paragraphs)
        paragraphs = re.split(r'\n\s*\n', text)
        paragraphs = [p.strip() for p in paragraphs if p.strip()]

        current_chunk = []
        current_length = 0
        chunk_idx = 0
        start_idx = 0

        for para in paragraphs:
            para_length = len(para)

            # If single paragraph exceeds max, split it
            if para_length > self.config.max_chunk_size:
                # Save current chunk first
                if current_chunk:
                    chunk_text = "\n\n".join(current_chunk)
                    chunks.append(
                        Chunk(
                            id=str(uuid4()),
                            content=chunk_text,
                            metadata={**metadata, "chunker": "paragraph"},
                            chunk_index=chunk_idx,
                        )
                    )
                    chunk_idx += 1
                    current_chunk = []
                    current_length = 0

                # Split large paragraph using sentence chunker
                sentence_chunker = SentenceChunker(self.config)
                para_chunks = sentence_chunker.chunk(para, metadata)
                for pc in para_chunks:
                    pc.chunk_index = chunk_idx
                    chunk_idx += 1
                    chunks.append(pc)
                continue

            # If adding this paragraph exceeds target, save current
            if current_length + para_length > self.config.chunk_size and current_chunk:
                chunk_text = "\n\n".join(current_chunk)
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        content=chunk_text,
                        metadata={**metadata, "chunker": "paragraph"},
                        chunk_index=chunk_idx,
                    )
                )
                chunk_idx += 1
                current_chunk = []
                current_length = 0

            current_chunk.append(para)
            current_length += para_length + 2  # +2 for \n\n

        # Don't forget last chunk
        if current_chunk:
            chunk_text = "\n\n".join(current_chunk)
            if len(chunk_text) >= self.config.min_chunk_size:
                chunks.append(
                    Chunk(
                        id=str(uuid4()),
                        content=chunk_text,
                        metadata={**metadata, "chunker": "paragraph"},
                        chunk_index=chunk_idx,
                    )
                )

        return chunks


def create_chunker(
    strategy: str = "recursive",
    config: ChunkerConfig = None,
) -> BaseChunker:
    """
    Factory function to create document chunkers.

    Args:
        strategy: Chunking strategy (fixed, sentence, recursive, paragraph)
        config: Chunker configuration

    Returns:
        Configured chunker instance

    Examples:
        >>> chunker = create_chunker("recursive", ChunkerConfig(chunk_size=500))
        >>> chunks = chunker.chunk("Your long document text...")
    """
    config = config or ChunkerConfig()
    strategy = strategy.lower()

    if strategy == "fixed":
        return FixedSizeChunker(config)
    elif strategy == "sentence":
        return SentenceChunker(config)
    elif strategy == "recursive":
        return RecursiveChunker(config)
    elif strategy == "paragraph":
        return ParagraphChunker(config)
    else:
        raise ValueError(f"Unknown chunking strategy: {strategy}")


# Convenience function
def chunk_text(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    strategy: str = "recursive",
    metadata: Optional[dict] = None,
) -> List[Chunk]:
    """
    Convenience function to chunk text.

    Args:
        text: Text to chunk
        chunk_size: Target chunk size
        chunk_overlap: Overlap between chunks
        strategy: Chunking strategy
        metadata: Metadata to attach to chunks

    Returns:
        List of chunks
    """
    config = ChunkerConfig(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    chunker = create_chunker(strategy, config)
    return chunker.chunk(text, metadata)
