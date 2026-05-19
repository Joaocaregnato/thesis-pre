"""
Download all public data layers needed to reproduce:
Bolfe et al. (2025) - Multiscale Assessment of Agricultural Expansion Potential
in Degraded Pasturelands in Brazil Using Geospatial Data
ISPRS Annals, X-3/W4-2025

Run: python scripts/01_download_data.py
"""

import os
import zipfile
import requests
from pathlib import Path
from tqdm import tqdm

ROOT = Path(__file__).parent.parent
DATA_RAW = ROOT / "data" / "raw"


def download_file(url: str, dest: Path, label: str = "") -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"  [skip] {label or dest.name} já existe")
        return True
    try:
        r = requests.get(url, stream=True, timeout=120)
        r.raise_for_status()
        total = int(r.headers.get("content-length", 0))
        with open(dest, "wb") as f, tqdm(
            total=total, unit="B", unit_scale=True, desc=label or dest.name, leave=False
        ) as bar:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
                bar.update(len(chunk))
        print(f"  [ok] {label or dest.name}")
        return True
    except Exception as e:
        print(f"  [erro] {label or dest.name}: {e}")
        return False


def unzip(src: Path, dest_dir: Path):
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src, "r") as z:
        z.extractall(dest_dir)


# ---------------------------------------------------------------------------
# 1. LIMITES TERRITORIAIS (IBGE)
# ---------------------------------------------------------------------------
def download_limites():
    print("\n[1/7] Limites territoriais (IBGE)")

    # Municípios 2022
    download_file(
        "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
        "malhas_municipais/municipio_2022/Brasil/BR/BR_Municipios_2022.zip",
        DATA_RAW / "limites" / "municipios_2022.zip",
        "Municípios 2022",
    )

    # Biomas
    download_file(
        "https://geoftp.ibge.gov.br/informacoes_ambientais/estudos_ambientais/"
        "biomas/vetores/Biomas_250mil.zip",
        DATA_RAW / "limites" / "biomas_250mil.zip",
        "Biomas IBGE 250k",
    )

    # Estados
    download_file(
        "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
        "malhas_municipais/municipio_2022/Brasil/BR/BR_UF_2022.zip",
        DATA_RAW / "limites" / "estados_2022.zip",
        "Estados 2022",
    )

    # Microrregiões
    download_file(
        "https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/"
        "malhas_municipais/municipio_2022/Brasil/BR/BR_Microrregioes_2022.zip",
        DATA_RAW / "limites" / "microrregioes_2022.zip",
        "Microrregiões 2022",
    )

    for f in (DATA_RAW / "limites").glob("*.zip"):
        unzip(f, DATA_RAW / "limites" / f.stem)
        print(f"  [unzip] {f.name}")


# ---------------------------------------------------------------------------
# 2. POTENCIALIDADE AGRÍCOLA NATURAL (IBGE 2022)
# ---------------------------------------------------------------------------
def download_potencial_agricola():
    print("\n[2/7] Potencialidade Agrícola Natural das Terras (IBGE 2022)")
    # Shapefile direto do geoftp
    download_file(
        "https://geoftp.ibge.gov.br/informacoes_ambientais/estudos_ambientais/"
        "macrocaracterizacao/vetor/potencialidade_agricola_natural_das_terras.zip",
        DATA_RAW / "potencial_agricola" / "potencialidade_agricola_ibge2022.zip",
        "Potencialidade Agrícola IBGE 2022",
    )
    z = DATA_RAW / "potencial_agricola" / "potencialidade_agricola_ibge2022.zip"
    if z.exists():
        unzip(z, DATA_RAW / "potencial_agricola" / "shapefile")
        print("  [unzip] potencialidade agrícola")


# ---------------------------------------------------------------------------
# 3. EXCLUSÕES AMBIENTAIS / TERRITORIAIS
# ---------------------------------------------------------------------------
def download_exclusoes():
    print("\n[3/7] Camadas de exclusão")

    layers = {
        # Unidades de Conservação Federais (MMA/CNUC)
        "ucs_federais": (
            "https://dados.mma.gov.br/dataset/44b6dc8a-dc82-4a84-8d95-1b0da7c73b8b/"
            "resource/fed6f070-3f69-4a69-a8dd-8e5e70b34af9/download/cnuc_2023_02.zip",
            DATA_RAW / "exclusoes" / "ucs_federais.zip",
        ),
        # Terras Indígenas (FUNAI) — via dados.gov.br
        "terras_indigenas": (
            "https://geoserver.funai.gov.br/geoserver/Funai/ows?"
            "service=WFS&version=1.0.0&request=GetFeature"
            "&typeName=Funai:ti_sirgas&outputFormat=SHAPE-ZIP",
            DATA_RAW / "exclusoes" / "terras_indigenas.zip",
        ),
        # Assentamentos INCRA
        "assentamentos": (
            "https://certificacao.incra.gov.br/csv_shp/export_shp.py?"
            "tipo=Assentamento&versao=0&tema=1&dados_lista=&dados_geo=1",
            DATA_RAW / "exclusoes" / "assentamentos_incra.zip",
        ),
    }

    for name, (url, dest) in layers.items():
        download_file(url, dest, name)
        if dest.exists():
            try:
                unzip(dest, DATA_RAW / "exclusoes" / name)
                print(f"  [unzip] {name}")
            except Exception as e:
                print(f"  [aviso] não foi possível descompactar {name}: {e}")

    # Quilombolas (INCRA) — GeoJSON via ArcGIS REST
    download_file(
        "https://incra.gov.br/espacial/rest/services/Quilombola/MapServer/0/"
        "query?where=1%3D1&outFields=*&f=geojson",
        DATA_RAW / "exclusoes" / "quilombolas_incra.geojson",
        "Quilombolas INCRA",
    )


# ---------------------------------------------------------------------------
# 4. INFRAESTRUTURA (DNIT rodovias + CONAB armazéns)
# ---------------------------------------------------------------------------
def download_infraestrutura():
    print("\n[4/7] Infraestrutura (rodovias + armazéns)")

    # Rodovias federais DNIT
    download_file(
        "https://servicos.dnit.gov.br/dados-abertos/api/v1/rodovias?format=shapefile",
        DATA_RAW / "infraestrutura" / "rodovias_dnit.zip",
        "Rodovias DNIT",
    )

    # Armazéns CONAB (CSV público)
    download_file(
        "https://www.conab.gov.br/armazenagem/capacidade-estatica-por-municipio/download",
        DATA_RAW / "infraestrutura" / "armazens_conab.csv",
        "Armazéns CONAB",
    )


# ---------------------------------------------------------------------------
# 5. ZONEAMENTO AGRÍCOLA DE RISCO CLIMÁTICO (MAPA/ZARC)
# ---------------------------------------------------------------------------
def download_zarc():
    print("\n[5/7] ZARC - Zoneamento Agrícola de Risco Climático (MAPA)")
    # Dados via ArcGIS REST - soja safra 2022/23 como proxy principal
    download_file(
        "https://geoserver.agricultura.gov.br/geoserver/ZARC/ows?"
        "service=WFS&version=1.0.0&request=GetFeature"
        "&typeName=ZARC:ZarcFavoravel&outputFormat=SHAPE-ZIP",
        DATA_RAW / "zoneamento" / "zarc_favoravel.zip",
        "ZARC favorável (WFS)",
    )


# ---------------------------------------------------------------------------
# 6. NOTA: PASTAGEM DEGRADADA vem do GEE (ver script 02_gee_pasture.py)
# ---------------------------------------------------------------------------
def print_gee_instructions():
    print("\n[6/7] Degradação de Pastagem (MapBiomas / GEE)")
    print(
        "  → Dados disponíveis no Google Earth Engine (requer conta gratuita).\n"
        "  → Execute: python scripts/02_gee_export_pasture.py\n"
        "  → Asset: projects/mapbiomas-public/assets/brazil/lulc/collection10/"
        "mapbiomas_brazil_collection10_pasture_vigor_v3\n"
        "  → Ou acesse o Atlas das Pastagens: https://atlasdaspastagens.ufg.br/"
        " (download manual por bioma/estado disponível na plataforma)"
    )


# ---------------------------------------------------------------------------
# 7. NOTA: MapBiomas LULC (identificar lavouras existentes)
# ---------------------------------------------------------------------------
def print_mapbiomas_instructions():
    print("\n[7/7] MapBiomas LULC Collection 9/10 (lavouras 2022)")
    print(
        "  → Disponível no GEE:\n"
        "  → Asset: projects/mapbiomas-public/assets/brazil/lulc/collection10/"
        "mapbiomas_brazil_collection10_integration_v2\n"
        "  → Execute: python scripts/02_gee_export_pasture.py"
    )


if __name__ == "__main__":
    print("=" * 60)
    print("Download de dados - Reprodução Bolfe et al. 2025")
    print("=" * 60)

    download_limites()
    download_potencial_agricola()
    download_exclusoes()
    download_infraestrutura()
    download_zarc()
    print_gee_instructions()
    print_mapbiomas_instructions()

    print("\n[done] Verifique os arquivos em data/raw/")
    print("       Próximo passo: python scripts/02_gee_export_pasture.py")
