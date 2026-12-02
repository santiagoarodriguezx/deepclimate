"""
Historical Dataset Ingestion and Data Lake Manager.
Downloads, validates, checks checksums, unzips, normalizes and ingests
official SIATA / IDEAM monthly historical datasets from https://siata.gov.co/IDEAM/
Preserves raw files and metadata for full reproducibility.
"""

import os
import io
import re
import json
import logging
import hashlib
import zipfile
import datetime
import time
import xlrd
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from backend.agent.decision import (
    JevDecisionEngine,
    decision_run_metadata,
    ingestion_failure_count,
    persist_decision,
)
from backend.database.connection import get_db
from backend.database.models import IngestionRun, SourceRun, Station
from backend.database.repository import EnvironmentalRepository
from backend.ingestion.siata.client import SiataClient

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
RAW_LAKE_DIR = os.path.join(BASE_DIR, "data", "raw", "siata")
os.makedirs(RAW_LAKE_DIR, exist_ok=True)


class HistoricalLakeManager:
    IDEAM_BASE_URL = "https://siata.gov.co/IDEAM"
    MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
    MAX_XLS_BYTES = 64 * 1024 * 1024
    PARSER_VERSION = "2.0.0"

    VARIABLE_MAP = {
        "PM2.5": "PM25",
        "PM10": "PM10",
        "Ozono": "O3",
        "O3": "O3",
        "NO2": "NO2",
        "NO": "NO",
        "CO": "CO",
        "SO2": "SO2",
        "Temperatura": "temperature",
        "TAire10_SSR": "temperature",
        "Humedad": "humidity",
        "HAire10_SSR": "humidity",
        "Presion": "pressure",
        "P_SSR": "pressure",
        "Precipitacion": "rain",
        "PLiquida_SSR": "rain",
        "VelocidadViento": "wind_speed",
        "VViento_SSR": "wind_speed",
        "DireccionViento": "wind_direction",
        "DViento_SSR": "wind_direction"
    }

    def __init__(self, timeout: float = 30.0):
        self.client = SiataClient(
            headers={"User-Agent": "SIATA-Intelligence/1.0 (environmental research)"},
            timeout=timeout,
        )
        self.last_list_error: str | None = None

    def list_available_archives(self) -> List[str]:
        """Discovers all monthly valid zip files on SIATA IDEAM directory."""
        self.last_list_error = None
        try:
            resp = self.client.get(f"{self.IDEAM_BASE_URL}/")
            if resp.status_code != 200:
                self.last_list_error = f"SIATA respondió HTTP {resp.status_code} al listar archivos históricos."
                return []
            matches = set(re.findall(r'href=["\'](DatosValidados_[^"\']+\.zip)["\']', resp.text, re.IGNORECASE))
            months = {name.lower(): index for index, name in enumerate(
                ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"], 1
            )}
            def archive_key(filename):
                match = re.search(r"_([A-Za-z]+)(\d{4})\.zip$", filename)
                if not match:
                    return (0, 0, filename)
                return (int(match.group(2)), months.get(match.group(1).lower(), 0), filename)
            return sorted(matches, key=archive_key)
        except Exception as exc:
            self.last_list_error = f"{type(exc).__name__}: {str(exc)[:300]}"
            logger.warning("Could not list SIATA historical archives", exc_info=True)
            return []

    def ingest_archive(
        self,
        zip_filename: str,
        db: Session,
        max_xls_files: int = 15
    ) -> Dict[str, Any]:
        """
        Downloads archive, verifies checksum, parses XLS files, normalizes timestamps and values,
        and saves observations to database and raw lake.
        """
        if os.path.basename(zip_filename) != zip_filename or not re.fullmatch(r"DatosValidados_[A-Za-z0-9_-]+\.zip", zip_filename):
            raise ValueError("Nombre de archivo histórico inválido.")

        repo = EnvironmentalRepository(db)
        source_url = f"{self.IDEAM_BASE_URL}/{zip_filename}"
        local_zip_path = os.path.join(RAW_LAKE_DIR, zip_filename)
        meta_path = f"{local_zip_path}.meta.json"

        # 1. Download or load from raw storage lake
        if os.path.exists(local_zip_path):
            if os.path.getsize(local_zip_path) > self.MAX_ARCHIVE_BYTES:
                raise ValueError("El archivo histórico supera el límite permitido.")
            with open(local_zip_path, "rb") as f:
                content = f.read()
        else:
            chunks = bytearray()
            with self.client.stream("GET", source_url) as resp:
                resp.raise_for_status()
                try:
                    length = int(resp.headers.get("Content-Length", 0))
                except ValueError as exc:
                    raise ValueError("SIATA devolvió un tamaño de archivo inválido.") from exc
                if length > self.MAX_ARCHIVE_BYTES:
                    raise ValueError("El archivo histórico supera el límite permitido.")
                for chunk in resp.iter_bytes():
                    chunks.extend(chunk)
                    if len(chunks) > self.MAX_ARCHIVE_BYTES:
                        raise ValueError("El archivo histórico supera el límite permitido.")
            content = bytes(chunks)
            with open(local_zip_path, "wb") as f:
                f.write(content)

        # 2. Checksum calculation
        sha256_hash = hashlib.sha256(content).hexdigest()
        file_size = len(content)

        # A parser-versioned completion record guarantees every sheet was seen.
        completed = db.query(IngestionRun).filter(
            IngestionRun.source_url == source_url,
            IngestionRun.sha256 == sha256_hash,
            IngestionRun.status == "completed",
            IngestionRun.parser_version == self.PARSER_VERSION,
        ).first()
        if completed:
            return {
                "status": "already_processed",
                "zip_filename": zip_filename,
                "sha256": sha256_hash
            }

        checkpoint = db.query(IngestionRun).filter(
            IngestionRun.source_url == source_url,
            IngestionRun.sha256 == sha256_hash,
            IngestionRun.parser_version == self.PARSER_VERSION,
        ).order_by(IngestionRun.id.desc()).first()
        checkpoint_data = {}
        if checkpoint and checkpoint.error_message:
            try:
                checkpoint_data = json.loads(checkpoint.error_message)
            except json.JSONDecodeError:
                logger.warning("Ignoring invalid historical checkpoint archive=%s", zip_filename)
        saved_files = checkpoint_data.get("processed_files", [])
        processed_files = {name for name in saved_files if isinstance(name, str)} if isinstance(saved_files, list) else set()
        total_inserted = int(checkpoint.records_count or 0) if checkpoint else 0
        unmapped_station_counts = checkpoint_data.get("unmapped_station_counts", {})
        if not isinstance(unmapped_station_counts, dict):
            unmapped_station_counts = {}
        unmapped_station_counts = {
            str(code): max(0, int(count))
            for code, count in unmapped_station_counts.items()
            if isinstance(count, (int, float))
        }

        stations_by_id = {station_id.upper(): station_id for (station_id,) in db.query(Station.id).all()}
        stations_by_code = {}
        for station_id, code in db.query(Station.id, Station.code).filter(Station.code.isnot(None)).all():
            key = code.strip().upper()
            if key in stations_by_code and stations_by_code[key] != station_id:
                stations_by_code[key] = None
            else:
                stations_by_code[key] = station_id

        # 3. Save raw metadata
        meta = {
            "source_url": source_url,
            "downloaded_at": datetime.datetime.utcnow().isoformat(),
            "sha256": sha256_hash,
            "file_size": file_size,
            "parser_version": self.PARSER_VERSION,
            "schema_version": "1.0.0"
        }
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)

        # 4. Decompress and parse XLS files
        processed_files_count = 0
        parse_errors: List[Dict[str, str]] = []

        max_xls_files = max(1, min(int(max_xls_files), 15))
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            files = [info for info in z.infolist() if info.filename.lower().endswith(".xls")]
            if not files:
                raise ValueError("El archivo histórico no contiene hojas XLS.")
            total_unpacked = sum(info.file_size for info in files)
            if total_unpacked > self.MAX_ARCHIVE_BYTES:
                raise ValueError("El tamaño descomprimido de las hojas excede el límite permitido.")
            for info in files:
                xls_name = info.filename
                if xls_name in processed_files:
                    continue
                if processed_files_count >= max_xls_files:
                    break
                if info.file_size > self.MAX_XLS_BYTES:
                    raise ValueError(f"La hoja histórica {xls_name} supera el límite permitido.")
                raw_xls = z.read(xls_name)
                try:
                    wb = xlrd.open_workbook(file_contents=raw_xls)
                    sheet = wb.sheet_by_index(0)
                    # Header mapping
                    headers = [str(sheet.cell_value(0, c)).strip() for c in range(sheet.ncols)]
                    header_idx = {h: i for i, h in enumerate(headers)}
                    observations_to_insert = []
                    unmapped_this_file = {}

                    for r in range(1, sheet.nrows):
                        st_code = str(sheet.cell_value(r, header_idx.get("NombreEstacion", 0))).strip()
                        raw_var = str(sheet.cell_value(r, header_idx.get("Variable", 1))).strip()
                        raw_unit = str(sheet.cell_value(r, header_idx.get("Unidad", 2))).strip()
                        date_str = str(sheet.cell_value(r, header_idx.get("FechaInicio", 3))).strip()
                        val = sheet.cell_value(r, header_idx.get("Concentracion", 6))
                        msfl_code = str(sheet.cell_value(r, header_idx.get("MSFLCode", 7))).strip()

                        # Canonical variable lookup
                        can_var = self.VARIABLE_MAP.get(raw_var)
                        if not can_var:
                            for k, v in self.VARIABLE_MAP.items():
                                if k.lower() in raw_var.lower() or k.lower() in xls_name.lower():
                                    can_var = v
                                    break
                        if not can_var:
                            continue

                        # Value validation
                        try:
                            num_val = float(val)
                            if num_val < -900 or num_val > 9999:  # Filter null/flag values like -999
                                continue
                        except (ValueError, TypeError):
                            continue

                        # Parse timestamp e.g. "01/07/2026 12:00:00 am"
                        obs_dt = None
                        for fmt in ["%d/%m/%Y %I:%M:%S %p", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %I:%M %p"]:
                            try:
                                parsed = datetime.datetime.strptime(date_str, fmt)
                                obs_dt = parsed.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=-5))).astimezone(datetime.timezone.utc).replace(tzinfo=None)
                                break
                            except ValueError:
                                pass

                        if not obs_dt:
                            continue

                        station_key = st_code.upper()
                        station_id = stations_by_id.get(station_key)
                        if station_id is None:
                            station_id = stations_by_code.get(station_key)
                        if station_id is None:
                            unmapped_this_file[st_code or "[empty]"] = unmapped_this_file.get(st_code or "[empty]", 0) + 1
                            continue

                        # Quality status
                        quality_status = "good"
                        if msfl_code and msfl_code.lower() not in ["null", "0", "ok", ""]:
                            quality_status = "doubtful"

                        observations_to_insert.append({
                            "station_id": station_id,
                            "variable_id": can_var,
                            "observed_at": obs_dt,
                            "value": num_val,
                            "raw_value": str(val),
                            "unit": raw_unit or "µg/m³",
                            "quality_code": msfl_code,
                            "quality_status": quality_status,
                            "source": f"ideam_historical:{zip_filename}"
                        })

                    inserted = repo.bulk_insert_observations(observations_to_insert)
                    total_inserted += inserted
                    next_unmapped_station_counts = dict(unmapped_station_counts)
                    for code, count in unmapped_this_file.items():
                        next_unmapped_station_counts[code] = next_unmapped_station_counts.get(code, 0) + count
                    if unmapped_this_file:
                        logger.warning(
                            "Skipping historical rows without a catalog station archive=%s file=%s rows=%s",
                            zip_filename, xls_name, sum(unmapped_this_file.values()),
                        )
                    processed_files.add(xls_name)
                    processed_files_count += 1
                    payload = {
                        "processed_files": sorted(processed_files),
                        "total_files": len(files),
                        "pending_files": [item.filename for item in files if item.filename not in processed_files],
                        "unmapped_station_counts": next_unmapped_station_counts,
                    }
                    if checkpoint is None:
                        checkpoint = IngestionRun(
                            source_url=source_url,
                            sha256=sha256_hash,
                            file_size=file_size,
                            records_count=total_inserted,
                            parser_version=self.PARSER_VERSION,
                            schema_version="1.0.0",
                            status="partial",
                            error_message=json.dumps(payload, ensure_ascii=False),
                        )
                        db.add(checkpoint)
                    else:
                        checkpoint.records_count = total_inserted
                        checkpoint.status = "partial"
                        checkpoint.error_message = json.dumps(payload, ensure_ascii=False)
                    db.commit()
                    unmapped_station_counts = next_unmapped_station_counts
                except Exception as exc:
                    db.rollback()
                    logger.warning("Could not parse historical sheet file=%s archive=%s", xls_name, zip_filename, exc_info=True)
                    parse_errors.append({"file": xls_name, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
                    break

        pending_files = [info.filename for info in files if info.filename not in processed_files]
        if parse_errors:
            if checkpoint:
                checkpoint.error_message = json.dumps({
                    "processed_files": sorted(processed_files),
                    "total_files": len(files),
                    "pending_files": pending_files,
                    "unmapped_station_counts": unmapped_station_counts,
                    "last_error": parse_errors[0],
                }, ensure_ascii=False)
                db.commit()
            raise ValueError(f"No se pudo procesar la hoja histórica {parse_errors[0]['file']}.")

        if not pending_files and checkpoint:
            checkpoint.status = "completed"
            checkpoint.records_count = total_inserted
            checkpoint.error_message = json.dumps({
                "processed_files": sorted(processed_files),
                "total_files": len(files),
                "pending_files": [],
                "unmapped_station_counts": unmapped_station_counts,
            }, ensure_ascii=False)
            db.commit()

        return {
            "status": "completed" if not pending_files else "partial",
            "zip_filename": zip_filename,
            "sha256": sha256_hash,
            "xls_files_parsed": processed_files_count,
            "records_inserted": total_inserted,
            "unmapped_station_records": sum(unmapped_station_counts.values()),
            "unmapped_station_counts": unmapped_station_counts,
            "pending_files": pending_files,
            "parse_errors": parse_errors,
            "raw_lake_path": local_zip_path
        }

    def close(self):
        self.client.close()


def run_historical_backfill(
    db: Session,
    max_archives: int = 1,
    max_xls_files: int = 4,
) -> dict:
    """Process a bounded number of unprocessed historical archives.

    Each run picks up where the previous one stopped, records the archive list
    and the inserted counts in ``source_runs`` metadata (the checkpoint), and
    skips files already registered in ``ingestion_runs`` by URL.
    """
    started = datetime.datetime.utcnow()
    timer = time.monotonic()
    decision = JevDecisionEngine().decide_ingestion(
        "siata_historical", due=True,
        failure_count=ingestion_failure_count(db, "siata_historical"),
    )
    decision_record = persist_decision(db, decision)
    policy_metadata = decision_run_metadata(decision, decision_record)
    db.commit()

    if not decision.allowed:
        run = SourceRun(
            source_id="siata_historical",
            started_at=started,
            finished_at=datetime.datetime.utcnow(),
            status="skipped",
            records_count=0,
            latency_ms=int((time.monotonic() - timer) * 1000),
            error_message=decision.reason,
            metadata_json=json.dumps({"policy": policy_metadata}, ensure_ascii=False),
        )
        db.add(run)
        db.commit()
        return run.to_dict()

    manager = HistoricalLakeManager(timeout=60.0)
    results: list[dict] = []
    errors: list[dict] = []
    total_inserted = 0
    status = "empty"
    error_message: str | None = None
    metadata: dict[str, Any] = {}
    try:
        archives = manager.list_available_archives()
        ingested = {
            url.rsplit("/", 1)[-1]
            for (url,) in db.query(IngestionRun.source_url).filter(
                IngestionRun.status == "completed",
                IngestionRun.parser_version == HistoricalLakeManager.PARSER_VERSION,
            ).all()
            if url
        }
        pending = [name for name in archives if name not in ingested]
        selected = pending[:max(1, int(max_archives))]
        for name in selected:
            try:
                result = manager.ingest_archive(name, db, max_xls_files=max_xls_files)
                total_inserted += int(result.get("records_inserted", 0))
                results.append(result)
            except Exception as exc:
                db.rollback()
                message = f"{type(exc).__name__}: {str(exc)[:300]}"
                errors.append({"archive": name, "error": message})
                logger.warning("Historical archive failed archive=%s", name, exc_info=True)
        if any(result.get("status") == "partial" for result in results):
            status = "partial"
        elif errors and results:
            status = "partial"
        elif errors:
            status = "failed"
        elif results:
            status = "success"
        else:
            status = "empty" if not manager.last_list_error else "failed"
        completed_archives = sum(result.get("status") == "completed" for result in results)
        unmapped_station_counts: dict[str, int] = {}
        for result in results:
            for code, count in result.get("unmapped_station_counts", {}).items():
                unmapped_station_counts[code] = unmapped_station_counts.get(code, 0) + int(count)
        if not archives and manager.last_list_error:
            error_message = manager.last_list_error
        elif errors:
            error_message = "; ".join(item["error"] for item in errors)[:1000]
        metadata = {
            "policy": policy_metadata,
            "archives_discovered": len(archives),
            "archives_pending_before_run": len(pending),
            "archives_selected": selected,
            "archives_processed": completed_archives,
            "archives_in_progress": sum(result.get("status") == "partial" for result in results),
            "archives_with_errors": len(errors),
            "records_inserted": total_inserted,
            "unmapped_station_records": sum(unmapped_station_counts.values()),
            "unmapped_station_counts": unmapped_station_counts,
            "last_archive": selected[-1] if selected else None,
            "next_archive": pending[completed_archives] if completed_archives < len(pending) else None,
            "parse_errors": [error for result in results for error in result.get("parse_errors", [])][:20],
            "checkpoint": {
                "processed_archives_total": len(ingested) + completed_archives,
                "pending_after_run": max(0, len(pending) - completed_archives),
            },
        }
    finally:
        manager.close()

    run = SourceRun(
        source_id="siata_historical",
        started_at=started,
        finished_at=datetime.datetime.utcnow(),
        status=status,
        records_count=total_inserted,
        latency_ms=int((time.monotonic() - timer) * 1000),
        error_message=error_message,
        metadata_json=json.dumps(metadata, ensure_ascii=False, default=str),
    )
    db.add(run)
    db.commit()
    return run.to_dict()


def run_scheduled_historical_job() -> dict:
    with get_db() as db:
        return run_historical_backfill(
            db,
            max_archives=_env_int("SIATA_HISTORICAL_MAX_ARCHIVES", 1),
            max_xls_files=_env_int("SIATA_HISTORICAL_MAX_XLS_FILES", 4),
        )


def _env_int(name: str, fallback: int) -> int:
    try:
        return int(os.getenv(name, str(fallback)))
    except ValueError:
        return fallback
