"""Orígenes de datos.

- ``local``: carpeta (por defecto D:\\GR_VODAFONE en Windows) definida con DATA_DIR.
- ``s3``: bucket compatible S3 (AWS, Cloudflare R2, MinIO). Es la opción
  recomendada en producción: el servidor no depende de ninguna ruta local y el
  futuro bot de alimentación solo tiene que subir los Excel al bucket.

Cada origen devuelve una lista de :class:`SourceFile` con contenido en bytes,
de modo que el resto del código no sabe de dónde vienen los archivos.
"""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..config import Settings

log = logging.getLogger("gr_vodafone.sources")

EXCEL_EXTENSIONS = (".xlsx", ".xls", ".xlsm")


@dataclass(frozen=True)
class SourceFile:
    name: str
    content: bytes
    modified: datetime
    size: int

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.content).hexdigest()[:16]


def _is_excel(name: str) -> bool:
    base = Path(name).name
    return base.lower().endswith(EXCEL_EXTENSIONS) and not base.startswith("~$")


_DATE_RE = re.compile(r"(\d{2})(\d{2})(20\d{2})")


def file_date(name: str) -> datetime | None:
    """Fecha de corte en el nombre (..._17122026.xlsx -> 17/12/2026)."""
    for d, m, y in _DATE_RE.findall(Path(name).stem):
        try:
            return datetime(int(y), int(m), int(d))
        except ValueError:
            continue
    return None


def family_key(name: str) -> str:
    """Identifica el 'tipo' de archivo sin la fecha: dos cortes del mismo backlog comparten familia.

    'SEGUIMIENTO BACKLOG VODAFONE ACTUALIZADO_17122026.xlsx' -> 'SEGUIMIENTO BACKLOG VODAFONE ACTUALIZADO'
    """
    stem = _DATE_RE.sub("", Path(name).stem)
    stem = re.sub(r"[\s_\-]+", " ", stem).strip().upper()
    return stem


def latest_per_family(files: list["SourceFile"]) -> tuple[list["SourceFile"], list["SourceFile"]]:
    """Devuelve (vigentes, sustituidos): por familia se queda el corte más reciente."""
    best: dict[str, SourceFile] = {}
    for f in files:
        k = family_key(f.name)
        cur = best.get(k)
        rank = (file_date(f.name) or datetime.min, f.modified)
        if cur is None or rank > (file_date(cur.name) or datetime.min, cur.modified):
            best[k] = f
    keep = set(id(f) for f in best.values())
    return [f for f in files if id(f) in keep], [f for f in files if id(f) not in keep]


class SourceError(RuntimeError):
    pass


def list_local(folder: Path) -> list[SourceFile]:
    if not folder.exists():
        raise SourceError(f"La carpeta de datos no existe: {folder}")
    files = []
    for p in sorted(folder.iterdir()):
        if p.is_file() and _is_excel(p.name):
            stat = p.stat()
            files.append(SourceFile(p.name, p.read_bytes(), datetime.fromtimestamp(stat.st_mtime), stat.st_size))
    log.info("Origen local %s: %d archivos Excel", folder, len(files))
    return files


def _s3_client(settings: Settings):
    import boto3  # import diferido: solo necesario en modo s3

    return boto3.client("s3", endpoint_url=settings.s3_endpoint_url)


def list_s3(settings: Settings) -> list[SourceFile]:
    if not settings.s3_bucket:
        raise SourceError("DATA_SOURCE=s3 pero falta S3_BUCKET en los secretos.")
    client = _s3_client(settings)
    files = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=settings.s3_bucket, Prefix=settings.s3_prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if not _is_excel(key):
                continue
            body = client.get_object(Bucket=settings.s3_bucket, Key=key)["Body"].read()
            files.append(SourceFile(Path(key).name, body, obj["LastModified"].replace(tzinfo=None), obj["Size"]))
    log.info("Origen S3 %s/%s: %d archivos Excel", settings.s3_bucket, settings.s3_prefix, len(files))
    return files


def list_files(settings: Settings) -> list[SourceFile]:
    if settings.data_source == "s3":
        return list_s3(settings)
    return list_local(settings.data_dir)


def file_signature(settings: Settings) -> tuple:
    """Firma barata (nombre, fecha, tamaño) para invalidar la caché sin leer contenido."""
    if settings.data_source == "s3":
        client = _s3_client(settings)
        resp = client.list_objects_v2(Bucket=settings.s3_bucket, Prefix=settings.s3_prefix)
        return tuple(sorted((o["Key"], str(o["LastModified"]), o["Size"]) for o in resp.get("Contents", []) if _is_excel(o["Key"])))
    folder = settings.data_dir
    if not folder.exists():
        return ()
    return tuple(sorted((p.name, p.stat().st_mtime, p.stat().st_size) for p in folder.iterdir() if p.is_file() and _is_excel(p.name)))


def save_uploaded(settings: Settings, name: str, content: bytes) -> str:
    """Guarda un Excel subido desde la app en el origen configurado."""
    if not _is_excel(name):
        raise SourceError(f"{name} no es un archivo Excel válido.")
    safe = Path(name).name
    if settings.data_source == "s3":
        _s3_client(settings).put_object(Bucket=settings.s3_bucket, Key=f"{settings.s3_prefix}{safe}", Body=content)
        dest = f"s3://{settings.s3_bucket}/{settings.s3_prefix}{safe}"
    else:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        (settings.data_dir / safe).write_bytes(content)
        dest = str(settings.data_dir / safe)
    log.info("Archivo subido guardado en %s (%d bytes)", dest, len(content))
    return dest
