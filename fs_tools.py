from datetime import datetime, timezone
from pathlib import Path
import re

SUPPORTED_EXTENSIONS = {".txt", ".pdf", ".docx"}


def _error(message: str) -> dict:
    return {"success": False, "error": message}


def _metadata(path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.name,
        "extension": path.suffix.lower(),
        "size_bytes": stat.st_size,
        "modified": datetime.fromtimestamp(
            stat.st_mtime, tz=timezone.utc
        ).isoformat(),
    }


def _read_txt(path: Path) -> tuple[str, dict]:
    return path.read_text(encoding="utf-8"), {"encoding": "utf-8"}


def _read_pdf(path: Path) -> tuple[str, dict]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Install pypdf: python -m pip install pypdf") from exc

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        raise ValueError("PDF is encrypted")
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return text, {"pages": len(reader.pages)}


def _read_docx(path: Path) -> tuple[str, dict]:
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("Install python-docx: python -m pip install python-docx") from exc

    document = Document(str(path))
    parts = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts), {"paragraphs": len(document.paragraphs)}


# Strategy registry: extension -> reader implementation.
_READERS = {
    ".txt": _read_txt,
    ".pdf": _read_pdf,
    ".docx": _read_docx,
}


def _extract(filepath: str) -> tuple[str | None, dict | None, str | None]:
    """Return (content, metadata, error); error is populated on failure."""
    if not isinstance(filepath, str) or not filepath.strip():
        return None, None, "filepath must be a non-empty string"

    path = Path(filepath).expanduser()
    if not path.exists():
        return None, None, f"File not found: {filepath}"
    if not path.is_file():
        return None, None, f"Not a file: {filepath}"

    reader = _READERS.get(path.suffix.lower())
    if reader is None:
        return None, None, "Unsupported file type. Use PDF, TXT, or DOCX."

    try:
        content, extra_metadata = reader(path)
        metadata = {**_metadata(path), **extra_metadata}
        metadata["character_count"] = len(content)
        return content, metadata, None
    except Exception as exc:
        # Parsing errors vary by file type/library; return them as tool results.
        return None, None, f"Unable to read '{path.name}': {exc}"


def read_file(filepath: str) -> dict:
    """Extract text from a PDF, TXT, or DOCX and include metadata."""
    content, metadata, error = _extract(filepath)
    if error:
        return _error(error)
    return {"success": True, "content": content, "metadata": metadata}


def list_files(directory: str, extension: str = None) -> list:
    """List direct child files, optionally filtered by extension.

    On failure, return a one-item list containing an error dictionary so this
    function always returns a list, as the assignment specifies.
    """
    if not isinstance(directory, str) or not directory.strip():
        return [_error("directory must be a non-empty string")]
    if extension is not None and not isinstance(extension, str):
        return [_error("extension must be a string or None")]

    path = Path(directory).expanduser()
    if not path.is_dir():
        return [_error(f"Directory not found: {directory}")]

    wanted = None
    if extension:
        wanted = extension.lower()
        if not wanted.startswith("."):
            wanted = "." + wanted

    try:
        results = []
        for item in sorted(path.iterdir(), key=lambda p: p.name.lower()):
            if item.is_file() and (wanted is None or item.suffix.lower() == wanted):
                results.append(_metadata(item))
        return results
    except OSError as exc:
        return [_error(f"Unable to list '{directory}': {exc}")]


def write_file(filepath: str, content: str) -> dict:
    """Write UTF-8 content, creating parent directories when required."""
    if not isinstance(filepath, str) or not filepath.strip():
        return _error("filepath must be a non-empty string")
    if not isinstance(content, str):
        return _error("content must be a string")

    path = Path(filepath).expanduser()
    if path.is_dir():
        return _error(f"Path is a directory: {filepath}")

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        overwritten = path.exists()
        path.write_text(content, encoding="utf-8")
        return {
            "success": True,
            "filepath": str(path),
            "bytes_written": len(content.encode("utf-8")),
            "overwritten": overwritten,
        }
    except OSError as exc:
        return _error(f"Unable to write '{filepath}': {exc}")


def search_in_file(filepath: str, keyword: str) -> dict:
    """Search extracted text case-insensitively and return nearby context."""
    if not isinstance(keyword, str) or not keyword.strip():
        return _error("keyword must be a non-empty string")

    result = read_file(filepath)
    if not result["success"]:
        return result

    content = result["content"]
    context_chars = 60
    matches = []
    for match in re.finditer(re.escape(keyword), content, flags=re.IGNORECASE):
        start = max(0, match.start() - context_chars)
        end = min(len(content), match.end() + context_chars)
        matches.append({
            "position": match.start(),
            "matched_text": match.group(0),
            "context": content[start:end].replace("\n", " "),
        })

    return {
        "success": True,
        "filepath": filepath,
        "keyword": keyword,
        "match_count": len(matches),
        "matches": matches,
    }


TOOL_REGISTRY = {
    "read_file": read_file,
    "list_files": list_files,
    "write_file": write_file,
    "search_in_file": search_in_file,
}

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a PDF, TXT, or DOCX resume and return its text and metadata.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string", "description": "Path to the resume file"}
                },
                "required": ["filepath"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files in a directory, optionally filtered by extension.",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {"type": "string", "description": "Directory to list"},
                    "extension": {"type": "string", "description": "Optional extension, such as .pdf"},
                },
                "required": ["directory"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write text to a file, creating parent directories if needed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string", "description": "Destination file path"},
                    "content": {"type": "string", "description": "Text to write"},
                },
                "required": ["filepath", "content"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_file",
            "description": "Search a resume for a keyword, ignoring case, and return matching context.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filepath": {"type": "string", "description": "Path to the resume file"},
                    "keyword": {"type": "string", "description": "Text to search for"},
                },
                "required": ["filepath", "keyword"],
                "additionalProperties": False,
            },
        },
    },
]


def execute_tool(name, arguments):
    """Run a registered tool using arguments supplied by the LLM."""
    function = TOOL_REGISTRY.get(name)
    if function is None:
        return {"success": False, "error": f"Unknown tool: {name}"}

    if not isinstance(arguments, dict):
        return {"success": False, "error": "Tool arguments must be a JSON object."}

    try:
        return function(**arguments)
    except TypeError as exc:
        return {"success": False, "error": f"Invalid arguments for {name}: {exc}"}