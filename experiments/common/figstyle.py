"""Shared style for figures drawn at their final size in the paper.

Figures are saved at exactly the column width of the two-column layout (3.335 in, 240 pt) with constrained
layout and no tight-bbox cropping, so \includegraphics[width=\linewidth] scales them by 1.0
and the text keeps its set size: Arial at 7 to 7.5 pt, below the 10 pt body and caption
text. Import and call apply() before plotting."""
import matplotlib as mpl
import seaborn as sns

COL_W = (7.00 - 0.33) / 2   # column width, inches: (textwidth - columnsep) / 2
SUB_W = 0.49 * COL_W            # one of two side-by-side subfigures (0.49\linewidth)
DEEP = sns.color_palette('deep')
P2S_C, POS_C, GREY = DEEP[0], DEEP[3], DEEP[7]


def apply():
    sns.set_theme(style='ticks')
    mpl.rcParams.update({
        'font.family': 'Arial', 'font.size': 7.5,
        'axes.labelsize': 7.5, 'axes.titlesize': 7.5, 'xtick.labelsize': 7, 'ytick.labelsize': 7,
        'legend.fontsize': 7, 'legend.frameon': False,
        'axes.linewidth': 0.6, 'xtick.major.width': 0.6, 'ytick.major.width': 0.6,
        'xtick.major.size': 2.5, 'ytick.major.size': 2.5, 'xtick.minor.size': 1.5, 'ytick.minor.size': 1.5,
        'lines.linewidth': 1.3, 'pdf.fonttype': 42, 'mathtext.fontset': 'custom',
        'mathtext.rm': 'Arial', 'mathtext.it': 'Arial:italic', 'mathtext.bf': 'Arial:bold',
        'savefig.bbox': 'standard', 'figure.constrained_layout.use': True,
        'figure.constrained_layout.w_pad': 0.01, 'figure.constrained_layout.h_pad': 0.01,
    })


def band(ax, x, y, ci, color, label, ls='-', marker=None):
    """Mean line with a shaded 95% interval, the style of the paper's line plots."""
    import numpy as np
    y, ci = np.asarray(y), np.asarray(ci)
    ax.fill_between(x, y - ci, y + ci, color=color, alpha=0.2, lw=0)
    ax.plot(x, y, color=color, ls=ls, marker=marker, ms=2.5, label=label)
