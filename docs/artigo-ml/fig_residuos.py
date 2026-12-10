"""Figura de resíduos do teste estático (Random Forest, 551 janelas).

Uso: python3 -I fig_residuos.py <predictions.csv> <saida.png>
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np
import pandas as pd

src, out = sys.argv[1], sys.argv[2]
d = pd.read_csv(src)
s = d[(d.scenario == "fixed_unchanged") & (d.model == "random_forest")]
g = (
    s.groupby(["x", "y"])
    .agg(err=("error_m", "mean"), px=("pred_x", "mean"), py=("pred_y", "mean"))
    .reset_index()
)

plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"], "font.size": 9})
fig, (a, b) = plt.subplots(1, 2, figsize=(6.6, 3.15), layout="constrained")
beacons = [(-2.5, -2.5), (-2.5, 2.5), (2.5, -2.5), (2.5, 2.5)]

for ax in (a, b):
    ax.set_xlim(-2.9, 2.9)
    ax.set_ylim(-2.9, 2.9)
    ax.set_aspect("equal")
    ax.set_xticks(range(-2, 3))
    ax.set_yticks(range(-2, 3))
    ax.set_xlabel("x (m)")
    ax.grid(color="#dddddd", linewidth=0.5)
    ax.scatter(*zip(*beacons), marker="^", s=40, color="black", zorder=4, label="beacon")
a.set_ylabel("y (m)")

a.scatter(g.x, g.y, s=16, facecolor="white", edgecolor="black", zorder=3, label="ponto real")
a.scatter(g.px, g.py, s=12, color="#2a78d6", zorder=3, label="média prevista")
for r in g.itertuples():
    a.annotate("", xy=(r.px, r.py), xytext=(r.x, r.y), arrowprops=dict(arrowstyle="->", color="#555555", lw=0.7))
a.set_title("(a) Do ponto real à média das previsões")
a.legend(loc="lower center", bbox_to_anchor=(0.5, -0.42), ncol=3, frameon=False, fontsize=8, handletextpad=0.3, columnspacing=0.8)

sc = b.scatter(g.x, g.y, c=g.err, cmap="Greys", vmin=0, vmax=2.6, s=300, marker="s", edgecolor="black", linewidth=0.4, zorder=3)
for r in g.itertuples():
    b.text(r.x, r.y, f"{r.err:.1f}".replace(".", ","), ha="center", va="center", fontsize=7, color="white" if r.err > 1.5 else "black", zorder=5)
b.set_title("(b) Erro médio por ponto (m)")
cb = fig.colorbar(sc, ax=b, shrink=0.8, pad=0.02)
cb.ax.tick_params(labelsize=7)
cb.ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}".replace(".", ",")))

fig.savefig(out, dpi=300)
print(out)
