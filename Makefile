# Pipeline reproducible: clone → figuras con `make reproduce`
# Requiere uv (https://docs.astral.sh/uv/). Los microdatos se descargan de INEGI
# (~2.6 GB; la caché parquet ocupa ~1 GB). Nunca se versionan en git.

PY := uv run python
export PYTHONPATH := src

.PHONY: setup ingest harmonize inpc indicators validate figures dashboard reproduce test lint sample clean

setup:
	uv sync --all-groups

ingest:
	$(PY) -m enoe.ingest.download

inpc:
	$(PY) -m enoe.ingest.inpc

harmonize:
	$(PY) -m enoe.harmonize.build

indicators:
	$(PY) -m enoe.indicators.build

validate:
	$(PY) -m enoe.indicators.validate

figures:
	$(PY) -m enoe.viz.charts

dashboard:
	$(PY) -m enoe.viz.dashboard_data

reproduce: setup ingest inpc harmonize indicators validate figures dashboard
	@echo "Listo: indicadores en data/processed/, figuras en outputs/figures/, dashboard en dashboard/"

test:
	uv run pytest -q

lint:
	uv run ruff check src tests

clean:
	rm -rf data/interim/* data/processed/sdem_harmonized.parquet
