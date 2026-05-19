"""
Mapas de viabilidade econômica da conversão de pastagens degradadas
Reproduz análise para o Paper 2.

Figuras geradas:
  fig_econ_1_vpl_nacional.png      — VPL por município (mapa coroplético)
  fig_econ_2_viabilidade.png       — Mapa binário viável/inviável por município
  fig_econ_3_sensibilidade.png     — Gráfico de sensibilidade VPL × taxa de desconto
  fig_econ_4_payback.png           — Mapa de payback period por bioma
  fig_econ_5_cenarios_bioma.png    — Gráfico de barras VPL por bioma/degradação/cenário
  fig_econ_6_breakeven.png         — Preço mínimo de soja para viabilidade por bioma

Run: python scripts/07_economic_maps.py
"""

import warnings
warnings.filterwarnings("ignore")

from pathlib import Path
import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.colors as mcolors
from matplotlib.colors import TwoSlopeNorm, LinearSegmentedColormap
import contextily as ctx

ROOT = Path(__file__).parent.parent
ECON_OUT = ROOT / "data" / "processed" / "economico"
PROCESSED = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
TABLES = ROOT / "outputs" / "tables"
FIGS = ROOT / "outputs" / "figures"
FIGS.mkdir(exist_ok=True)

CRS_WEB = "EPSG:3857"
CRS = "EPSG:4674"

BIOME_COLORS = {
    "Amazônia": "#1a7d2f", "Cerrado": "#e8a020",
    "Mata Atlântica": "#2d6e2d", "Caatinga": "#c8a000",
    "Pantanal": "#4a90d9", "Pampa": "#7fbf7f",
}


def load_estados():
    files = list((RAW / "limites" / "estados_2022").rglob("*.shp"))
    if files:
        return gpd.read_file(files[0]).to_crs(CRS_WEB)
    return None


# ---------------------------------------------------------------------------
# FIG 1: Mapa coroplético de VPL por município (6% a.a.)
# ---------------------------------------------------------------------------

def mapa_vpl_nacional():
    print("[1] Mapa de VPL por município...")

    gpkg = ECON_OUT / "viabilidade_municipios.gpkg"
    if not gpkg.exists():
        print("   [aviso] viabilidade_municipios.gpkg não encontrado, pulando")
        return

    gdf = gpd.read_file(gpkg).to_crs(CRS_WEB)
    col = "vpl_6pct"
    if col not in gdf.columns:
        print(f"   [aviso] coluna '{col}' não encontrada")
        return

    gdf = gdf.dropna(subset=[col])

    fig, ax = plt.subplots(figsize=(14, 12))

    # Paleta divergente: vermelho (VPL < 0) → branco → verde (VPL > 0)
    vmax = gdf[col].abs().quantile(0.95)
    norm = TwoSlopeNorm(vmin=-vmax, vcenter=0, vmax=vmax)
    cmap = "RdYlGn"

    gdf.plot(column=col, ax=ax, cmap=cmap, norm=norm,
             linewidth=0.05, edgecolor="gray", alpha=0.9)

    estados = load_estados()
    if estados is not None:
        estados.boundary.plot(ax=ax, color="black", linewidth=0.6, alpha=0.5)

    try:
        ctx.add_basemap(ax, source=ctx.providers.CartoDB.PositronNoLabels, zoom=4)
    except Exception:
        pass

    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    plt.colorbar(sm, ax=ax, shrink=0.6, label="VPL (R$/ha) — taxa 6% a.a.", pad=0.02)

    ax.set_title(
        "Valor Presente Líquido da Conversão de Pastagens Degradadas em Lavoura\n"
        "Taxa de desconto: 6% a.a. | Horizonte: 15 anos | Cultura: Soja",
        fontsize=12, pad=15
    )
    ax.set_axis_off()

    out = FIGS / "fig_econ_1_vpl_nacional.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# FIG 2: Mapa binário viável / inviável
# ---------------------------------------------------------------------------

def mapa_viabilidade_binario():
    print("[2] Mapa de viabilidade binária...")

    gpkg = ECON_OUT / "viabilidade_municipios.gpkg"
    if not gpkg.exists():
        print("   [aviso] viabilidade_municipios.gpkg não encontrado, pulando")
        return

    gdf = gpd.read_file(gpkg).to_crs(CRS_WEB)

    fig, axes = plt.subplots(1, 3, figsize=(21, 8))
    cenarios = [
        ("viavel_6pct", "6% a.a.\n(sem carbono)"),
        ("viavel_12pct", "12% a.a.\n(sem carbono)"),
        ("viavel_6pct_esg", "6% a.a.\n(com crédito carbono)"),
    ]

    for ax, (col, titulo) in zip(axes, cenarios):
        if col not in gdf.columns:
            ax.set_title(f"{titulo}\n(dados indisponíveis)")
            ax.set_axis_off()
            continue

        cores = gdf[col].map({True: "#27ae60", False: "#e74c3c"}).fillna("#cccccc")
        gdf.plot(ax=ax, color=cores, linewidth=0.05, edgecolor="gray", alpha=0.9)

        estados = load_estados()
        if estados is not None:
            estados.boundary.plot(ax=ax, color="black", linewidth=0.5, alpha=0.4)

        try:
            ctx.add_basemap(ax, source=ctx.providers.CartoDB.PositronNoLabels, zoom=4)
        except Exception:
            pass

        n_viavel = gdf[col].sum() if col in gdf.columns else 0
        n_total = gdf[col].notna().sum() if col in gdf.columns else 0
        pct = n_viavel / n_total * 100 if n_total > 0 else 0

        patches = [
            mpatches.Patch(color="#27ae60", label=f"Viável ({pct:.0f}%)"),
            mpatches.Patch(color="#e74c3c", label=f"Inviável ({100-pct:.0f}%)"),
        ]
        ax.legend(handles=patches, loc="lower left", fontsize=8)
        ax.set_title(f"Taxa {titulo}", fontsize=10)
        ax.set_axis_off()

    fig.suptitle(
        "Viabilidade Econômica da Conversão de Pastagens Degradadas em Lavoura de Soja\n"
        "(pastagens com potencial agrícola A1/A2/B — Brasil 2022)",
        fontsize=12, y=1.01
    )

    out = FIGS / "fig_econ_2_viabilidade.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# FIG 3: Gráfico de sensibilidade — VPL × taxa de desconto por bioma
# ---------------------------------------------------------------------------

def grafico_sensibilidade():
    print("[3] Gráfico de sensibilidade VPL × taxa de desconto...")

    tabela_path = TABLES / "tabela_viabilidade_por_bioma.csv"
    if not tabela_path.exists():
        print("   [aviso] tabela_viabilidade_por_bioma.csv não encontrado, pulando")
        return

    df = pd.read_csv(tabela_path)

    fig, axes = plt.subplots(1, 2, figsize=(14, 6))
    taxas = np.linspace(0.02, 0.25, 50)
    HORIZONTE = 15

    for ax, deg in zip(axes, ["moderada", "severa"]):
        subset = df[df["degradacao"] == deg]
        for _, row in subset.iterrows():
            bioma = row["bioma"]
            investimento = row["investimento_R$_ha"]
            lucro_op = row["lucro_op_R$_ha_ano"]

            vpls = []
            for r in taxas:
                fluxos = [-investimento] + [lucro_op] * HORIZONTE
                v = sum(fc / (1 + r) ** t for t, fc in enumerate(fluxos))
                vpls.append(v)

            color = BIOME_COLORS.get(bioma, "gray")
            ax.plot(taxas * 100, vpls, label=bioma, color=color, linewidth=2)

        ax.axhline(0, color="black", linewidth=1, linestyle="--", alpha=0.5)
        ax.axvline(6, color="blue", linewidth=0.8, linestyle=":", alpha=0.6, label="6% (crédito rural)")
        ax.axvline(12, color="red", linewidth=0.8, linestyle=":", alpha=0.6, label="12% (oportunidade)")

        ax.set_xlabel("Taxa de desconto (% a.a.)", fontsize=10)
        ax.set_ylabel("VPL (R$/ha)", fontsize=10)
        ax.set_title(f"Degradação {deg.capitalize()}", fontsize=11)
        ax.legend(fontsize=7, loc="upper right")
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"R${x:,.0f}"))
        ax.grid(alpha=0.3)

    fig.suptitle(
        "Sensibilidade do VPL à Taxa de Desconto — Conversão para Lavoura de Soja\n"
        "(por bioma, horizonte 15 anos, cultura soja)",
        fontsize=12
    )
    plt.tight_layout()

    out = FIGS / "fig_econ_3_sensibilidade.png"
    fig.savefig(out, dpi=200)
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# FIG 4: Gráfico de barras — VPL por bioma/degradação/cenário
# ---------------------------------------------------------------------------

def grafico_cenarios_bioma():
    print("[4] Gráfico de cenários por bioma...")

    tabela_path = TABLES / "tabela_viabilidade_por_bioma.csv"
    if not tabela_path.exists():
        print("   [aviso] tabela não encontrada, pulando")
        return

    df = pd.read_csv(tabela_path)
    biomas = df["bioma"].unique()
    x = np.arange(len(biomas))
    w = 0.18

    fig, axes = plt.subplots(1, 2, figsize=(16, 6), sharey=False)

    for ax, deg in zip(axes, ["moderada", "severa"]):
        sub = df[df["degradacao"] == deg].set_index("bioma")

        cols_cenarios = {
            "VPL 6% a.a.":             ("vpl_6pct_R$_ha", "#3498db"),
            "VPL 12% a.a.":            ("vpl_12pct_R$_ha", "#e74c3c"),
            "VPL 6% vs Pecuária":      ("vpl_6pct_vs_pec_R$_ha", "#9b59b6"),
            "VPL 6% + Carbono":        ("vpl_6pct_com_carbono_R$_ha", "#27ae60"),
        }

        for i, (label, (col, color)) in enumerate(cols_cenarios.items()):
            vals = [sub.loc[b, col] if b in sub.index else 0 for b in biomas]
            bars = ax.bar(x + i * w, vals, w * 0.9, label=label, color=color, alpha=0.85)

        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_xticks(x + w * 1.5)
        ax.set_xticklabels([b.split()[0] for b in biomas], rotation=25, ha="right", fontsize=8)
        ax.set_ylabel("VPL (R$/ha)", fontsize=9)
        ax.set_title(f"Degradação {deg.capitalize()}", fontsize=10)
        ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"R${v/1000:.0f}k"))
        ax.legend(fontsize=7, loc="upper right")
        ax.grid(axis="y", alpha=0.3)

    fig.suptitle(
        "VPL da Conversão para Lavoura de Soja por Bioma e Cenário\n"
        "(horizonte 15 anos | valores em R$/ha)",
        fontsize=12
    )
    plt.tight_layout()

    out = FIGS / "fig_econ_5_cenarios_bioma.png"
    fig.savefig(out, dpi=200)
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# FIG 5: Preço mínimo de viabilidade (break-even price) por bioma
# ---------------------------------------------------------------------------

def grafico_breakeven():
    print("[5] Gráfico de break-even price por bioma...")

    tabela_path = TABLES / "tabela_viabilidade_por_bioma.csv"
    if not tabela_path.exists():
        print("   [aviso] tabela não encontrada, pulando")
        return

    df = pd.read_csv(tabela_path)
    HORIZONTE = 15
    TAXA = 0.06

    def preco_breakeven(investimento, produtividade_sc, custo_op):
        """
        Encontra o preço (R$/sc) que torna VPL = 0.
        VPL = 0 → receita_anual = investimento / VP_fator + custo_op
        VP_fator = Σ 1/(1+r)^t para t=1..n
        """
        vp_fator = sum(1 / (1 + TAXA) ** t for t in range(1, HORIZONTE + 1))
        receita_minima = investimento / vp_fator + custo_op
        return receita_minima / produtividade_sc  # R$/sc

    biomas_ord = sorted(df["bioma"].unique())
    fig, ax = plt.subplots(figsize=(12, 6))

    precos_reais = {
        "Amazônia": 142, "Cerrado": 148, "Mata Atlântica": 163,
        "Caatinga": 145, "Pantanal": 152, "Pampa": 159,
    }

    CONAB_CUSTO = {
        "Amazônia": 5680, "Cerrado": 5420, "Mata Atlântica": 5250,
        "Caatinga": 5650, "Pantanal": 5310, "Pampa": 5050,
    }
    PRODUT = {
        "Amazônia": 52, "Cerrado": 58, "Mata Atlântica": 50,
        "Caatinga": 42, "Pantanal": 48, "Pampa": 55,
    }

    x = np.arange(len(biomas_ord))
    w = 0.3

    for i, deg in enumerate(["moderada", "severa"]):
        breakevens = []
        for bioma in biomas_ord:
            row = df[(df["bioma"] == bioma) & (df["degradacao"] == deg)]
            if row.empty:
                breakevens.append(0)
                continue
            inv = row["investimento_R$_ha"].values[0]
            prod = PRODUT.get(bioma, 55)
            custo = CONAB_CUSTO.get(bioma, 5400)
            breakevens.append(preco_breakeven(inv, prod, custo))

        bars = ax.bar(
            x + i * w, breakevens, w * 0.9,
            label=f"Degradação {deg}",
            color=["#e74c3c", "#f39c12"][i], alpha=0.85
        )
        for bar, val in zip(bars, breakevens):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                    f"R${val:.0f}", ha="center", va="bottom", fontsize=7)

    # Preço real de mercado por bioma
    preco_vals = [precos_reais.get(b, 150) for b in biomas_ord]
    ax.scatter(x + w * 0.5, preco_vals, color="darkgreen", zorder=5,
               s=80, marker="D", label="Preço mercado 2022 (R$/sc)")
    for xi, pv in zip(x + w * 0.5, preco_vals):
        ax.text(xi, pv + 1.5, f"R${pv}", ha="center", va="bottom",
                fontsize=7, color="darkgreen")

    ax.set_xticks(x + w * 0.5)
    ax.set_xticklabels(biomas_ord, rotation=20, ha="right")
    ax.set_ylabel("Preço mínimo de soja (R$/saca 60kg)", fontsize=10)
    ax.set_title(
        "Preço Mínimo de Soja para Viabilidade da Conversão por Bioma\n"
        f"(taxa {TAXA*100:.0f}% a.a., horizonte {HORIZONTE} anos)",
        fontsize=12
    )
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    ax.set_ylim(0, max(max(preco_vals), 250) * 1.15)
    plt.tight_layout()

    out = FIGS / "fig_econ_6_breakeven.png"
    fig.savefig(out, dpi=200)
    plt.close()
    print(f"   Salvo: {out}")


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("Geração de Mapas Econômicos — Paper 2")
    print("=" * 60)

    mapa_vpl_nacional()
    mapa_viabilidade_binario()
    grafico_sensibilidade()
    grafico_cenarios_bioma()
    grafico_breakeven()

    print(f"\n[done] Figuras salvas em {FIGS}/")
