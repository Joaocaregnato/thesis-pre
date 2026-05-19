# Reprodução: Bolfe et al. (2025) — Pastagens Degradadas no Brasil

Reprodução de:
> Bolfe, É.L., Bayma, G., Sano, E.E., Victoria, D.C., Bergier, I., Massruhá, S.M.F.S., Oliveira, A.F. (2025).
> *Multiscale Assessment of Agricultural Expansion Potential in Degraded Pasturelands in Brazil Using Geospatial Data.*
> ISPRS Annals of the Photogrammetry, Remote Sensing and Spatial Information Sciences, X-3/W4-2025.
> DOI: 10.5194/isprs-annals-X-3-W4-2025-41-2026

## Estrutura do projeto

```
thesis-pre/
├── data/
│   ├── raw/                    # Dados brutos baixados (não versionados)
│   │   ├── pastagem/           # Raster de degradação (exportado do GEE)
│   │   ├── potencial_agricola/ # Shapefile IBGE potencialidade agrícola 2022
│   │   ├── exclusoes/          # TIs, quilombos, assentamentos, UCs
│   │   ├── limites/            # Municípios, estados, biomas, microrregiões
│   │   ├── infraestrutura/     # Rodovias DNIT, armazéns CONAB
│   │   └── zoneamento/         # ZARC MAPA
│   ├── interim/                # Dados processados intermediários
│   └── processed/              # Resultados finais do pipeline GIS
├── gee/
│   └── 02_gee_export_pasture.js  # Script Google Earth Engine
├── scripts/
│   ├── 01_download_data.py     # Download automático das camadas públicas
│   ├── 03_process_gis.py       # Pipeline GIS de cruzamento
│   └── 04_generate_maps.py     # Geração de mapas e figuras
├── outputs/
│   ├── figures/                # Mapas gerados
│   └── tables/                 # Tabelas CSV por escala
└── requirements.txt
```

## Instalação

```bash
pip install -r requirements.txt
```

## Reprodução passo a passo

### Passo 1 — Baixar dados públicos
```bash
python scripts/01_download_data.py
```
Baixa automaticamente: limites IBGE, potencialidade agrícola, exclusões (TIs, UCs, quilombos, assentamentos), infraestrutura.

### Passo 2 — Exportar dados de pastagem do Google Earth Engine

1. Acesse [code.earthengine.google.com](https://code.earthengine.google.com/)
2. Cole o conteúdo de `gee/02_gee_export_pasture.js`
3. Execute e aguarde os Tasks completarem
4. Baixe os GeoTIFFs do Google Drive para `data/raw/pastagem/`

**Assets usados:**
- Degradação de pastagem: `projects/mapbiomas-public/assets/brazil/lulc/collection10/mapbiomas_brazil_collection10_pasture_vigor_v3`
- LULC 2022: `projects/mapbiomas-public/assets/brazil/lulc/collection9/mapbiomas_brazil_collection9_integration_v3`

Alternativamente, baixe diretamente em [atlasdaspastagens.ufg.br](https://atlasdaspastagens.ufg.br/).

### Passo 3 — Processar GIS
```bash
python scripts/03_process_gis.py
```
Executa o cruzamento: pastagem degradada (moderada + severa) × potencial agrícola (A1/A2/B) − exclusões territoriais.

### Passo 4 — Gerar mapas
```bash
python scripts/04_generate_maps.py
```
Gera as figuras em `outputs/figures/`.

## Fontes dos dados

| Dado | Fonte | Referência |
|------|-------|-----------|
| Degradação de pastagem | MapBiomas / LAPIG-UFG | UFG (2022), MapBiomas Col. 10 |
| Potencialidade agrícola | IBGE | IBGE (2022) |
| Terras indígenas | FUNAI | FUNAI (2021) |
| Quilombolas | INCRA | INCRA (2021a) |
| Assentamentos rurais | INCRA | INCRA (2021b) |
| Unidades de conservação | MMA/CNUC | MMA (2019) |
| Biomas | MMA | MMA (2022) |
| Limites municipais | IBGE | IBGE (2024) |
| Rodovias | DNIT | DNIT (2021) |
| Zoneamento agrícola | MAPA | MAPA (2023) |

## Paper 2 — Viabilidade Econômica da Conversão

### Pergunta central
*Onde e sob quais condições a conversão de pastagens degradadas em lavoura é economicamente viável no Brasil?*

### Metodologia

**Modelo de VPL por hectare:**
```
VPL = Σ [ (Receita_t - Custo_operacional_t) / (1+r)^t ] - Investimento_0
```

| Componente | Dado | Fonte |
|---|---|---|
| `Investimento_0` | Custo recuperação + conversão (R$/ha) | FGV Agro (2023) |
| `Receita_t` | Produtividade (sc/ha) × preço soja (R$/sc) | IBGE PAM + CEPEA |
| `Custo_operacional_t` | Custo produção anual (R$/ha) | CONAB (2022/23) |
| `r` | 6% (crédito rural) e 12% (oportunidade) | — |
| Horizonte | 15 anos | — |
| Custo de oportunidade | Renda arrendamento pecuária (R$/ha/ano) | CNA/CONAB |
| Prêmio carbono (opcional) | R$ 150/ha/ano | estimativa conservadora |

### Scripts do Paper 2

```bash
python scripts/05_download_economic_data.py   # baixa PAM/CONAB/FGV
python scripts/06_economic_analysis.py        # calcula VPL/TIR/payback por município
python scripts/07_economic_maps.py            # gera figuras econômicas
```

### Figuras geradas

| Figura | Descrição |
|---|---|
| `fig_econ_1_vpl_nacional.png` | Mapa coroplético de VPL por município (6% a.a.) |
| `fig_econ_2_viabilidade.png` | Viável/inviável: 3 cenários (6%, 12%, com carbono) |
| `fig_econ_3_sensibilidade.png` | Curva de sensibilidade VPL × taxa de desconto por bioma |
| `fig_econ_5_cenarios_bioma.png` | Barras: VPL por bioma, degradação e cenário |
| `fig_econ_6_breakeven.png` | Preço mínimo de soja para viabilidade por bioma |

### Fontes econômicas

| Dado | Fonte |
|---|---|
| Custos de recuperação de pastagem (R$/ha) | FGV Agro - Obs. Bioeconomia (2023) |
| Produtividade de soja por município | IBGE PAM 2022 (SIDRA Tabela 1612) |
| Custos de produção de soja | CONAB planilhas 2022/23 |
| Preços de soja por estado | CEPEA/ESALQ indicadores 2022 |
| Renda de arrendamento pecuário | CNA/CONAB média regional |
