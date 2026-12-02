"""Shared font and colour palette for every figure in the project. Importing this module applies the font.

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


def apply():
    # a list of families = per-glyph fallback (Times New Roman lacks e.g. ∇ and subscript digits; STIX has them)
    plt.rcParams.update({"font.family": ["Times New Roman", "STIXGeneral", "DejaVu Serif"],
                         "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
                         "mathtext.fontset": "stix", "pdf.fonttype": 42, "ps.fonttype": 42})


apply()
