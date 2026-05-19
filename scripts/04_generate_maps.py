"""
Gera os mapas do paper Bolfe et al. (2025) reproduzidos.
Reproduz aproximadamente:
  - Figura 3: Mapa nacional de potencial de expansão agrícola em pastagens degradadas
  - Figura 4: Mapa por biomas
  - Figura 5/6: Detalhe por município (Semear Digital)

Run: python scripts/04_generate_maps.py
"""

import warnings
warnings.filterwarnings("ignore")

from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.colors as mcolors
import geopandas as gpd
import contextily as ctx

ROOT = Path(__file__).parent.parent
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
FIGS = ROOT / "outputs" / "figures"
FIGS.mkdir(exist_ok=True)

CRS_WEB = "EPSG:3857"   # para basemap
CRS = "EPSG:4674"


def load_vector(path: Path, crs=CRS) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(path)
    return gdf.to_crs(crs)


# ---------------------------------------------------------------------------
# MAPA 1: Nacional — potencial de expansão em pastagens degradadas
# ---------------------------------------------------------------------------

def mapa_nacional():
    print("[1] Mapa nacional de potencial de expansão...")

    potencial = load_vector(PROCESSED / "potencial_expansao_agricola.gpkg")
    brasil_files = list((RAW / "limites" / "estados_2022").rglob("*.shp"))
    if not brasil_files:
        print("   [aviso] Shapefile de estados não encontrado, mapa sem fronteiras")
        estados = None
    else:
        estados = load_vector(brasil_files[0])

    # Paleta de cores por combinação degradação × potencial
    color_map = {
        ("severa",    "A1"): "#8B0000",   # vermelho escuro - severa, muito bom
        ("severa",    "A2"): "#DC143C",   # vermelho - severa, bom
        ("severa",    "B"):  "#FF6347",   # laranja-avermelhado - severa, moderado
        ("moderada",  "A1"): "#FF8C00",   # laranja escuro - moderada, muito bom
        ("moderada",  "A2"): "#FFA500",   # laranja - moderada, bom
        ("moderada",  "B"):  "#FFD700",   # dourado - moderada, moderado
    }

    fig, ax = plt.subplots(1, 1, figsize=(14, 12))

    for (deg, pot), color in color_map.items():
        subset = potencial[
            (potencial.get("deg_class", pd.Series()) == deg) &
            (potencial.get("pot_class", pd.Series()) == pot)
        ]
        if not subset.empty:
            subset.to_crs(CRS_WEB).plot(ax=ax, color=color, linewidth=0, alpha=0.85)

    if estados is not None:
        estados.to_crs(CRS_WEB).boundary.plot(ax=ax, color="gray", linewidth=0.4, alpha=0.7)

    # Basemap
    try:
        ctx.add_basemap(ax, source=ctx.providers.CartoDB.PositronNoLabels, zoom=4)
    except Exception:
        pass  # sem internet ou sem contextily configurado

    # Legenda
    patches = [
        mpatches.Patch(color=c, label=f"{deg.capitalize()} / {pot}")
        for (deg, pot), c in color_map.items()
    ]
    ax.legend(handles=patches, loc="lower left", fontsize=8, title="Degradação / Potencial")

    ax.set_title(
        "Potencial para Expansão Agrícola em Pastagens Degradadas — Brasil 2022\n"
        "(Reprodução de Bolfe et al., 2025)",
        fontsize=13, pad=15
    )
    ax.set_axis_off()

    out = FIGS / "fig3_mapa_nacional.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# MAPA 2: Por bioma
# ---------------------------------------------------------------------------

def mapa_por_bioma():
    print("[2] Mapa por bioma...")

    potencial = load_vector(PROCESSED / "potencial_expansao_agricola.gpkg")
    bioma_files = list((RAW / "limites" / "biomas_250mil").rglob("*.shp"))
    if not bioma_files:
        print("   [aviso] Shapefile de biomas não encontrado, pulando")
        return

    biomas = load_vector(bioma_files[0])

    # Detectar coluna de nome do bioma
    name_col = None
    for col in biomas.columns:
        if "bioma" in col.lower() or "nome" in col.lower():
            name_col = col
            break
    if name_col is None:
        name_col = [c for c in biomas.columns if c != "geometry"][0]

    biome_colors = {
        "Amazônia":       "#1a7d2f",
        "Cerrado":        "#e8a020",
        "Mata Atlântica": "#2d6e2d",
        "Caatinga":       "#c8a000",
        "Pantanal":       "#4a90d9",
        "Pampa":          "#7fbf7f",
    }

    fig, axes = plt.subplots(2, 3, figsize=(18, 12))
    axes = axes.flatten()

    biome_names = biomas[name_col].unique()

    for i, biome_name in enumerate(biome_names[:6]):
        ax = axes[i]
        biome_geom = biomas[biomas[name_col] == biome_name]
        clip = gpd.clip(potencial, biome_geom.to_crs(CRS))

        color = biome_colors.get(biome_name, "#888888")

        biome_geom.to_crs(CRS_WEB).plot(ax=ax, color="#f0f0f0", edgecolor="gray", linewidth=0.5)
        if not clip.empty:
            clip.to_crs(CRS_WEB).plot(ax=ax, color=color, linewidth=0, alpha=0.8)

        try:
            ctx.add_basemap(ax, source=ctx.providers.CartoDB.PositronNoLabels, zoom=5)
        except Exception:
            pass

        area_total = clip.to_crs("EPSG:5880").geometry.area.sum() / 1e4 if not clip.empty else 0
        ax.set_title(f"{biome_name}\n{area_total:,.0f} ha", fontsize=10)
        ax.set_axis_off()

    fig.suptitle(
        "Potencial para Expansão Agrícola em Pastagens Degradadas por Bioma — Brasil 2022\n"
        "(Reprodução de Bolfe et al., 2025)",
        fontsize=12, y=1.01
    )

    out = FIGS / "fig4_mapas_por_bioma.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# MAPA 3: Municípios Semear Digital
# ---------------------------------------------------------------------------

SEMEAR_MUNICIPIOS = {
    "Alto Alegre":       "SP",
    "Caconde":           "SP",
    "Jacupiranga":       "SP",
    "Lagoinha":          "SP",
    "São Miguel Arcanjo":"SP",
    "Boa Vista do Tupim":"BA",
    "Ingaí":             "MG",
    "Guia Lopes da Laguna": "MS",
    "Breves":            "PA",
    "Vacaria":           "RS",
}

def mapa_semear_digital():
    print("[3] Mapas dos municípios Semear Digital...")

    potencial = load_vector(PROCESSED / "potencial_expansao_agricola.gpkg")
    mun_files = list((RAW / "limites" / "municipios_2022").rglob("*.shp"))
    if not mun_files:
        print("   [aviso] Shapefile de municípios não encontrado, pulando")
        return

    municipios = load_vector(mun_files[0])

    # Detectar colunas de nome e estado
    nm_col = next((c for c in municipios.columns if c.upper() in ("NM_MUN", "NOME")), None)
    uf_col = next((c for c in municipios.columns if c.upper() in ("SIGLA_UF", "UF", "CD_UF")), None)

    if nm_col is None:
        print("   [aviso] Coluna de nome do município não identificada")
        return

    fig, axes = plt.subplots(2, 5, figsize=(25, 10))
    axes = axes.flatten()

    for i, (mun_name, uf) in enumerate(SEMEAR_MUNICIPIOS.items()):
        ax = axes[i]
        if uf_col:
            mun = municipios[
                (municipios[nm_col].str.contains(mun_name, case=False, na=False)) &
                (municipios[uf_col].str.upper() == uf.upper())
            ]
        else:
            mun = municipios[municipios[nm_col].str.contains(mun_name, case=False, na=False)]

        if mun.empty:
            ax.set_title(f"{mun_name}/{uf}\n(não encontrado)", fontsize=8)
            ax.set_axis_off()
            continue

        clip = gpd.clip(potencial, mun.to_crs(CRS))
        mun.to_crs(CRS_WEB).plot(ax=ax, color="#f5f5f5", edgecolor="black", linewidth=0.8)
        if not clip.empty:
            clip.to_crs(CRS_WEB).plot(ax=ax, color="#e74c3c", linewidth=0, alpha=0.8)

        try:
            ctx.add_basemap(ax, source=ctx.providers.CartoDB.PositronNoLabels, zoom=10)
        except Exception:
            pass

        area = clip.to_crs("EPSG:5880").geometry.area.sum() / 1e4 if not clip.empty else 0
        ax.set_title(f"{mun_name}/{uf}\n{area:,.0f} ha", fontsize=8)
        ax.set_axis_off()

    fig.suptitle(
        "Potencial para Expansão Agrícola — Municípios Semear Digital\n"
        "(Reprodução de Bolfe et al., 2025)",
        fontsize=12
    )

    out = FIGS / "fig6_semear_digital.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# FIGURA: Gráfico de barras por bioma (reproduz tabela do paper)
# ---------------------------------------------------------------------------

def grafico_barras_bioma():
    print("[4] Gráfico de barras por bioma...")

    tabela_path = ROOT / "outputs" / "tables" / "tabela_biomas.csv"
    if not tabela_path.exists():
        print("   [aviso] tabela_biomas.csv não encontrada, pulando")
        return

    import pandas as pd
    df = pd.read_csv(tabela_path)

    # Agregar por bioma (sem separar por classe)
    name_col = [c for c in df.columns if c not in ("deg_class", "pot_class", "area_ha")][0]
    df_agg = df.groupby(name_col)["area_ha"].sum().sort_values(ascending=False) / 1e6  # Mha

    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.bar(df_agg.index, df_agg.values, color="#e67e22", edgecolor="white", linewidth=0.5)
    ax.set_ylabel("Área com potencial (milhões de ha)")
    ax.set_title(
        "Pastagens Degradadas com Potencial Agrícola por Bioma — Brasil 2022\n"
        "(Reprodução de Bolfe et al., 2025)"
    )
    ax.bar_label(bars, fmt="%.1f Mha", padding=3, fontsize=9)
    ax.set_ylim(0, df_agg.max() * 1.2)
    plt.xticks(rotation=15)
    plt.tight_layout()

    out = FIGS / "fig_barras_bioma.png"
    fig.savefig(out, dpi=200)
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import pandas as pd  # necessário para color_map check no mapa nacional

    print("=" * 60)
    print("Geração de Mapas - Reprodução Bolfe et al. 2025")
    print("=" * 60)

    mapa_nacional()
    mapa_por_bioma()
    mapa_semear_digital()
    grafico_barras_bioma()

    print(f"\n[done] Figuras salvas em {FIGS}/")
