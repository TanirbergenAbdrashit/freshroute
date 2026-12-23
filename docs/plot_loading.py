"""Regenerate the README chart from the reference paired measurements."""
from pathlib import Path
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.patches import Patch

root = Path(__file__).resolve().parents[1]
data = pd.read_csv(root / "defense" / "paired.csv")
fig = Figure(figsize=(11, 3.65), facecolor="white")
fig.subplots_adjust(left=.06, right=.98, bottom=.23, top=.69, wspace=.21)
colors = ["#567586", "#007660"]
fig.text(.04,.88,"What does linear programming add to a single truck?",
         weight="bold", size=16, color="#173438")
fig.text(.04,.795,"Mean objective value across 18 cases per panel  /  Each objective is optimized separately",
         size=10, color="#45656b")
for ax, (objective, label, fmt) in zip(fig.subplots(1,3), [
        ("Weight","Loaded weight (kg)",",.2f"), ("Volume","Occupied volume (m³)",".4f"),
        ("Contribution","Contribution (KZT)",",.0f")]):
    values = data[data.objective == objective][["Greedy","LP"]].mean()
    bars = ax.bar([0,1], values, width=.68, color=colors)
    ax.bar_label(bars,labels=[format(x,fmt) for x in values],padding=3,fontsize=11)
    ax.set_ylim(0, max(values)*1.28)
    ax.set_title(label, fontsize=11, color="#173438",weight="bold")
    ax.set_axis_off()
fig.legend(handles=[Patch(color=c,label=h) for c,h in zip(colors,["Greedy","LP"])],
           loc="lower center",frameon=False,ncol=2,bbox_to_anchor=(.5,.025))
fig.savefig(root/"docs"/"images"/"loading-study.png", dpi=145)
