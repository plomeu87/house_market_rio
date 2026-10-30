# Atalhos sobre o Poetry. Dependências em pyproject.toml; versões exatas em
# poetry.lock (versionado), o que garante o mesmo ambiente em qualquer clone.
#   make venv       cria/sincroniza .venv com o poetry.lock (inclui o grupo dev)
#   make test       testes offline
#   make pipeline   ETL completo (raw -> interim -> processed)
#   make app        app Streamlit + kepler.gl

POETRY ?= poetry

.PHONY: venv test pipeline app

venv:
	$(POETRY) sync

test:
	$(POETRY) run python -m unittest discover -s tests -t .

pipeline:
	$(POETRY) run python -m src.pipeline

app:
	$(POETRY) run streamlit run app.py
