import logging
import re
import time
import unicodedata
from collections.abc import Callable

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()

logger = logging.getLogger(__name__)
client = genai.Client()
EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSION = 768
EMBEDDING_BATCH_SIZE = 25
EMBEDDING_MAX_RETRIES = 3
EMBEDDING_RETRY_BASE_SECONDS = 1.0
EMBEDDING_RATE_LIMIT_BASE_SECONDS = 10.0
EMBEDDING_MAX_RETRY_WAIT_SECONDS = 60.0
_TRANSIENT_HTTP_STATUS_CODES = {429, 500, 502, 503, 504}
_RETRY_DELAY_PATTERN = re.compile(r"retry(?:Delay| in)\D{0,10}(\d+(?:\.\d+)?)s", re.IGNORECASE)
CHUNK_TARGET_CHARACTERS = 2000
CHUNK_OVERLAP_UNITS = 2
_MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+")


def _split_long_paragraph(paragraph: str, max_characters: int) -> list[str]:
    if len(paragraph) <= max_characters:
        return [paragraph]

    pieces = []
    current = ""
    sentences = re.split(r"(?<=[.!?])\s+", paragraph)
    for sentence in sentences:
        if len(sentence) > max_characters:
            words = sentence.split()
            sentence_pieces = []
            word_piece = ""
            for word in words:
                word_parts = [
                    word[index : index + max_characters]
                    for index in range(0, len(word), max_characters)
                ]
                for word_part in word_parts:
                    candidate = f"{word_piece} {word_part}".strip()
                    if word_piece and len(candidate) > max_characters:
                        sentence_pieces.append(word_piece)
                        word_piece = word_part
                    else:
                        word_piece = candidate
            if word_piece:
                sentence_pieces.append(word_piece)
        else:
            sentence_pieces = [sentence]

        for sentence_piece in sentence_pieces:
            candidate = f"{current} {sentence_piece}".strip()
            if current and len(candidate) > CHUNK_TARGET_CHARACTERS:
                pieces.append(current)
                current = sentence_piece
            else:
                current = candidate

    if current:
        pieces.append(current)
    return pieces


def _chunk_large_section(section: list[str]) -> list[str]:
    heading = section[0] if _MARKDOWN_HEADING.match(section[0]) else None
    paragraphs = section[1:] if heading else section
    paragraph_limit = CHUNK_TARGET_CHARACTERS - len(heading or "") - 2
    units = [
        piece
        for paragraph in paragraphs
        for piece in _split_long_paragraph(paragraph, paragraph_limit)
    ]
    if not units:
        return ["\n\n".join(section)]

    chunks = []
    start = 0
    while start < len(units):
        overlap = units[max(0, start - CHUNK_OVERLAP_UNITS) : start]
        while overlap and len(
            "\n\n".join(([heading] if heading else []) + overlap + [units[start]])
        ) > CHUNK_TARGET_CHARACTERS:
            overlap = overlap[1:]
        current = ([heading] if heading else []) + overlap
        end = start

        while end < len(units):
            candidate = current + [units[end]]
            if end > start and len("\n\n".join(candidate)) > CHUNK_TARGET_CHARACTERS:
                break
            current.append(units[end])
            end += 1

        chunks.append("\n\n".join(current))
        start = end

    return chunks


def clean_and_split_paragraphs(data: str) -> list[str]:
    if not isinstance(data, str):
        raise TypeError("data must be a string")

    text = unicodedata.normalize("NFC", data).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\[\s*\d+\s*\]", "", text)

    def remove_pronunciation_guide(match: re.Match[str]) -> str:
        pronunciation = match.group(1)
        if any("\u0250" <= character <= "\u02ff" for character in pronunciation):
            return ""
        return match.group(0)

    text = re.sub(
        r"\(\s*[^():\n]{1,32}:\s*\[([^\]\n]+)\]\s*\)",
        remove_pronunciation_guide,
        text,
    )
    text = "".join(
        character
        for character in text
        if character in "\n\t" or unicodedata.category(character) != "Cc"
    )
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(
        r"(?m)^(#{1,6}\s+.+)$",
        r"\n\n\1\n\n",
        text,
    )

    def _normalize_block(block: str) -> str:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if lines and all(line.startswith("|") for line in lines):
            return "\n".join(re.sub(r"[ \t]+", " ", line) for line in lines)
        return re.sub(r"\s+", " ", block).strip()

    paragraphs = [
        _normalize_block(paragraph)
        for paragraph in re.split(r"\n[ \t]*\n+", text)
        if paragraph.strip()
    ]
    sections = []
    section = []
    for paragraph in paragraphs:
        if _MARKDOWN_HEADING.match(paragraph) and section:
            sections.append(section)
            section = []
        section.append(paragraph)
    if section:
        sections.append(section)

    chunks = []
    pending = []
    for section in sections:
        section_size = len("\n\n".join(section))
        pending_size = len("\n\n".join(pending + section)) if pending else section_size
        if section_size <= CHUNK_TARGET_CHARACTERS:
            if pending and pending_size > CHUNK_TARGET_CHARACTERS:
                chunks.append("\n\n".join(pending))
                pending = []
            pending.extend(section)
        else:
            if pending:
                chunks.append("\n\n".join(pending))
                pending = []
            chunks.extend(_chunk_large_section(section))

    if pending:
        chunks.append("\n\n".join(pending))

    return chunks


def _is_transient_error(error: Exception) -> bool:
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True
    if isinstance(error, errors.APIError):
        return error.code in _TRANSIENT_HTTP_STATUS_CODES
    return False


def _retry_delay_seconds(error: Exception, attempt: int) -> float:
    if isinstance(error, errors.APIError) and error.code == 429:
        match = _RETRY_DELAY_PATTERN.search(str(error))
        if match:
            return min(float(match.group(1)) + 1.0, EMBEDDING_MAX_RETRY_WAIT_SECONDS)
        return min(
            EMBEDDING_RATE_LIMIT_BASE_SECONDS * (2**attempt),
            EMBEDDING_MAX_RETRY_WAIT_SECONDS,
        )
    return EMBEDDING_RETRY_BASE_SECONDS * (2**attempt)


def _embed_batch(
    texts: list[str],
    task_type: str | None = None,
    batch_index: int = 1,
    total_batches: int = 1,
    on_retry: Callable[[int, int, float, int | None], None] | None = None,
) -> list[list[float]]:
    config_kwargs: dict[str, object] = {"output_dimensionality": EMBEDDING_DIMENSION}
    if task_type:
        config_kwargs["task_type"] = task_type
    config = types.EmbedContentConfig(**config_kwargs)

    for attempt in range(EMBEDDING_MAX_RETRIES + 1):
        try:
            result = client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=texts,
                config=config,
            )
            break
        except Exception as error:
            if attempt >= EMBEDDING_MAX_RETRIES or not _is_transient_error(error):
                raise
            wait_seconds = _retry_delay_seconds(error, attempt)
            status_code = error.code if isinstance(error, errors.APIError) else None
            logger.warning(
                "Embedding batch %d/%d failed (%s); retrying in %.1fs (attempt %d/%d)",
                batch_index,
                total_batches,
                f"HTTP {status_code}" if status_code else type(error).__name__,
                wait_seconds,
                attempt + 1,
                EMBEDDING_MAX_RETRIES,
            )
            if on_retry is not None:
                on_retry(attempt + 1, EMBEDDING_MAX_RETRIES, wait_seconds, status_code)
            time.sleep(wait_seconds)

    embeddings = result.embeddings or []
    if len(embeddings) != len(texts):
        raise RuntimeError(
            f"Expected {len(texts)} embeddings, received {len(embeddings)}"
        )

    vectors = []
    for embedding in embeddings:
        if embedding.values is None:
            raise RuntimeError("Embedding response did not contain vector values")
        vector = list(embedding.values)
        if len(vector) != EMBEDDING_DIMENSION:
            raise RuntimeError(
                f"Expected an embedding with {EMBEDDING_DIMENSION} dimensions, "
                f"received {len(vector)}"
            )
        vectors.append(vector)
    return vectors


def _embed_texts(
    texts: list[str],
    task_type: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
    on_retry: Callable[[int, int, float, int | None], None] | None = None,
) -> list[list[float]]:
    vectors: list[list[float]] = []
    total_batches = (len(texts) + EMBEDDING_BATCH_SIZE - 1) // EMBEDDING_BATCH_SIZE
    for batch_index, start in enumerate(range(0, len(texts), EMBEDDING_BATCH_SIZE), start=1):
        batch = texts[start : start + EMBEDDING_BATCH_SIZE]
        vectors.extend(
            _embed_batch(
                batch,
                task_type=task_type,
                batch_index=batch_index,
                total_batches=total_batches,
                on_retry=on_retry,
            )
        )
        logger.info("Embedded batch %d/%d", batch_index, total_batches)
        if on_progress is not None:
            on_progress(batch_index, total_batches)
    return vectors


def create_embeddings(data: str) -> tuple[list[list[float]], list[str]]:
    paragraphs = clean_and_split_paragraphs(data)
    if not paragraphs:
        raise ValueError("Cannot create embeddings for empty text")
    return embed_chunks(paragraphs), paragraphs


def embed_chunks(
    chunks: list[str],
    on_progress: Callable[[int, int], None] | None = None,
    on_retry: Callable[[int, int, float, int | None], None] | None = None,
) -> list[list[float]]:
    if not chunks:
        raise ValueError("Cannot create embeddings for empty chunks")
    if any(not isinstance(chunk, str) or not chunk.strip() for chunk in chunks):
        raise ValueError("Each chunk must contain text")
    return _embed_texts(
        chunks,
        task_type="RETRIEVAL_DOCUMENT",
        on_progress=on_progress,
        on_retry=on_retry,
    )


def create_embedding(data: str) -> list[float]:
    paragraphs = clean_and_split_paragraphs(data)
    if not paragraphs:
        raise ValueError("Cannot create an embedding for empty text")
    return _embed_texts(["\n\n".join(paragraphs)], task_type="RETRIEVAL_QUERY")[0]
