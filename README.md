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

## Próximos passos — Paper 2 (viabilidade econômica)

Cruzar o mapa de potencial de expansão com:
- Custos de conversão por tipo de degradação e bioma (FGV Agro, 2023)
- Preço de commodity esperado por município (acesso a mercado, frete)
- Custo de oportunidade da pecuária atual
- → VPL da conversão pastagem degradada → lavoura por pixel/município
