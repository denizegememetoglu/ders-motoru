"""S3 charts: the model names WHAT to plot (a chartSpec), this code draws it
from the ingested data. No number in a chart can come from the model.

chartSpec (on an img block):
  {"source": "<record id>", "sheet": "Sheet1",   # sheet optional (first)
   "kind": "bar" | "line" | "scatter",
   "x": "column name", "y": "column" | ["col", ...],
   "agg": "mean" | "sum" | "count" | null,       # aggregate per x value
   "title": "...", "xlabel": "...", "ylabel": "..."}
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from ..common import Issue

_STYLE = {
    "figure.facecolor": "#1e1b2e", "axes.facecolor": "#262236",
    "axes.edgecolor": "#7d7796", "axes.labelcolor": "#f1eef9",
    "text.color": "#f1eef9", "xtick.color": "#b8b3cc", "ytick.color": "#b8b3cc",
    "grid.color": "#2f2a42", "axes.grid": True, "font.family": "monospace",
}
_SERIES_COLORS = ["#f0a868", "#5fd0d6", "#a08cf0", "#6fd99a", "#f2677a"]


def _load_sheet(course_dir: Path, spec: dict) -> tuple[list[str], list[list]]:
    extracted = course_dir / "sources" / ".extracted" / f"{spec['source']}.json"
    data = json.loads(extracted.read_text(encoding="utf-8"))
    sheets = data.get("sheets") or {}
    if not sheets:
        raise ValueError(f"{spec['source']}: tablo verisi yok")
    sheet = spec.get("sheet") or next(iter(sheets))
    if sheet not in sheets:
        raise ValueError(f"{spec['source']}: sayfa yok: {sheet!r}")
    return sheets[sheet]["headers"], sheets[sheet]["rows"]


def _column(headers: list[str], rows: list[list], name: str) -> list:
    try:
        idx = headers.index(name)
    except ValueError:
        raise ValueError(f"kolon yok: {name!r} (var olanlar: {headers})") from None
    return [row[idx] if idx < len(row) else None for row in rows]


def _aggregate(xs: list, ys: list, agg: str) -> tuple[list, list]:
    groups: dict = defaultdict(list)
    for x, y in zip(xs, ys):
        if x is None or (agg != "count" and not isinstance(y, (int, float))):
            continue
        groups[x].append(y)
    keys = list(groups)
    if agg == "mean":
        return keys, [sum(v) / len(v) for v in groups.values()]
    if agg == "sum":
        return keys, [sum(v) for v in groups.values()]
    if agg == "count":
        return keys, [len(v) for v in groups.values()]
    raise ValueError(f"bilinmeyen agg: {agg!r}")


def render_chart(spec: dict, course_dir: Path, out_png: Path) -> None:
    """Draw one chart from real data. Raises ValueError on a bad spec."""
    import matplotlib  # build-time-only dependency, imported lazily

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    for key in ("source", "kind", "x", "y"):
        if not spec.get(key):
            raise ValueError(f"chartSpec.{key} eksik")
    headers, rows = _load_sheet(course_dir, spec)
    xs = _column(headers, rows, str(spec["x"]))
    y_names = spec["y"] if isinstance(spec["y"], list) else [spec["y"]]
    kind = spec["kind"]
    if kind not in ("bar", "line", "scatter"):
        raise ValueError(f"bilinmeyen chart kind: {kind!r}")

    with plt.rc_context(_STYLE):
        fig, ax = plt.subplots(figsize=(6.4, 4.0), dpi=120)
        for si, y_name in enumerate(y_names):
            ys = _column(headers, rows, str(y_name))
            px, py = (xs, ys) if not spec.get("agg") else _aggregate(xs, ys, spec["agg"])
            color = _SERIES_COLORS[si % len(_SERIES_COLORS)]
            if kind == "bar":
                ax.bar([str(v) for v in px], py, color=color, label=str(y_name))
            elif kind == "line":
                ax.plot(px, py, color=color, marker="o", label=str(y_name))
            else:
                ax.scatter(px, py, color=color, label=str(y_name))
        if len(y_names) > 1:
            ax.legend()
        ax.set_title(str(spec.get("title", "")))
        ax.set_xlabel(str(spec.get("xlabel", spec["x"])))
        ax.set_ylabel(str(spec.get("ylabel", "")))
        fig.tight_layout()
        out_png.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_png)
        plt.close(fig)


def resolve_charts(module: dict, course_dir: Path, issues: list[Issue]) -> None:
    """img blocks with a chartSpec get rendered and their src filled in."""
    name = module.get("id", "?")
    for i, block in enumerate(module.get("blocks", [])):
        if not isinstance(block, dict) or block.get("type") != "img":
            continue
        spec = block.get("chartSpec")
        if not spec:
            continue
        rel = f"img/charts/{name}-{i:02d}.png"
        try:
            render_chart(spec, course_dir, course_dir / "content" / rel)
        except (OSError, ValueError, KeyError) as err:
            issues.append(Issue("error", f"{name} #{i} (img)", f"chart çizilemedi: {err}"))
            continue
        block["src"] = rel
