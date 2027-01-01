"""Shared print settings for the full-width PLANS figures."""

WIDTH_IN = 7.23


def style():
    from matplotlib.font_manager import fontManager

    installed = {f.name for f in fontManager.ttflist}
    family = next(face for face in ('Times New Roman', 'Liberation Serif', 'STIXGeneral')
                  if face in installed)
    return {'font.family': family, 'font.size': 8.15, 'axes.titlesize': 9.5,
            'axes.titleweight': 'bold', 'svg.fonttype': 'path', 'pdf.fonttype': 42,
            'axes.edgecolor': '#82909a', 'hatch.linewidth': .55}


def save(fig, destination):
    fmt = destination.suffix[1:]
    metadata = {'CreationDate': None, 'ModDate': None} if fmt == 'pdf' else None
    with destination.open('xb') as f:
        fig.savefig(f, format=fmt, dpi=300, facecolor='white', metadata=metadata)
