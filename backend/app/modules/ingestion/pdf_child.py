"""PDF text extraction, run as a separate process: `python -m app.modules.ingestion.pdf_child`.

Uploaded PDFs are untrusted, and a crafted file can make a parser hang or exhaust memory.
Running it here means the parent can kill it, the memory is capped, and the process holds no
secrets (the parent passes an almost empty environment). Reads the PDF on stdin and writes
JSON to stdout: {"pages": [...]} or {"error": "<code>"}.
"""

import io
import json
import logging
import resource
import sys
from typing import Any

MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024


def run(data: bytes, max_pages: int) -> dict[str, Any]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(io.BytesIO(data))
        # Many official PDFs are "protected" with an empty password and still open normally.
        if reader.is_encrypted and not reader.decrypt(""):
            return {"error": "encrypted"}
        count = len(reader.pages)
        if count > max_pages:
            return {"error": "too_many_pages"}
        return {"pages": [page.extract_text() or "" for page in reader.pages]}
    except MemoryError:
        return {"error": "too_complex"}
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return {"error": "corrupt"}
    except (RecursionError, NotImplementedError, OSError, ImportError):
        return {"error": "corrupt"}


def main() -> None:
    logging.disable(logging.CRITICAL)
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    result = run(sys.stdin.buffer.read(), int(sys.argv[1]))
    sys.stdout.write(json.dumps(result))


if __name__ == "__main__":
    main()
