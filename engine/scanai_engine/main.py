"""Local HTTP API for MoboScanAI. OCR providers are deliberately pluggable."""
from __future__ import annotations

from io import BytesIO
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from openpyxl import Workbook
from pydantic import BaseModel, Field

from .image_pipeline import preprocess_image

app = FastAPI(title="MoboScanAI Engine", version="0.1.0")


class ExportRequest(BaseModel):
    rows: list[dict[str, Any]] = Field(default_factory=list, max_length=10000)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "moboscanai-engine", "version": "0.1.0"}


@app.post("/v1/preprocess")
async def preprocess(file: UploadFile = File(...)) -> Response:
    if file.content_type not in {"image/png", "image/jpeg", "image/tiff", "image/bmp"}:
        raise HTTPException(status_code=415, detail="Only PNG, JPEG, TIFF and BMP images are supported")
    raw = await file.read()
    if len(raw) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Maximum upload size is 20 MB")
    try:
        processed, _metadata = preprocess_image(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(content=processed, media_type="image/png")


@app.post("/v1/ocr")
async def ocr_placeholder() -> None:
    # Never return fabricated OCR text. A Persian/English OCR provider will be plugged in here.
    raise HTTPException(
        status_code=501,
        detail="OCR provider is not configured yet. Image preprocessing is available in this milestone.",
    )


@app.post("/v1/export/xlsx")
def export_xlsx(request: ExportRequest) -> StreamingResponse:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Extracted Data"
    headers = list(dict.fromkeys(key for row in request.rows for key in row.keys()))
    if headers:
        sheet.append(headers)
        for row in request.rows:
            sheet.append([row.get(header, "") for header in headers])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for column in sheet.columns:
            letter = column[0].column_letter
            max_len = max((len(str(cell.value or "")) for cell in column), default=10)
            sheet.column_dimensions[letter].width = min(max(max_len + 2, 12), 42)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="MoboScanAI-Export.xlsx"'},
    )
