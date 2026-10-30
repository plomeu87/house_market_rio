# AGENTS.md

## Objetivo
ETL das transações de ITBI do Rio de Janeiro (raw -> interim -> processed) e app
de conferência visual. Priorizar reprodutibilidade, código enxuto e legível e
verificações simples antes de concluir mudanças.

## Comandos
- Ambiente: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
- Pipeline: `python -m src.pipeline` (ou `--etapa enriquecer` para pular a leitura das planilhas)
- Testes: `python -m unittest discover -s tests -t .`
- App: `streamlit run app.py`

## Regras
### Sempre
- Rodar os testes e o pipeline após mudar leitura, colunas ou transformações,
  conferindo o resumo impresso (cobertura de coordenadas, origem do bairro, zonas).
- Documentar em `docs/` o que mudar no comportamento de uma etapa; o `README.md`
  fica com a visão geral.
- Manter `data/raw/` intacto: tudo em `interim/`, `processed/` e `aux/` é regenerável.

### Perguntar antes
- Renomear colunas do esquema de `data/processed/itbi.parquet`.
- Mudar a estrutura de diretórios.
- Adicionar dependências.

### Nunca
- Commitar dados, segredos ou chaves.

## Convenções
- Python 3.10+, `pathlib`, pandas vetorizado (aplicar funções por valor distinto, não por linha).
- Nomes de colunas em minúsculas com `_` e unidade no fim (`area_m2`, `valor_declarado_brl`).
- Endereços e bairros em caixa alta, sem acentos.
