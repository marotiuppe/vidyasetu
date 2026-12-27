"""Optional adapter for S3-compatible storage (Backblaze B2). Enabled only by env variables."""

from datetime import timedelta
from typing import Any

import boto3
from botocore.config import Config

from app.core.config import get_settings
from app.db.base import utcnow

PREFIX = "backups/"
MIN_KEY_LENGTH = 32


def missing_settings() -> list[str]:
    """Names (never values) of the env variables still needed before backups can run."""
    s = get_settings()
    needed = {
        "BACKUP_S3_ENDPOINT": s.backup_s3_endpoint,
        "BACKUP_S3_BUCKET": s.backup_s3_bucket,
        "BACKUP_S3_KEY_ID": s.backup_s3_key_id,
        "BACKUP_S3_SECRET": s.backup_s3_secret,
        "BACKUP_ENCRYPTION_KEY": s.backup_encryption_key,
    }
    missing = [name for name, value in needed.items() if not value]
    if s.backup_encryption_key and len(s.backup_encryption_key) < MIN_KEY_LENGTH:
        missing.append("BACKUP_ENCRYPTION_KEY")
    if s.is_production and s.backup_s3_endpoint and not s.backup_s3_endpoint.startswith("https:"):
        missing.append("BACKUP_S3_ENDPOINT")
    return missing


def _client() -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=s.backup_s3_endpoint,
        aws_access_key_id=s.backup_s3_key_id,
        aws_secret_access_key=s.backup_s3_secret,
        config=Config(
            connect_timeout=30,
            read_timeout=300,
            retries={"max_attempts": 3},
            # Backblaze B2 does not accept the extra checksums newer SDKs add by default.
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        ),
    )


def upload(path: str, key: str) -> None:
    _client().upload_file(path, get_settings().backup_s3_bucket, key)


def prune(keep_key: str) -> None:
    """Delete backups older than the retention window, never the one just written."""
    s = get_settings()
    client = _client()
    cutoff = utcnow() - timedelta(days=s.backup_retention_days)
    pages = client.get_paginator("list_objects_v2").paginate(
        Bucket=s.backup_s3_bucket, Prefix=PREFIX
    )
    for page in pages:
        for item in page.get("Contents", []):
            if item["Key"] != keep_key and item["LastModified"] < cutoff:
                client.delete_object(Bucket=s.backup_s3_bucket, Key=item["Key"])
