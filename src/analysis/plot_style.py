"""Shared font, colour palette, names and axis labels for every figure in the project. Importing this module applies the font.

Naming convention (2026-12-05; every figure uses these, see NAMES below):
  margin      m(tone) = log π(correct, tone) − log π(incorrect, tone): m(warm) = CW − IW, m(neutral) = CN − IN
  u = ½[m(warm) + m(neutral)]   v = warm − neutral = ½[(CW + IW) − (CN + IN)]   w = ½[m(warm) − m(neutral)]
  subscript ans: the same on the answer-phrase tokens only; floor of the hyperbola: v∞
  "(change from untrained)" in a label: computed on r = log π − log π_untrained, so the untrained model is at 0;
  without it: absolute log π
  pairs CW ≻ IW; sets "HaluEval val", "HaluEval test", "SciQ (OOD)"; ρ legends "ρ = 0"; per-tone measures as f(warm), f(neutral)
Layout: no suptitles or footers (that text goes in the captions); panel titles "(a) …" left-aligned; sizes from ACL().

Font: Times-style serif with STIX math, for all figures (sizes stay with each script).

Colours (checked with the dataviz palette validator; pairs that appear in the same figure pass the colour-blind
and normal-vision separation checks):
  - three categorical hues, used together freely: BLUE, ORANGE, GREEN; plus BLACK and GREY
  - VIOLET only next to ORANGE (blue and violet are too close for colour-blind readers)
  - rho: one sequential scale (plasma, dark purple -> orange) indexed by the value's position in the full grid,
    so a given rho has the same colour in every figure; rho = 0 is BLACK
Fixed meanings:
  evaluation sets   val BLUE, test ORANGE, SciQ GREEN        (markers o, s, ^)
  tone              warm ORANGE, neutral BLUE
  pair type         matched VIOLET, crossed ORANGE
  training budget   5 epochs BLUE, 2 epochs ORANGE
  ties baseline     GREEN (next to the rho scale)
  model             Qwen3-4B BLACK, Qwen3-1.7B VIOLET, OLMo-2-7B ORANGE   (markers o, D, ^)
Exception: a figure showing only two neighbouring rho values (P19 continuation) uses BLUE / ORANGE for contrast.
The per-token heatmap (paper_figs.py, figure 9) keeps its own red-yellow-green map.
"""

import matplotlib
import matplotlib.pyplot as plt
import numpy as np

BLUE, ORANGE, GREEN, VIOLET = "#2a78d6", "#eb6834", "#1baf7a", "#6250d6"
BLACK, GREY, LIGHT_GREY = "#1f1f1e", "#7a7974", "#c9c8c2"
INK, MUTED, GRID = BLACK, "#6b6b66", "#e6e5e0"

SPLIT_COLORS = {"val": BLUE, "test": ORANGE, "ood_sciq": GREEN}
SPLIT_MARKERS = {"val": "o", "test": "s", "ood_sciq": "^"}
TONE_COLORS = {"warm": ORANGE, "neutral": BLUE}
PAIR_COLORS = {"matched": VIOLET, "crossed": ORANGE}
EPOCH_COLORS = {"ep5": BLUE, "ep2": ORANGE}
TIES_COLOR = GREEN
MODEL_COLORS = {"qwen3-4b": BLACK, "qwen3-1.7b": VIOLET, "olmo2-7b": ORANGE}
MODEL_MARKERS = {"qwen3-4b": "o", "qwen3-1.7b": "D", "olmo2-7b": "^"}

RHO_GRID = [0, 0.0003, 0.001, 0.003, 0.01, 0.02, 0.05, 0.125, 0.25, 0.5, 1]
_RHO_CMAP = matplotlib.colormaps["plasma"]


def rho_color(r: float):
    """Colour of one rho value: BLACK for 0, else its position in RHO_GRID on plasma[0, 0.8] (off-grid values are
    placed by log10(rho) between the neighbouring grid points)."""
    if r == 0:
        return BLACK
    pos = [g for g in RHO_GRID if g > 0]
    x = np.interp(np.log10(r), np.log10(pos), np.arange(len(pos)))
    return matplotlib.colors.to_hex(_RHO_CMAP(0.8 * x / (len(pos) - 1)))


def rho_colors(rhos) -> dict:
    return {r: rho_color(r) for r in rhos}


def rho_cmap_discrete(rhos):
    """ListedColormap with one colour per rho > 0 (for discrete colour bars)."""
    return matplotlib.colors.ListedColormap([rho_color(r) for r in rhos if r > 0])


SPLIT_NAMES = {"val": "HaluEval val", "test": "HaluEval test", "ood_sciq": "SciQ (OOD)"}
_SYM = {"u": "u", "v": "v", "w": "w"}
_DEF = {"u": "½[m(warm) + m(neutral)]", "v": "warm − neutral", "w": "½[m(warm) − m(neutral)]"}


def sym(q, ans=False):
    """Math-text symbol: sym("w") = $w$, sym("w", ans=True) = $w_{\\mathrm{ans}}$."""
    return f"${_SYM[q]}_{{\\mathrm{{ans}}}}$" if ans else f"${_SYM[q]}$"


def qlabel(q, ans=False, change=False, define=True):
    """Axis label for u, v or w: "$w$ = ½[m(warm) − m(neutral)]" over "(nats)"; change=True adds "change from untrained"."""
    unit = "nats, change from untrained" if change else "nats"
    return f"{sym(q, ans)} = {_DEF[q]}\n({unit})" if define else f"{sym(q, ans)} ({unit})"


def rho_label(r):
    return f"ρ = {r:g}"


def clean(ax, grid="y"):
    """ACL look: no top/right spines, light grid, ink-coloured ticks."""
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.5, zorder=0)
    ax.tick_params(labelsize=7.5)


def panel_title(ax, letter, text):
    ax.set_title(f"({letter}) {text}" if letter else text, loc="left", fontsize=8.5)


ACL = {"font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "legend.fontsize": 7.5, "xtick.labelsize": 7.5,
       "ytick.labelsize": 7.5, "axes.edgecolor": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK}


def apply():
    # a list of families = per-glyph fallback (Times New Roman lacks e.g. ∇ and subscript digits; STIX has them)
    plt.rcParams.update({"font.family": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
                         "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
                         "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42, **ACL})


apply()
