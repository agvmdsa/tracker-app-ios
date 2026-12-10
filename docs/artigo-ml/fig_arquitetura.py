"""Diagrama da arquitetura de ML do BluePoint (Docker Compose de applications/ml).

Uso: python3 -I fig_arquitetura.py <saida.png>
"""
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

out = sys.argv[1]
plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Helvetica", "Arial", "DejaVu Sans"]})
fig, ax = plt.subplots(figsize=(6.6, 3.3))
ax.set_xlim(-1, 101)
ax.set_ylim(-8, 50)
ax.axis("off")

W, H = 19, 8
X = [0, 27, 54, 81]
boxes = {
    "esp": (X[0], 40, "ESP32 coletor\n(físico)", "#ffffff", True),
    "api0": (X[2], 40, "API principal\n(assinante MQTT)", "#ffffff", True),
    "prod": (X[0], 22, "Produtor MQTT\n(embarcado simulado)", "#f2f2f2", False),
    "mqtt": (X[1], 22, "Mosquitto\n(broker MQTT)", "#dddddd", False),
    "cons": (X[2], 22, "Consumidor MQTT\n(janelas de 3 s)", "#dddddd", False),
    "pg": (X[3], 22, "PostgreSQL\n(eventos, previsões)", "#dddddd", False),
    "dash": (X[0], 4, "Dashboard\n(/ml/dashboard)", "#dddddd", False),
    "api": (X[1], 4, "API FastAPI\n(/ml/*)", "#dddddd", False),
    "mlf": (X[2], 4, "MLflow\n(4 experimentos)", "#dddddd", False),
    "air": (X[3], 4, "Airflow\n(2 DAGs)", "#dddddd", False),
}
for x, y, label, color, dashed in boxes.values():
    ax.add_patch(FancyBboxPatch((x, y), W, H, boxstyle="round,pad=0.3,rounding_size=1.2", linewidth=0.8,
                                edgecolor="black", facecolor=color, linestyle="--" if dashed else "-"))
    ax.text(x + W / 2, y + H / 2, label, ha="center", va="center", fontsize=8, linespacing=1.1)


def mid(key, side):
    x, y, *_ = boxes[key]
    return {"l": (x, y + H / 2), "r": (x + W, y + H / 2), "t": (x + W / 2, y + H), "b": (x + W / 2, y)}[side]


def arrow(p, q, both=False, dashed=False, rad=0.0):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="<->" if both else "->", lw=0.8, color="black",
                linestyle="--" if dashed else "-", shrinkA=2, shrinkB=2, connectionstyle=f"arc3,rad={rad}"))


def label(x, y, text, va="bottom"):
    ax.text(x, y, text, fontsize=7, style="italic", ha="center", va=va, linespacing=1.0)


arrow(mid("esp", "r"), mid("api0", "l"), dashed=True)
label(36.5, 44.8, "MQTT tracker/<nó>/sightings")
arrow(mid("prod", "r"), mid("mqtt", "l"))
label(23, 26.6, "MQTT")
arrow(mid("mqtt", "r"), mid("cons", "l"))
label(50, 26.6, "assina")
arrow(mid("cons", "r"), mid("pg", "l"))
label(77, 26.6, "grava")
arrow(mid("mlf", "t"), mid("cons", "b"))
label(68.5, 15.5, "carrega o modelo", va="center")
arrow(mid("api", "l"), mid("dash", "r"))
label(23, 8.6, "serve")
arrow(mid("api", "r"), mid("mlf", "l"), both=True)
label(50, 8.6, "modelos")
arrow(mid("air", "b"), mid("api", "b"), rad=-0.25)
label(63.5, -7.6, "aciona tarefas (HTTP)")
arrow((X[1] + W - 3, 12), (X[3] + 3, 22), both=True, rad=0.0)
label(47, 16.6, "lê e grava", va="center")
fig.savefig(out, dpi=300, bbox_inches="tight", pad_inches=0.02)
print(out)
