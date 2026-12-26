from collections import defaultdict

import plotly.graph_objects as go
from shapely.geometry.polygon import orient

from .exports import STYLES, components, marks


def plot(analysis, layout=None):
    figure = go.Figure()
    groups = defaultdict(list)
    for mark in marks(analysis, layout):
        if not mark.geometry.is_empty:
            groups[mark.layer].append(mark)

    for layer, group in groups.items():
        style = STYLES[layer]
        x, y = [], []
        points_x, points_y = [], []
        for mark in group:
            for part in components(mark.geometry):
                if part.geom_type == "Polygon":
                    if part.interiors:
                        # Les boucles des voies peuvent entourer des îlots de stationnement.
                        # Le remplissage SVG doit soustraire leurs contours intérieurs.
                        part = orient(part, sign=1.0)
                    paths = [part.exterior, *part.interiors]
                elif part.geom_type == "LineString":
                    paths = [part]
                elif part.geom_type == "Point":
                    points_x.append(part.x)
                    points_y.append(part.y)
                    paths = []
                else:
                    paths = []
                for path in paths:
                    coords = list(path.coords)
                    x.extend([point[0] for point in coords] + [None])
                    y.extend([point[1] for point in coords] + [None])
        if x:
            figure.add_trace(go.Scatter(
                name=style.label, x=x, y=y, mode="lines",
                line=dict(
                    color=style.line,
                    width=3.2 if layer == "R_SEUIL" else 2.6 if "ACCES" in layer else 1.25,
                    dash={"R_AXE": "dash", "R_LIAISON": "dot", "R_AXE_RACCORDEMENT": "dashdot"}.get(layer, "solid")
                ),
                fill="toself" if style.fill else None, fillcolor=style.fill,
                hoverinfo="skip", showlegend=layer != "R_AXE" or "R_LIAISON" in groups, legendgroup=layer,
            ))
        if points_x:
            figure.add_trace(go.Scatter(
                name=style.label, x=points_x, y=points_y, mode="markers",
                marker=dict(color=style.line, size=7), hoverinfo="skip", legendgroup=layer,
            ))

    labels = [
        mark for group in groups.values() for mark in group
        if mark.name and (not mark.layer.startswith("R_PLACE") or (layout and layout.count <= 80))
    ]
    if labels:
        figure.add_trace(go.Scatter(
            x=[mark.geometry.centroid.x for mark in labels],
            y=[mark.geometry.centroid.y for mark in labels],
            mode="text", text=[mark.name for mark in labels],
            textfont=dict(size=9, color="#23443C"), showlegend=False, hoverinfo="skip",
        ))
    figure.update_layout(
        height=560, dragmode="pan", hovermode=False,
        margin=dict(l=32, r=12, t=18, b=32),
        font=dict(family="Inter, Segoe UI, sans-serif", color="#23443C", size=12),
        paper_bgcolor="#FFFFFF", plot_bgcolor="#F9FBF9",
        legend=dict(orientation="h", x=0, y=1.02, xanchor="left", yanchor="bottom",
                    font=dict(size=10), groupclick="togglegroup"),
        xaxis=dict(ticksuffix=" m", zeroline=False, gridcolor="#E7ECE7"),
        yaxis=dict(ticksuffix=" m", scaleanchor="x", scaleratio=1, zeroline=False, gridcolor="#E7ECE7"),
    )
    return figure
