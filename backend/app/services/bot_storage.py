"""Optional S3 upload for bot recordings."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.request import urlopen

from app.core.config import settings


def s3_configured() -> bool:
    return bool(settings.bot_storage_s3_bucket)


async def maybe_upload_recording(
    *,
    session_id: str,
    storage_uri: str | None,
    mime_type: str | None = None,
) -> dict[str, Any]:
    """
    If BOT_STORAGE_S3_BUCKET is set and storage_uri is an http(s) URL,
    download and upload to s3://bucket/bots/{session_id}/recording.
    Otherwise return the original URI unchanged.
    """
    if not s3_configured() or not storage_uri:
        return {"storage_uri": storage_uri, "uploaded": False}
    if not storage_uri.startswith("http://") and not storage_uri.startswith("https://"):
        return {"storage_uri": storage_uri, "uploaded": False}

    try:
        import boto3  # type: ignore
    except ImportError:
        return {
            "storage_uri": storage_uri,
            "uploaded": False,
            "error": "boto3 not installed; pip install boto3",
        }

    def _run() -> dict[str, Any]:
        with urlopen(storage_uri, timeout=60) as resp:  # noqa: S310 — trusted Recall URLs
            data = resp.read()
            content_type = mime_type or resp.headers.get_content_type() or "application/octet-stream"
        key = f"bots/{session_id}/recording"
        client = boto3.client("s3", region_name=settings.bot_storage_s3_region or None)
        client.put_object(
            Bucket=settings.bot_storage_s3_bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        s3_uri = f"s3://{settings.bot_storage_s3_bucket}/{key}"
        return {
            "storage_uri": s3_uri,
            "uploaded": True,
            "bytes_size": len(data),
            "mime_type": content_type,
        }

    try:
        return await asyncio.to_thread(_run)
    except Exception as exc:  # noqa: BLE001
        return {"storage_uri": storage_uri, "uploaded": False, "error": str(exc)[:300]}
