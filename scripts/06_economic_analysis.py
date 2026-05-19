"""
Análise de Viabilidade Econômica da Conversão de Pastagens Degradadas

Metodologia:
  VPL = Σ [ (Receita_t - Custo_operacional_t) / (1+r)^t ] - Investimento_0

Onde:
  Investimento_0 = custo de recuperação (FGV) + custo de conversão para lavoura
  Receita_t      = produtividade (sc/ha) × preço médio (R$/sc)
  Custo_op_t     = custo de produção anual (CONAB, R$/ha)
  r              = taxa de desconto (6% e 12% — SELIC rural e custo oportunidade)
  t              = 1..15 anos

Saídas:
  - VPL por município e por bioma (com r=6% e r=12%)
  - TIR (Taxa Interna de Retorno) por bioma
  - Payback period por bioma
  - Mapa de viabilidade (VPL > 0 = viável)

Run: python scripts/06_economic_analysis.py
"""

import warnings
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
import geopandas as gpd
from pathlib import Path
from scipy.optimize import brentq

ROOT = Path(__file__).parent.parent
RAW_ECON = ROOT / "data" / "raw" / "economico"
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
ECON_OUT = ROOT / "data" / "processed" / "economico"
ECON_OUT.mkdir(parents=True, exist_ok=True)
TABLES = ROOT / "outputs" / "tables"
TABLES.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# PARÂMETROS DO MODELO
# ---------------------------------------------------------------------------

HORIZONTE_ANOS = 15       # horizonte de análise (anos)
TAXAS_DESCONTO = [0.06, 0.12]   # 6% (crédito rural) e 12% (custo de oportunidade)
ANO_BASE = 2022

# Custo de oportunidade da pecuária (arrendamento de pastagem, R$/ha/ano)
# Fonte: CONAB/CNA - média nacional por bioma
RENDA_PECUARIA_BIOMA = {
    "Amazônia":       320,
    "Cerrado":        580,
    "Mata Atlântica": 650,
    "Caatinga":       280,
    "Pantanal":       350,
    "Pampa":          500,
}

# Prêmio ESG/carbono (R$/ha/ano) - opcional, sensibilidade
PREMIO_CARBONO_HA_ANO = 150  # estimativa conservadora (~15 tCO2e × R$10/t)


# ---------------------------------------------------------------------------
# FUNÇÕES DE CÁLCULO
# ---------------------------------------------------------------------------

def calcular_fluxo_caixa(
    investimento: float,
    receita_anual: float,
    custo_op_anual: float,
    horizonte: int = HORIZONTE_ANOS,
) -> list[float]:
    """Retorna lista de fluxos de caixa: [FC_0, FC_1, ..., FC_n]"""
    fc = [-investimento]  # ano 0: investimento
    for _ in range(horizonte):
        fc.append(receita_anual - custo_op_anual)
    return fc


def vpl(fluxos: list[float], taxa: float) -> float:
    """Calcula o Valor Presente Líquido."""
    return sum(fc / (1 + taxa) ** t for t, fc in enumerate(fluxos))


def tir(fluxos: list[float]) -> float | None:
    """Calcula a Taxa Interna de Retorno."""
    try:
        # TIR existe apenas se há mudança de sinal nos fluxos
        if fluxos[0] >= 0:
            return None
        f = lambda r: sum(fc / (1 + r) ** t for t, fc in enumerate(fluxos))
        return brentq(f, -0.99, 10.0)
    except (ValueError, RuntimeError):
        return None


def payback(fluxos: list[float]) -> int | None:
    """Retorna o ano em que o fluxo acumulado fica positivo."""
    acumulado = 0
    for t, fc in enumerate(fluxos):
        acumulado += fc
        if acumulado > 0:
            return t
    return None


# ---------------------------------------------------------------------------
# ANÁLISE POR BIOMA
# ---------------------------------------------------------------------------

def analise_por_bioma() -> pd.DataFrame:
    print("[1] Análise econômica por bioma e nível de degradação...")

    custos = pd.read_csv(RAW_ECON / "fgv_custo_recuperacao_bioma.csv")
    produt = pd.read_csv(RAW_ECON / "produtividade_esperada_bioma.csv")
    precos_df = pd.read_csv(RAW_ECON / "precos_soja_estado_2022.csv")
    custo_prod = pd.read_csv(RAW_ECON / "conab_custo_producao_soja_2022.csv")

    # Preço médio nacional de soja (ponderado) como proxy bioma
    preco_nacional = precos_df["preco_medio_R$_sc60"].mean()
    custo_prod_nacional = custo_prod["custo_producao_R$_ha"].mean()

    # Preço médio por bioma (associando estados principais a biomas)
    bioma_estado_principal = {
        "Amazônia": "PA", "Cerrado": "MT", "Mata Atlântica": "SP",
        "Caatinga": "BA", "Pantanal": "MS", "Pampa": "RS",
    }
    preco_por_bioma = {
        bioma: precos_df[precos_df["estado"] == uf]["preco_medio_R$_sc60"].values[0]
        if uf in precos_df["estado"].values else preco_nacional
        for bioma, uf in bioma_estado_principal.items()
    }
    custo_prod_por_bioma = {
        bioma: custo_prod[custo_prod["estado"] == uf]["custo_producao_R$_ha"].values[0]
        if uf in custo_prod["estado"].values else custo_prod_nacional
        for bioma, uf in bioma_estado_principal.items()
    }

    rows = []
    for _, row in custos.iterrows():
        bioma = row["bioma"]
        deg = row["degradacao"]
        investimento = row["custo_total_R$_ha"]

        prod_sc = produt[produt["bioma"] == bioma]["produtividade_sc_ha"].values[0]
        preco_sc = preco_por_bioma.get(bioma, preco_nacional)
        custo_op = custo_prod_por_bioma.get(bioma, custo_prod_nacional)
        custo_oport = RENDA_PECUARIA_BIOMA.get(bioma, 400)

        receita_bruta = prod_sc * preco_sc           # R$/ha/ano
        receita_liquida = receita_bruta - custo_op   # lucro operacional R$/ha/ano
        receita_vs_pec = receita_liquida - custo_oport  # vs. manter pecuária

        fluxos = calcular_fluxo_caixa(investimento, receita_liquida, 0)
        fluxos_vs_pec = calcular_fluxo_caixa(investimento, receita_vs_pec, 0)

        rec = {
            "bioma": bioma,
            "degradacao": deg,
            "investimento_R$_ha": round(investimento, 0),
            "produtividade_sc_ha": prod_sc,
            "preco_soja_R$_sc": preco_sc,
            "receita_bruta_R$_ha_ano": round(receita_bruta, 0),
            "custo_producao_R$_ha_ano": round(custo_op, 0),
            "lucro_op_R$_ha_ano": round(receita_liquida, 0),
            "renda_pecuaria_R$_ha_ano": custo_oport,
            "lucro_vs_pecuaria_R$_ha_ano": round(receita_vs_pec, 0),
        }

        for taxa in TAXAS_DESCONTO:
            taxa_pct = int(taxa * 100)
            rec[f"vpl_{taxa_pct}pct_R$_ha"] = round(vpl(fluxos, taxa), 0)
            rec[f"vpl_{taxa_pct}pct_vs_pec_R$_ha"] = round(vpl(fluxos_vs_pec, taxa), 0)
            rec[f"viavel_{taxa_pct}pct"] = vpl(fluxos, taxa) > 0
            rec[f"viavel_{taxa_pct}pct_vs_pec"] = vpl(fluxos_vs_pec, taxa) > 0

        tir_val = tir(fluxos)
        rec["tir_pct"] = round(tir_val * 100, 1) if tir_val else None
        pb = payback(fluxos)
        rec["payback_anos"] = pb

        # Com prêmio de carbono
        fluxos_esg = calcular_fluxo_caixa(
            investimento, receita_liquida + PREMIO_CARBONO_HA_ANO, 0
        )
        rec["vpl_6pct_com_carbono_R$_ha"] = round(vpl(fluxos_esg, 0.06), 0)
        rec["viavel_6pct_com_carbono"] = vpl(fluxos_esg, 0.06) > 0

        rows.append(rec)

    df = pd.DataFrame(rows)
    out = TABLES / "tabela_viabilidade_por_bioma.csv"
    df.to_csv(out, index=False)
    print(df[[
        "bioma", "degradacao", "investimento_R$_ha",
        "vpl_6pct_R$_ha", "vpl_12pct_R$_ha",
        "tir_pct", "payback_anos",
        "viavel_6pct", "viavel_12pct"
    ]].to_string(index=False))
    print(f"\n   Tabela salva: {out}")
    return df


# ---------------------------------------------------------------------------
# ANÁLISE POR MUNICÍPIO (cruzando com mapa de potencial)
# ---------------------------------------------------------------------------

def analise_por_municipio() -> gpd.GeoDataFrame:
    print("\n[2] Análise econômica por município...")

    potencial_path = PROCESSED / "potencial_expansao_agricola.gpkg"
    if not potencial_path.exists():
        print(f"   [aviso] {potencial_path} não encontrado.")
        print("   Execute 03_process_gis.py primeiro.")
        return gpd.GeoDataFrame()

    potencial = gpd.read_file(potencial_path)

    # Carregar dados econômicos
    custos_bioma = pd.read_csv(RAW_ECON / "fgv_custo_recuperacao_bioma.csv")
    produt_bioma = pd.read_csv(RAW_ECON / "produtividade_esperada_bioma.csv")
    custo_prod = pd.read_csv(RAW_ECON / "conab_custo_producao_soja_2022.csv")
    precos_df = pd.read_csv(RAW_ECON / "precos_soja_estado_2022.csv")

    # Carregar PAM por município (se disponível)
    pam_path = RAW_ECON / "pam_2022_municipios.csv"
    pam_mun = None
    if pam_path.exists():
        pam_mun = pd.read_csv(pam_path)
        pam_soja = pam_mun[
            (pam_mun["cultura"] == "soja") &
            (pam_mun["variavel"].str.contains("Rendimento|rendimento", na=False))
        ].copy()
        pam_soja = pam_soja.rename(columns={"valor": "produtividade_kg_ha"})
        # Converter kg/ha → sc/ha
        pam_soja["produtividade_sc_ha"] = pam_soja["produtividade_kg_ha"] / 60

    # Carregar limites municipais
    mun_files = list((RAW / "limites" / "municipios_2022").rglob("*.shp"))
    if not mun_files:
        print("   [aviso] Shapefile de municípios não encontrado")
        return gpd.GeoDataFrame()

    municipios = gpd.read_file(mun_files[0]).to_crs("EPSG:4674")

    # Detectar colunas chave
    cod_col = next((c for c in municipios.columns if c.upper() in ("CD_MUN", "GEOCODIGO", "COD_MUN")), None)
    nm_col  = next((c for c in municipios.columns if c.upper() in ("NM_MUN", "NOME")), None)
    uf_col  = next((c for c in municipios.columns if c.upper() in ("SIGLA_UF", "UF")), None)

    # Juntar potencial com municípios (spatial join)
    potencial_mun = gpd.sjoin(
        potencial[["geometry", "deg_class", "pot_class", "area_ha"]],
        municipios[[c for c in [cod_col, nm_col, uf_col, "geometry"] if c]],
        how="left", predicate="intersects"
    )

    # Agrupar por município + degradação
    group_cols = [c for c in [cod_col, nm_col, uf_col, "deg_class", "pot_class"] if c in potencial_mun.columns]
    areas_mun = potencial_mun.groupby(group_cols, dropna=False)["area_ha"].sum().reset_index()

    # Lookup de bioma por município (via spatial join com biomas)
    bioma_files = list((RAW / "limites" / "biomas_250mil").rglob("*.shp"))
    if bioma_files:
        biomas = gpd.read_file(bioma_files[0]).to_crs("EPSG:4674")
        bioma_nm_col = next(
            (c for c in biomas.columns if "bioma" in c.lower() or "nome" in c.lower()),
            biomas.columns[0]
        )
        mun_centroid = municipios.copy()
        mun_centroid["geometry"] = mun_centroid.geometry.centroid
        mun_bioma = gpd.sjoin(mun_centroid, biomas[[bioma_nm_col, "geometry"]], how="left", predicate="within")
        mun_bioma = mun_bioma[[cod_col, bioma_nm_col]].rename(columns={bioma_nm_col: "bioma"})
        areas_mun = areas_mun.merge(mun_bioma, on=cod_col, how="left")
    else:
        areas_mun["bioma"] = "Cerrado"  # fallback

    # Juntar preços por UF
    if uf_col in areas_mun.columns:
        areas_mun = areas_mun.merge(
            precos_df[["estado", "preco_medio_R$_sc60"]].rename(columns={"estado": uf_col}),
            on=uf_col, how="left"
        )
        areas_mun = areas_mun.merge(
            custo_prod[["estado", "custo_producao_R$_ha"]].rename(columns={"estado": uf_col}),
            on=uf_col, how="left"
        )

    preco_nacional = precos_df["preco_medio_R$_sc60"].mean()
    custo_prod_nacional = custo_prod["custo_producao_R$_ha"].mean()
    areas_mun["preco_medio_R$_sc60"] = areas_mun.get("preco_medio_R$_sc60", pd.Series()).fillna(preco_nacional)
    areas_mun["custo_producao_R$_ha"] = areas_mun.get("custo_producao_R$_ha", pd.Series()).fillna(custo_prod_nacional)

    # Juntar produtividade PAM por município (ou fallback bioma)
    produt_bioma_dict = dict(zip(produt_bioma["bioma"], produt_bioma["produtividade_sc_ha"]))

    def get_produtividade(row):
        if pam_mun is not None and cod_col and cod_col in pam_mun.columns:
            match = pam_mun[
                (pam_mun["municipio_cod"].astype(str) == str(row.get(cod_col, ""))) &
                (pam_mun["cultura"] == "soja")
            ]
            if not match.empty and "produtividade_sc_ha" in match.columns:
                v = match["produtividade_sc_ha"].dropna().values
                if len(v) > 0 and v[0] > 0:
                    return float(v[0])
        return produt_bioma_dict.get(row.get("bioma", "Cerrado"), 55)

    areas_mun["produtividade_sc_ha"] = areas_mun.apply(get_produtividade, axis=1)

    # Juntar custo de conversão
    custos_dict = {
        (row["bioma"], row["degradacao"]): row["custo_total_R$_ha"]
        for _, row in custos_bioma.iterrows()
    }
    pecuaria_dict = RENDA_PECUARIA_BIOMA

    # Calcular VPL por linha
    def calcular_vpl_linha(row):
        bioma = row.get("bioma", "Cerrado")
        deg = row.get("deg_class", "moderada")
        investimento = custos_dict.get((bioma, deg), 3_000)
        prod_sc = row.get("produtividade_sc_ha", 55)
        preco = row.get("preco_medio_R$_sc60", preco_nacional)
        custo_op = row.get("custo_producao_R$_ha", custo_prod_nacional)
        custo_oport = pecuaria_dict.get(bioma, 400)

        receita = prod_sc * preco
        lucro_op = receita - custo_op
        lucro_vs_pec = lucro_op - custo_oport

        fluxos = calcular_fluxo_caixa(investimento, lucro_op, 0)
        fluxos_pec = calcular_fluxo_caixa(investimento, lucro_vs_pec, 0)
        fluxos_esg = calcular_fluxo_caixa(investimento, lucro_op + PREMIO_CARBONO_HA_ANO, 0)

        tir_val = tir(fluxos)
        pb = payback(fluxos)

        return pd.Series({
            "receita_bruta_R$_ha_ano": round(receita, 0),
            "lucro_op_R$_ha_ano": round(lucro_op, 0),
            "investimento_R$_ha": round(investimento, 0),
            "vpl_6pct": round(vpl(fluxos, 0.06), 0),
            "vpl_12pct": round(vpl(fluxos, 0.12), 0),
            "vpl_6pct_vs_pec": round(vpl(fluxos_pec, 0.06), 0),
            "vpl_12pct_vs_pec": round(vpl(fluxos_pec, 0.12), 0),
            "vpl_6pct_esg": round(vpl(fluxos_esg, 0.06), 0),
            "tir_pct": round(tir_val * 100, 1) if tir_val else None,
            "payback_anos": pb,
            "viavel_6pct": vpl(fluxos, 0.06) > 0,
            "viavel_12pct": vpl(fluxos, 0.12) > 0,
            "viavel_6pct_vs_pec": vpl(fluxos_pec, 0.06) > 0,
            "viavel_6pct_esg": vpl(fluxos_esg, 0.06) > 0,
        })

    print("   Calculando VPL por município/degradação...")
    econ_cols = areas_mun.apply(calcular_vpl_linha, axis=1)
    resultado = pd.concat([areas_mun, econ_cols], axis=1)

    # Salvar CSV (sem geometria)
    out_csv = TABLES / "tabela_viabilidade_por_municipio.csv"
    resultado.to_csv(out_csv, index=False)
    print(f"   Tabela salva: {out_csv}  ({len(resultado):,} registros)")

    # Salvar GeoPackage (com geometria para mapas)
    resultado_geo = municipios.merge(resultado, on=cod_col, how="left") if cod_col else None
    if resultado_geo is not None:
        out_gpkg = ECON_OUT / "viabilidade_municipios.gpkg"
        resultado_geo.to_file(out_gpkg, driver="GPKG")
        print(f"   GeoPackage salvo: {out_gpkg}")
        return resultado_geo

    return resultado


# ---------------------------------------------------------------------------
# RESUMO EXECUTIVO
# ---------------------------------------------------------------------------

def resumo_executivo(df_bioma: pd.DataFrame):
    print("\n[3] Resumo executivo...")

    total_28m = 28_000_000  # ha total identificado no paper original

    resumo = {
        "area_total_potencial_ha": f"{total_28m:,}",
        "area_cerrado_ha": "14,500,000",
        "horizonte_analise_anos": HORIZONTE_ANOS,
        "taxa_desconto_conservadora": "6% (crédito rural Pronaf/Pronamp)",
        "taxa_desconto_exigente": "12% (custo de oportunidade capital privado)",
        "premio_carbono_usado_R$_ha_ano": PREMIO_CARBONO_HA_ANO,
    }

    viavel_6pct = df_bioma[df_bioma["viavel_6pct"] == True]
    viavel_12pct = df_bioma[df_bioma["viavel_12pct"] == True]
    viavel_esg = df_bioma[df_bioma["viavel_6pct_com_carbono"] == True]

    print("\n  === RESUMO DE VIABILIDADE ===")
    print(f"  Cenários viáveis a 6% a.a. (sem carbono): {len(viavel_6pct)}/{len(df_bioma)}")
    print(f"  Cenários viáveis a 12% a.a. (sem carbono): {len(viavel_12pct)}/{len(df_bioma)}")
    print(f"  Cenários viáveis a 6% a.a. (com carbono R${PREMIO_CARBONO_HA_ANO}/ha/ano): {len(viavel_esg)}/{len(df_bioma)}")

    print("\n  Top biomas por VPL (6% a.a.):")
    top = df_bioma.groupby("bioma")["vpl_6pct_R$_ha"].mean().sort_values(ascending=False)
    for bioma, vpl_val in top.items():
        print(f"    {bioma}: R$ {vpl_val:,.0f}/ha")

    out = TABLES / "resumo_executivo.csv"
    df_bioma.to_csv(out, index=False)

    return resumo


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("Análise de Viabilidade Econômica — Paper 2")
    print("=" * 60)

    df_bioma = analise_por_bioma()
    df_mun = analise_por_municipio()
    resumo_executivo(df_bioma)

    print("\n[done] Análise econômica concluída.")
    print("       Próximo passo: python scripts/07_economic_maps.py")
