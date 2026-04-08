"""
S3-утилиты для загрузки постов из object storage.
"""

from __future__ import annotations

import asyncio
import os
import tempfile

import boto3
from botocore.config import Config as BotoConfig

from .config import SETTINGS
from .logger import logger


_boto_config = BotoConfig(
    retries={"max_attempts": 5, "mode": "standard"},
    connect_timeout=15,
    read_timeout=30,
)


def _get_s3_client():
    """
    Создаёт boto3 клиент S3.
    """
    try:
        return boto3.client(
            "s3",
            endpoint_url=SETTINGS.s3_endpoint_url,
            region_name=SETTINGS.s3_region,
            aws_access_key_id=SETTINGS.s3_access_key,
            aws_secret_access_key=SETTINGS.s3_secret_key,
            config=_boto_config,
        )
    except Exception as error:
        logger.error(f"[S3] Ошибка _get_s3_client: {error}")
        raise


async def _run_sync(fn, *args):
    """
    Выполняет sync-операцию в executor.
    """
    try:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, fn, *args)
    except Exception as error:
        logger.error(f"[S3] Ошибка _run_sync: {error}")
        raise


def _list_objects_sync(prefix: str) -> list[str]:
    """
    Возвращает список ключей S3 по префиксу.
    """
    client = _get_s3_client()
    keys: list[str] = []
    continuation_token = None
    while True:
        kwargs = {"Bucket": SETTINGS.s3_bucket, "Prefix": prefix, "MaxKeys": 1000}
        if continuation_token:
            kwargs["ContinuationToken"] = continuation_token
        response = client.list_objects_v2(**kwargs)
        for item in response.get("Contents", []):
            keys.append(item["Key"])
        if response.get("IsTruncated"):
            continuation_token = response["NextContinuationToken"]
        else:
            break
    return keys


def _download_file_sync(s3_key: str, local_path: str) -> None:
    """
    Скачивает один файл из S3.
    """
    client = _get_s3_client()
    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    client.download_file(SETTINGS.s3_bucket, s3_key, local_path)


async def download_files_to_temp(cdn_prefix: str) -> str:
    """
    Скачивает все файлы поста из S3 во временную директорию.
    """
    temp_dir = tempfile.mkdtemp(prefix="maxpub_s3_")
    try:
        normalized_prefix = cdn_prefix if cdn_prefix.endswith("/") else f"{cdn_prefix}/"
        keys = await _run_sync(_list_objects_sync, normalized_prefix)
        for key in keys:
            relative = key[len(normalized_prefix):]
            if not relative:
                continue
            local_path = os.path.join(temp_dir, relative)
            await _run_sync(_download_file_sync, key, local_path)
        logger.info(f"[S3] Скачано {len(keys)} файлов из {cdn_prefix}")
        return temp_dir
    except Exception as error:
        logger.error(f"[S3] Ошибка download_files_to_temp({cdn_prefix}): {error}")
        return temp_dir
