"""
GIS Processing Pipeline - Reprodução Bolfe et al. (2025)

Lógica principal:
  1. Carrega pastagem degradada (moderada + severa) do raster MapBiomas
  2. Carrega potencialidade agrícola natural IBGE (classes A1, A2, B)
  3. Aplica exclusões territoriais (TIs, quilombos, assentamentos, UCs)
  4. Calcula área potencial por bioma / estado / microrregião / município
  5. Salva shapefiles processados e tabelas CSV

Run: python scripts/03_process_gis.py
     (requer dados em data/raw/ - execute 01_download_data.py primeiro)
"""

import warnings
warnings.filterwarnings("ignore")

from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.mask import mask as rio_mask
from rasterio.warp import reproject, Resampling
from rasterio.features import shapes
from shapely.geometry import shape
from shapely.ops import unary_union
import fiona

ROOT = Path(__file__).parent.parent
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
PROCESSED = ROOT / "data" / "processed"
INTERIM.mkdir(exist_ok=True)
PROCESSED.mkdir(exist_ok=True)

CRS = "EPSG:4674"   # SIRGAS 2000 (used throughout)
CRS_AREA = "EPSG:5880"  # Policônica IBGE - equal-area for Brasil


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def load_vector(path: Path, crs=CRS) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(path)
    if gdf.crs is None or gdf.crs.to_epsg() != int(crs.split(":")[1]):
        gdf = gdf.to_crs(crs)
    return gdf


def area_ha(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Add area_ha column using equal-area CRS."""
    gdf_ea = gdf.to_crs(CRS_AREA)
    gdf["area_ha"] = gdf_ea.geometry.area / 1e4
    return gdf


def raster_to_vector(raster_path: Path, class_values: list[int]) -> gpd.GeoDataFrame:
    """Convert raster classes to vector polygons."""
    with rasterio.open(raster_path) as src:
        data = src.read(1)
        transform = src.transform
        crs = src.crs

    mask_arr = np.isin(data, class_values)
    results = [
        {"geometry": shape(geom), "class": val}
        for geom, val in shapes(mask_arr.astype(np.uint8), transform=transform)
        if val == 1
    ]
    if not results:
        return gpd.GeoDataFrame(columns=["geometry", "class"], crs=crs)
    gdf = gpd.GeoDataFrame(results, crs=crs)
    return gdf.to_crs(CRS)


# ---------------------------------------------------------------------------
# STEP 1 — Pastagem degradada (raster → vetor)
# ---------------------------------------------------------------------------

def load_pasture_degraded() -> gpd.GeoDataFrame:
    """
    Carrega o raster de degradação de pastagem do MapBiomas.
    Classes: 2 = moderada, 3 = severa
    """
    raster_path = RAW / "pastagem" / "pasture_degradation_2022.tif"
    if not raster_path.exists():
        raise FileNotFoundError(
            f"Raster não encontrado: {raster_path}\n"
            "Execute o script GEE (gee/02_gee_export_pasture.js) primeiro "
            "e salve o resultado em data/raw/pastagem/"
        )

    print("[1] Convertendo raster de degradação → vetor...")
    gdf = raster_to_vector(raster_path, class_values=[2, 3])  # moderada + severa

    # Separar classes
    gdf_mod = raster_to_vector(raster_path, class_values=[2]).copy()
    gdf_mod["deg_class"] = "moderada"
    gdf_sev = raster_to_vector(raster_path, class_values=[3]).copy()
    gdf_sev["deg_class"] = "severa"

    gdf_all = pd.concat([gdf_mod, gdf_sev], ignore_index=True)
    gdf_all = gpd.GeoDataFrame(gdf_all, crs=CRS)

    out = INTERIM / "pastagem_degradada.gpkg"
    gdf_all.to_file(out, driver="GPKG")
    print(f"   Salvo: {out}  ({len(gdf_all):,} polígonos)")
    return gdf_all


# ---------------------------------------------------------------------------
# STEP 2 — Potencialidade agrícola IBGE (A1, A2, B = bom/muito bom/moderado)
# ---------------------------------------------------------------------------

def load_potencial_agricola() -> gpd.GeoDataFrame:
    """
    Carrega o shapefile de Potencialidade Agrícola Natural (IBGE 2022).
    Seleciona classes A1 (muito bom), A2 (bom) e B (moderado).
    Paper inclui A1+A2 como "very high + good" para conversão em lavoura.
    """
    candidates = list((RAW / "potencial_agricola").rglob("*.shp"))
    if not candidates:
        raise FileNotFoundError(
            "Shapefile de Potencialidade Agrícola não encontrado em data/raw/potencial_agricola/\n"
            "Execute 01_download_data.py primeiro."
        )

    print("[2] Carregando Potencialidade Agrícola IBGE...")
    gdf = load_vector(candidates[0])
    print(f"   Colunas: {list(gdf.columns)}")
    print(f"   Classes únicas: {gdf.iloc[:, -2].unique()}")  # última col não-geom

    # Detectar coluna de classe (pode variar: 'classe', 'POTENCIAL', 'CLASSE', etc.)
    class_col = None
    for col in gdf.columns:
        if col.upper() in ("CLASSE", "POTENCIAL", "CLASS", "CLASSIFICA", "POT_AGRIC"):
            class_col = col
            break
    if class_col is None:
        # Tentar heurística: coluna com valores A1, A2, B, C, D
        for col in gdf.select_dtypes(include="object").columns:
            vals = set(gdf[col].dropna().str.upper().unique())
            if vals & {"A1", "A2", "B"}:
                class_col = col
                break

    if class_col is None:
        raise ValueError(f"Coluna de classe não identificada. Colunas: {list(gdf.columns)}")

    print(f"   Coluna de classe: '{class_col}'")

    # Selecionar apenas A1, A2 e B (potencial bom a muito bom)
    gdf_boa = gdf[gdf[class_col].str.upper().isin(["A1", "A2", "B"])].copy()
    gdf_boa = gdf_boa.rename(columns={class_col: "pot_class"})

    out = INTERIM / "potencial_agricola_abc.gpkg"
    gdf_boa.to_file(out, driver="GPKG")
    print(f"   Salvo: {out}  ({len(gdf_boa):,} polígonos, classes A1/A2/B)")
    return gdf_boa


# ---------------------------------------------------------------------------
# STEP 3 — Exclusões territoriais
# ---------------------------------------------------------------------------

def load_exclusoes() -> gpd.GeoDataFrame:
    """Carrega e une todas as camadas de exclusão."""
    print("[3] Carregando camadas de exclusão...")
    gdfs = []

    exclusion_files = {
        "terras_indigenas": list((RAW / "exclusoes" / "terras_indigenas").rglob("*.shp")),
        "quilombolas":      list((RAW / "exclusoes").rglob("quilombolas*.geojson"))
                          + list((RAW / "exclusoes" / "quilombolas_incra").rglob("*.shp")),
        "assentamentos":    list((RAW / "exclusoes" / "assentamentos_incra").rglob("*.shp")),
        "ucs_federais":     list((RAW / "exclusoes" / "ucs_federais").rglob("*.shp")),
    }

    for name, files in exclusion_files.items():
        if not files:
            print(f"   [aviso] {name}: arquivo não encontrado, pulando")
            continue
        gdf = load_vector(files[0])
        gdf["exclusao"] = name
        gdfs.append(gdf[["geometry", "exclusao"]])
        print(f"   {name}: {len(gdf):,} feições")

    if not gdfs:
        print("   [aviso] Nenhuma camada de exclusão carregada")
        return gpd.GeoDataFrame(columns=["geometry", "exclusao"], crs=CRS)

    excl = pd.concat(gdfs, ignore_index=True)
    excl = gpd.GeoDataFrame(excl, crs=CRS)

    # Dissolver para uma geometria única de exclusão
    excl_union = gpd.GeoDataFrame(
        geometry=[unary_union(excl.geometry)], crs=CRS
    )

    out = INTERIM / "exclusoes_unidas.gpkg"
    excl_union.to_file(out, driver="GPKG")
    print(f"   Exclusões unidas salvas: {out}")
    return excl_union


# ---------------------------------------------------------------------------
# STEP 4 — Cruzamento principal e aplicação de exclusões
# ---------------------------------------------------------------------------

def calcular_potencial(
    pastagem_deg: gpd.GeoDataFrame,
    potencial: gpd.GeoDataFrame,
    exclusoes: gpd.GeoDataFrame,
) -> gpd.GeoDataFrame:
    """
    Interseciona pastagem degradada com potencial agrícola A1/A2/B,
    depois remove áreas de exclusão.
    """
    print("[4] Calculando potencial de expansão agrícola...")

    # Interseção: pastagem degradada ∩ potencial A1/A2/B
    print("   Intersecionando pastagem degradada com potencial agrícola...")
    potencial_deg = gpd.overlay(pastagem_deg, potencial, how="intersection")
    print(f"   Resultado bruto: {len(potencial_deg):,} polígonos")

    # Remover exclusões
    if not exclusoes.empty and len(exclusoes) > 0 and not exclusoes.geometry.is_empty.all():
        print("   Subtraindo áreas de exclusão...")
        resultado = gpd.overlay(potencial_deg, exclusoes, how="difference")
    else:
        resultado = potencial_deg.copy()
        print("   [aviso] Sem exclusões aplicadas")

    # Calcular área em hectares
    resultado = area_ha(resultado)
    resultado = resultado[resultado["area_ha"] > 1].copy()  # remover sliver < 1 ha

    print(f"   Polígonos finais: {len(resultado):,}")
    print(f"   Área total: {resultado['area_ha'].sum():,.0f} ha")

    out = PROCESSED / "potencial_expansao_agricola.gpkg"
    resultado.to_file(out, driver="GPKG")
    print(f"   Salvo: {out}")
    return resultado


# ---------------------------------------------------------------------------
# STEP 5 — Tabelas por escala (bioma, estado, microrregião, município)
# ---------------------------------------------------------------------------

def gerar_tabelas(resultado: gpd.GeoDataFrame):
    print("[5] Gerando tabelas por escala...")

    scales = {
        "biomas":       list((RAW / "limites" / "biomas_250mil").rglob("*.shp")),
        "estados":      list((RAW / "limites" / "estados_2022").rglob("*.shp")),
        "microrregioes":list((RAW / "limites" / "microrregioes_2022").rglob("*.shp")),
        "municipios":   list((RAW / "limites" / "municipios_2022").rglob("*.shp")),
    }

    tables = {}
    for scale, files in scales.items():
        if not files:
            print(f"   [aviso] {scale}: shapefile não encontrado, pulando")
            continue

        limites = load_vector(files[0])
        print(f"   {scale}: {len(limites):,} unidades")

        # Interseção espacial para atribuir unidade territorial
        joined = gpd.sjoin(resultado, limites, how="left", predicate="intersects")

        # Identificar coluna de nome
        name_col = None
        for col in limites.columns:
            if col.upper() in ("NM_MUN", "NM_UF", "NM_MICRO", "NM_BIOMA",
                               "NOME", "NM_ESTADO", "SIGLA_UF"):
                name_col = col
                break

        if name_col is None:
            name_col = [c for c in limites.columns if c != "geometry"][0]

        # Agrupar por classe de degradação e potencial
        group_cols = [f"{name_col}_right" if f"{name_col}_right" in joined.columns else name_col]
        if "deg_class" in joined.columns:
            group_cols.append("deg_class")
        if "pot_class" in joined.columns:
            group_cols.append("pot_class")

        tab = joined.groupby(group_cols)["area_ha"].sum().reset_index()
        tab.columns = list(tab.columns[:-1]) + ["area_ha"]
        tab = tab.sort_values("area_ha", ascending=False)

        out = ROOT / "outputs" / "tables" / f"tabela_{scale}.csv"
        out.parent.mkdir(exist_ok=True)
        tab.to_csv(out, index=False)
        tables[scale] = tab
        print(f"   Tabela {scale} salva: {out}")
        print(tab.head(10).to_string(index=False))
        print()

    return tables


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("Pipeline GIS - Reprodução Bolfe et al. 2025")
    print("=" * 60)

    pastagem_deg = load_pasture_degraded()
    potencial = load_potencial_agricola()
    exclusoes = load_exclusoes()
    resultado = calcular_potencial(pastagem_deg, potencial, exclusoes)
    tabelas = gerar_tabelas(resultado)

    print("\n[done] Pipeline concluído.")
    print("       Próximo passo: python scripts/04_generate_maps.py")
