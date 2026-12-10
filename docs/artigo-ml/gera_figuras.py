"""Gera as figuras do artigo de ML que dependem só de dados versionados no repositório.

    python3 -I docs/artigo-ml/gera_figuras.py      # na raiz do repositório

Fontes: notebooks/ml/data/{metrics,predictions,replay_metrics_common}.csv e a tabela da busca
em grade salva no notebook notebooks/ml/treino-d1.ipynb. As figuras da EDA (RSSI e cobertura)
vêm do notebook eda-d1.ipynb, que precisa do pacote privado de dados, e não são geradas aqui.
"""

import ast
import json
import re
from html import unescape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
DATA = REPO / "notebooks/ml/data"
OUT = HERE / "figuras"

# Cor fixa por método em todas as figuras (paleta validada); o centro é a referência neutra.
COR = {
    "random_forest": "#2a78d6", "knn": "#eb6834", "cart": "#1baf7a", "ridge": "#eda100",
    "strongest": "#e87ba4", "app_replay": "#008300", "center": "#8a8a85",
}
NOME = {
    "random_forest": "Random Forest", "knn": "k-NN (k = 11)", "cart": "CART", "ridge": "Ridge",
    "strongest": "Beacon mais forte", "app_replay": "Multilateração (app)", "center": "Centro",
}
TINTA, TINTA2, GRADE = "#1f1f1e", "#5c5c58", "#e4e4e0"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"],
    "font.size": 8.5, "axes.edgecolor": TINTA2, "axes.labelcolor": TINTA, "xtick.color": TINTA2,
    "ytick.color": TINTA2, "text.color": TINTA, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
})


def br(valor, casas=2):
    return f"{valor:.{casas}f}".replace(".", ",")


def eixo_br(ax, eixo="x", casas=1):
    fmt = mticker.FuncFormatter(lambda v, _: br(v, casas))
    (ax.xaxis if eixo == "x" else ax.yaxis).set_major_formatter(fmt)


def grade(ax, eixo="x"):
    ax.grid(axis=eixo, color=GRADE, linewidth=0.6)
    ax.set_axisbelow(True)


def salvar(fig, nome):
    fig.savefig(OUT / nome, dpi=300, bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)
    print(OUT / nome)


def busca_grade():
    nb = json.loads((REPO / "notebooks/ml/treino-d1.ipynb").read_text())
    html = next(o["data"]["text/html"] for o in nb["cells"][4]["outputs"] if "text/html" in o.get("data", {}))
    html = "".join(html)
    linhas = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, flags=re.S):
        cel = [unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S)]
        if len(cel) == 10 and cel[1] in {"k-NN", "CART", "Random Forest", "Ridge"}:
            linhas.append(cel[1:])
    familia = {"k-NN": "knn", "CART": "cart", "Random Forest": "random_forest", "Ridge": "ridge"}
    rot = []
    for modelo, params, *vals in linhas:
        p = ast.literal_eval(params)
        if modelo == "k-NN":
            r = f"k-NN, k = {p['k']}"
        elif modelo == "CART":
            r = f"CART, prof. {p['depth']}, folha {p['leaf']}"
        elif modelo == "Random Forest":
            r = f"Random Forest, folha {p['leaf']}"
        else:
            r = f"Ridge, α = {br(p['alpha'], 1) if p['alpha'] < 1 else int(p['alpha'])}"
        folds = [float(v) for v in vals[:5]]
        rot.append((familia[modelo], r, folds, float(vals[6])))
    escolhida = {}
    for fam, r, folds, media in rot:
        if fam not in escolhida or media < escolhida[fam][1]:
            escolhida[fam] = (r, media)
    fig, ax = plt.subplots(figsize=(6.3, 3.6))
    y = np.arange(len(rot))[::-1]
    for yi, (fam, r, folds, media) in zip(y, rot):
        sel = escolhida[fam][0] == r
        ax.scatter(folds, [yi] * 5, s=10, color=COR[fam], alpha=0.45, linewidths=0, zorder=2)
        ax.plot([min(folds), max(folds)], [yi, yi], color=COR[fam], alpha=0.35, linewidth=1, zorder=1)
        ax.scatter([media], [yi], s=46 if sel else 30, marker="D", color=COR[fam],
                   edgecolor="white", linewidth=1.2, zorder=3)
        ax.text(2.225, yi, br(media, 3) + ("  escolhida" if sel else ""), va="center", fontsize=7.5,
                color=TINTA if sel else TINTA2, fontweight="bold" if sel else "normal")
    ax.set_yticks(y, [r for _, r, _, _ in rot])
    ax.set_xlim(1.6, 2.2)
    ax.set_xlabel("Erro médio por gravação fora do fold (m)")
    eixo_br(ax, "x", 1)
    grade(ax, "x")
    ax.scatter([], [], s=10, color=TINTA2, alpha=0.5, label="cada fold")
    ax.scatter([], [], s=30, marker="D", color=TINTA2, label="média dos 5 folds")
    ax.legend(loc="lower left", frameon=False, fontsize=7.5)
    salvar(fig, "busca-grade.png")


def cdf_caminhada():
    d = pd.read_csv(DATA / "predictions.csv")
    w = d[d.scenario == "walk_valid54"]
    estilos = {"center": "-", "strongest": (0, (1, 1.5)), "knn": (0, (5, 1.5)), "cart": (0, (3, 1, 1, 1)),
               "random_forest": "-", "ridge": (0, (2, 1.5))}
    fig, ax = plt.subplots(figsize=(6.3, 3.0))
    for m in ["center", "strongest", "knn", "cart", "random_forest", "ridge"]:
        e = np.sort(w.loc[w.model == m, "error_m"].to_numpy())
        ax.step(np.concatenate([[0], e]), np.arange(len(e) + 1) / len(e), where="post", color=COR[m],
                linestyle=estilos[m], linewidth=1.6 if m in ("random_forest", "center") else 1.3, label=NOME[m])
    ax.axvline(1, color=TINTA2, linestyle=":", linewidth=0.8)
    ax.text(1.04, 0.95, "1 m (ilustrativo)", fontsize=7, color=TINTA2, va="top")
    ax.set_xlim(0, np.ceil(w.error_m.max() * 2) / 2)
    ax.set_ylim(0, 1.02)
    ax.set_xlabel("Erro euclidiano na marca (m)")
    ax.set_ylabel("Fração das 54 marcas")
    eixo_br(ax, "x", 0)
    eixo_br(ax, "y", 1)
    grade(ax, "both")
    ax.legend(loc="lower right", frameon=False, fontsize=7.5, ncol=2)
    salvar(fig, "cdf-caminhada.png")


def diferenca_rota():
    d = pd.read_csv(DATA / "predictions.csv")
    w = d[d.scenario == "walk_valid54"]
    medias = w.groupby(["recording", "model"]).error_m.mean().unstack()
    sentido = w.groupby("recording").direction.first()
    rotas = sorted(medias.index)
    fig, ax = plt.subplots(figsize=(6.3, 2.8))
    y = np.arange(len(rotas))[::-1]
    for m, dy, marca in [("random_forest", 0.12, "o"), ("knn", -0.12, "s")]:
        dif = (medias[m] - medias["center"]).loc[rotas]
        ax.scatter(dif, y + dy, s=34, marker=marca, color=COR[m], edgecolor="white", linewidth=1, zorder=3, label=NOME[m])
    ax.axvline(0, color=TINTA2, linewidth=0.8)
    nomes = {"clockwise": "horária", "counterclockwise": "anti-horária", "horario": "horária", "anti-horario": "anti-horária"}
    ax.set_yticks(y, [f"Rota {i + 1} ({nomes.get(sentido[r], sentido[r])})" for i, r in enumerate(rotas)])
    ax.set_xlabel("Erro médio do modelo menos erro médio do centro (m)")
    ax.text(ax.get_xlim()[0], -0.95, "melhor que o centro", fontsize=7, color=TINTA2, ha="left")
    ax.text(ax.get_xlim()[1], -0.95, "pior que o centro", fontsize=7, color=TINTA2, ha="right")
    ax.set_ylim(-1.1, len(rotas) - 0.4)
    eixo_br(ax, "x", 1)
    grade(ax, "x")
    ax.legend(loc="lower right", bbox_to_anchor=(1, 0.08), frameon=False, fontsize=7.5)
    salvar(fig, "diferenca-rota.png")
    return sentido.to_dict()


def comparacao_metodos():
    met = pd.read_csv(DATA / "metrics.csv")
    rep = pd.read_csv(DATA / "replay_metrics_common.csv")
    paineis = [
        ("(a) Teste estático, 551 janelas", met[met.scenario == "fixed_unchanged"],
         ["center", "strongest", "knn", "cart", "random_forest", "ridge"]),
        ("(b) Estático comum ao replay, 527 janelas", rep[rep.scenario == "fixed_unchanged"],
         ["center", "knn", "random_forest", "app_replay"]),
        ("(c) Caminhada comum ao replay, 48 marcas", rep[rep.scenario == "walk_valid54"],
         ["center", "knn", "random_forest", "app_replay"]),
    ]
    fig, eixos = plt.subplots(3, 1, figsize=(6.3, 4.6), sharex=True, gridspec_kw={"height_ratios": [6, 4, 4], "hspace": 0.55})
    for ax, (titulo, df, ordem) in zip(eixos, paineis):
        df = df.set_index("model").loc[ordem]
        y = np.arange(len(ordem))[::-1]
        ax.barh(y, df.mean_m, height=0.68, color=[COR[m] for m in ordem], zorder=2)
        ax.scatter(df.p90_m, y, marker="|", s=90, color=TINTA, linewidths=1.4, zorder=3)
        for yi, v in zip(y, df.mean_m):
            ax.text(v - 0.08, yi, br(v, 2), va="center", ha="right", fontsize=6.8, color="white", fontweight="bold")
        ax.set_yticks(y, [NOME[m] for m in ordem], fontsize=7.5)
        ax.set_title(titulo, fontsize=8, loc="left", color=TINTA, x=-0.27)
        ax.set_xlim(0, 7.2)
        eixo_br(ax, "x", 0)
        grade(ax, "x")
    eixos[-1].set_xlabel("Erro euclidiano (m): barra = média; traço preto = p90")
    salvar(fig, "comparacao-metodos.png")


if __name__ == "__main__":
    busca_grade()
    cdf_caminhada()
    print(diferenca_rota())
    comparacao_metodos()
