"""Read-only file serving for engine artifacts (label PNG/PDF, annotated proofs, redlines, charts).

``/files/out/<path>``  - under the engine output directory (``LABELTWIN_OUT`` or ``out/``)
``/files/proj/<path>`` - under the project (docs/, data/demo_uploads/, static/ only)
Only image and PDF files are served; ``?w=<px>`` returns a down-scaled PNG for galleries.
"""
from __future__ import annotations

import functools
import io
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, Response
from PIL import Image

from labeltwin import config as C

router = APIRouter(tags=["files"])

ALLOWED_EXT = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
               ".svg": "image/svg+xml", ".pdf": "application/pdf"}
PROJECT_DIRS = ("docs", "data/demo_uploads", "static")


def _resolve(prefix: str, rel: str) -> Path:
    if prefix == "out":
        root = C.OUT.resolve()
    elif prefix == "proj":
        root = C.ROOT.resolve()
        if not any(rel.replace("\\", "/").startswith(d + "/") for d in PROJECT_DIRS):
            raise HTTPException(404, "not found")
    else:
        raise HTTPException(404, "not found")
    p = (root / rel).resolve()
    try:
        p.relative_to(root)
    except ValueError:
        raise HTTPException(404, "not found") from None
    if p.suffix.lower() not in ALLOWED_EXT or not p.is_file():
        raise HTTPException(404, "not found")
    return p


@functools.lru_cache(maxsize=512)
def _thumb(path: str, width: int, mtime_ns: int) -> bytes:
    im = Image.open(path)
    im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
    if im.width > width:
        im = im.resize((width, max(1, int(im.height * width / im.width))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


@router.get("/files/{prefix}/{rel:path}")
def get_file(request: Request, prefix: str, rel: str, w: int | None = Query(None, ge=32, le=4000),
             v: int | None = Query(None, description="cache-buster added by core.file_url (file mtime)")):
    p = _resolve(prefix, rel)
    st = p.stat()
    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}-{w or 0}"'
    # URLs from core.file_url carry ?v=<mtime>, so a recompiled file always gets a NEW url: the browser may keep
    # versioned files for a day (instant galleries on revisit); everything else revalidates cheaply via the ETag.
    headers = {"Cache-Control": "public, max-age=86400" if v is not None else "no-cache", "ETag": etag}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    if w and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
        return Response(_thumb(str(p), w, st.st_mtime_ns), media_type="image/png", headers=headers)
    return FileResponse(p, media_type=ALLOWED_EXT[p.suffix.lower()], headers=headers)
