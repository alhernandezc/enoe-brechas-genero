"""Descarga y conversión de microdatos ENOE a caché parquet.

Política de datos: los microdatos NUNCA se versionan en git. Este módulo descarga
el zip trimestral de INEGI, extrae únicamente la tabla SDEM, la convierte a parquet
(todas las columnas como texto, fieles al CSV original) y borra el zip. El hash
sha256 del zip queda registrado en manifest_lock.csv para reproducibilidad.

La tabla SDEM contiene todas las variables sociodemográficas y los precodificados
laborales (clase1/clase2, emp_ppal, ingocup, etc.) que usa la capa de indicadores.
Las tablas COE1/COE2/HOG/VIV no se cachean en v1 por límite de disco; el código
las soporta vía el parámetro `table`.
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import polars as pl
import requests

from enoe import INTERIM_DIR, PKG_DIR

MANIFEST = PKG_DIR / "ingest" / "manifest.csv"
MANIFEST_LOCK = PKG_DIR / "ingest" / "manifest_lock.csv"
USER_AGENT = "enoe-brechas-genero (pipeline reproducible; contacto en README del repo)"
MIN_FREE_BYTES = 1_500_000_000  # aborta si quedan <1.5 GB libres


@dataclass
class Quarter:
    year: int
    quarter: int
    url: str
    bytes_expected: int

    @property
    def key(self) -> str:
        return f"{self.year}q{self.quarter}"

    @property
    def edition(self) -> str:
        """Edición del levantamiento según el patrón de URL verificado en el manifiesto."""
        if "enoe_n_" in self.url:
            return "ENOE-N"
        return "ENOE"


def read_manifest() -> list[Quarter]:
    rows = []
    with open(MANIFEST, newline="") as f:
        for r in csv.DictReader(f):
            if r["url"] == "MISSING":
                continue
            rows.append(Quarter(int(r["year"]), int(r["quarter"]), r["url"], int(r["bytes"])))
    return rows


def _sdem_member(zf: zipfile.ZipFile, q: Quarter) -> str:
    """Localiza la tabla SDEM dentro del zip (el nombre varía por vintage).

    Patrón laxo a propósito: el archivo de 2013T2 trae el typo `sdemtT213.csv`.
    """
    pat = re.compile(rf"sdem.*t{q.quarter}{q.year % 100:02d}\.csv$", re.IGNORECASE)
    matches = [n for n in zf.namelist() if pat.search(n)]
    if len(matches) != 1:
        raise ValueError(f"{q.key}: esperaba 1 SDEM, encontré {matches}")
    return matches[0]


def _table_member(zf: zipfile.ZipFile, q: Quarter, table: str) -> str:
    if table == "sdem":
        return _sdem_member(zf, q)
    pat = re.compile(rf"{table}t{q.quarter}{q.year % 100:02d}\.csv$", re.IGNORECASE)
    matches = [n for n in zf.namelist() if pat.search(n)]
    if len(matches) != 1:
        raise ValueError(f"{q.key}: esperaba 1 {table}, encontré {matches}")
    return matches[0]


def download_zip(q: Quarter, dest: Path, timeout: int = 300) -> str:
    """Descarga el zip trimestral; devuelve el sha256."""
    h = hashlib.sha256()
    with requests.get(q.url, stream=True, timeout=timeout, headers={"User-Agent": USER_AGENT}) as r:
        r.raise_for_status()
        ct = r.headers.get("Content-Type", "")
        if "zip" not in ct:
            raise ValueError(f"{q.key}: Content-Type inesperado {ct!r} (¿página de error de INEGI?)")
        with open(dest, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
                h.update(chunk)
    return h.hexdigest()


def csv_to_parquet(zip_path: Path, q: Quarter, out: Path, table: str = "sdem") -> int:
    """Extrae la tabla del zip y la escribe como parquet.

    Todas las columnas se leen como texto: la caché es una copia fiel del CSV de
    INEGI (los tipos se asignan en la capa de armonización). Nombres de columna
    en minúsculas. Devuelve el número de filas.
    """
    with zipfile.ZipFile(zip_path) as zf:
        member = _table_member(zf, q, table)
        with tempfile.TemporaryDirectory(dir=zip_path.parent) as td:
            extracted = Path(zf.extract(member, td))
            df = pl.read_csv(
                extracted,
                infer_schema=False,  # todo Utf8
                encoding="utf8-lossy",  # vintages viejos traen Latin-1 en columnas de texto
            )
    df.columns = [c.strip().lower() for c in df.columns]
    out.parent.mkdir(parents=True, exist_ok=True)
    df.write_parquet(out, compression="zstd", compression_level=9)
    return df.height


def _free_bytes(path: Path) -> int:
    return shutil.disk_usage(path).free


def ingest_quarter(q: Quarter, raw_dir: Path, force: bool = False) -> dict | None:
    """Descarga → parquet → borra zip. Devuelve registro para el lock, o None si ya existía."""
    out = INTERIM_DIR / "sdem" / f"{q.key}.parquet"
    if out.exists() and not force:
        return None
    if _free_bytes(raw_dir) < MIN_FREE_BYTES:
        raise RuntimeError(f"Espacio en disco insuficiente (<{MIN_FREE_BYTES / 1e9:.1f} GB libres)")
    raw_dir.mkdir(parents=True, exist_ok=True)
    zip_path = raw_dir / Path(q.url).name
    sha = download_zip(q, zip_path)
    try:
        n_rows = csv_to_parquet(zip_path, q, out)
    finally:
        zip_path.unlink(missing_ok=True)  # nunca conservamos microdatos crudos
    return {
        "quarter": q.key,
        "edition": q.edition,
        "url": q.url,
        "zip_sha256": sha,
        "sdem_rows": n_rows,
    }


def append_lock(record: dict) -> None:
    exists = MANIFEST_LOCK.exists()
    with open(MANIFEST_LOCK, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(record.keys()))
        if not exists:
            w.writeheader()
        w.writerow(record)


def run(sleep_s: float = 2.0, force: bool = False) -> None:
    """Ingesta completa, secuencial y con pausa entre descargas (cortesía con INEGI)."""
    from enoe import RAW_DIR

    quarters = read_manifest()
    done = skipped = 0
    for q in quarters:
        rec = ingest_quarter(q, RAW_DIR, force=force)
        if rec is None:
            skipped += 1
            continue
        append_lock(rec)
        done += 1
        print(f"[ingest] {q.key} ({q.edition}): {rec['sdem_rows']:,} filas", flush=True)
        time.sleep(sleep_s)
    print(f"[ingest] listo: {done} descargados, {skipped} ya en caché", flush=True)


if __name__ == "__main__":
    run()
