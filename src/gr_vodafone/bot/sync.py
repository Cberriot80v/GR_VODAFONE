"""Bot de alimentación: sincroniza la carpeta local (D:\\GR_VODAFONE) con el almacenamiento de producción.

Cada ciclo:
1. Lista los Excel de la carpeta (ignora temporales ~$ y archivos que aún se están copiando).
2. Calcula la huella SHA-256 y la compara con el estado guardado: solo sube lo nuevo o modificado.
3. Valida el Excel antes de subirlo: debe abrirse y contener al menos una hoja de detalle reconocida.
4. Sube el archivo al bucket (S3, Cloudflare R2, MinIO...) bajo ``S3_PREFIX``.
5. Si hay un corte más reciente del mismo backlog, mueve los anteriores a ``S3_PREFIX/historico/``
   para que el dashboard no duplique datos y se conserve la trazabilidad.
6. Registra cada envío en ``logs/bot_envios.csv`` y en ``logs/bot.log``.

El dashboard detecta el cambio en el bucket y recarga los datos automáticamente en la siguiente visita.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..config import Settings
from ..data.loader import _detect, _read_workbook
from ..data.sources import SourceFile, _is_excel, _s3_client, family_key, file_date

log = logging.getLogger("gr_vodafone.bot")

STABLE_SECONDS = 15  # un archivo modificado hace menos de esto se considera "copiándose"


@dataclass
class SyncResult:
    subidos: list[str]
    sin_cambios: list[str]
    rechazados: dict[str, str]
    archivados: list[str]

    def resumen(self) -> str:
        return (f"subidos={len(self.subidos)} sin_cambios={len(self.sin_cambios)} "
                f"rechazados={len(self.rechazados)} archivados={len(self.archivados)}")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_excel(name: str, content: bytes) -> str | None:
    """None si es válido; mensaje de error si no."""
    try:
        book = _read_workbook(SourceFile(name, content, datetime.now(), len(content)))
    except Exception as exc:  # corrupto, protegido con contraseña, abierto a medias...
        return f"no se puede abrir: {exc}"
    detected = [s for s, raw in book.items() if _detect(raw)]
    if not detected:
        return "no contiene ninguna hoja de detalle reconocida (BASE <MES> / BITACORA LOWI)"
    return None


class FeederBot:
    def __init__(self, settings: Settings, source_dir: Path, dry_run: bool = False):
        self.settings = settings
        self.source_dir = source_dir
        self.dry_run = dry_run
        self.state_path = settings.cache_dir / "bot_state.json"
        self.audit_path = settings.log_dir / "bot_envios.csv"
        self.state: dict = self._load_state()
        self._client = None

    # ------------------------------------------------------------ estado y auditoría
    def _load_state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_state(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2, ensure_ascii=False), encoding="utf-8")

    def _audit(self, accion: str, archivo: str, detalle: str = "", huella: str = "") -> None:
        self.audit_path.parent.mkdir(parents=True, exist_ok=True)
        new = not self.audit_path.exists()
        with self.audit_path.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh, delimiter=";")
            if new:
                w.writerow(["fecha", "accion", "archivo", "huella_sha256", "detalle"])
            w.writerow([datetime.now().isoformat(timespec="seconds"), accion, archivo, huella, detalle])

    # ------------------------------------------------------------ almacenamiento
    @property
    def client(self):
        if self._client is None:
            if not self.settings.s3_bucket:
                raise RuntimeError("Falta S3_BUCKET en el .env: el bot necesita el bucket de producción.")
            self._client = _s3_client(self.settings)
        return self._client

    def _key(self, name: str, historico: bool = False) -> str:
        prefix = self.settings.s3_prefix
        return f"{prefix}historico/{name}" if historico else f"{prefix}{name}"

    def _remote_files(self) -> list[str]:
        names = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.settings.s3_bucket, Prefix=self.settings.s3_prefix):
            for obj in page.get("Contents", []):
                rel = obj["Key"][len(self.settings.s3_prefix):]
                if "/" not in rel and _is_excel(rel):
                    names.append(rel)
        return names

    # ------------------------------------------------------------ ciclo
    def run_once(self) -> SyncResult:
        res = SyncResult([], [], {}, [])
        if not self.source_dir.exists():
            raise RuntimeError(f"La carpeta de origen no existe: {self.source_dir}")
        files = sorted(p for p in self.source_dir.iterdir() if p.is_file() and _is_excel(p.name))
        now = time.time()
        for path in files:
            if now - path.stat().st_mtime < STABLE_SECONDS:
                log.info("%s se está copiando o guardando; se reintentará en el siguiente ciclo", path.name)
                continue
            digest = _sha256(path)
            if self.state.get(path.name, {}).get("sha256") == digest:
                res.sin_cambios.append(path.name)
                continue
            content = path.read_bytes()
            error = validate_excel(path.name, content)
            if error:
                res.rechazados[path.name] = error
                log.warning("Rechazado %s: %s", path.name, error)
                self._audit("RECHAZADO", path.name, error, digest[:16])
                continue
            if self.dry_run:
                log.info("[simulación] Se subiría %s", path.name)
                res.subidos.append(path.name)
                continue
            self.client.put_object(
                Bucket=self.settings.s3_bucket, Key=self._key(path.name), Body=content,
                Metadata={"sha256": digest, "origen-mtime": datetime.fromtimestamp(path.stat().st_mtime).isoformat()},
            )
            self.state[path.name] = {"sha256": digest, "subido": datetime.now().isoformat(timespec="seconds")}
            self._save_state()
            res.subidos.append(path.name)
            log.info("Subido %s (%d KB)", path.name, len(content) // 1024)
            self._audit("SUBIDO", path.name, f"{len(content) // 1024} KB", digest[:16])

        if res.subidos and not self.dry_run:
            res.archivados = self._archive_old_cuts()
        log.info("Ciclo terminado: %s", res.resumen())
        return res

    def _archive_old_cuts(self) -> list[str]:
        """Mueve a historico/ los cortes antiguos de cada backlog que ya tiene uno más reciente."""
        remote = self._remote_files()
        by_family: dict[str, list[str]] = {}
        for name in remote:
            by_family.setdefault(family_key(name), []).append(name)
        moved = []
        for names in by_family.values():
            if len(names) < 2 or any(file_date(n) is None for n in names):
                continue  # sin fecha en el nombre no se puede decidir cuál es el más reciente
            names.sort(key=file_date)
            for old in names[:-1]:
                self.client.copy_object(Bucket=self.settings.s3_bucket, Key=self._key(old, historico=True),
                                        CopySource={"Bucket": self.settings.s3_bucket, "Key": self._key(old)})
                self.client.delete_object(Bucket=self.settings.s3_bucket, Key=self._key(old))
                moved.append(old)
                log.info("Archivado %s en historico/ (hay un corte más reciente)", old)
                self._audit("ARCHIVADO", old, "movido a historico/")
        return moved

    def run_forever(self, interval: int) -> None:
        log.info("Bot iniciado: vigila %s cada %d s → %s/%s", self.source_dir, interval,
                 self.settings.s3_bucket, self.settings.s3_prefix)
        while True:
            try:
                self.run_once()
            except Exception:  # el bot no debe morir por un fallo puntual (red, archivo bloqueado...)
                log.exception("Error en el ciclo; se reintenta en %d s", interval)
            time.sleep(interval)
