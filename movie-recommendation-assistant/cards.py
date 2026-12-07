"""Poster-style recommendation cards (HTML). All dynamic text is HTML-escaped."""
from __future__ import annotations

import hashlib
from html import escape

CSS = """<style>
.mr-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(235px,1fr));gap:18px;margin:8px 0 4px}
.mr-card{border-radius:14px;overflow:hidden;border:1px solid rgba(128,128,128,.28);display:flex;flex-direction:column}
.mr-poster{padding:14px;color:#fff;min-height:170px;display:flex;flex-direction:column;justify-content:space-between}
.mr-top{display:flex;justify-content:space-between;align-items:center;font-size:12px;opacity:.95}
.mr-rank{background:rgba(255,255,255,.2);border-radius:999px;padding:2px 10px;font-weight:700}
.mr-title{font-size:21px;font-weight:800;line-height:1.15;margin:14px 0 6px;word-break:break-word}
.mr-meta{font-size:13px;opacity:.95}
.mr-chips{margin-top:8px}
.mr-chip{display:inline-block;font-size:11px;background:rgba(255,255,255,.18);border-radius:999px;padding:2px 9px;margin:0 4px 4px 0}
.mr-body{padding:12px 14px 14px;font-size:14px;line-height:1.45}
.mr-label{font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;opacity:.65;margin-top:8px}
.mr-label:first-child{margin-top:0}
.mr-auto{font-size:11px;opacity:.65;margin-top:8px}
</style>"""


def _gradient(title: str) -> str:
    hue = int(hashlib.md5(title.encode("utf-8")).hexdigest()[:6], 16) % 360
    return f"linear-gradient(155deg,hsl({hue},55%,32%),hsl({(hue + 40) % 360},60%,16%))"


def card_html(rec, rank: int) -> str:
    chips = "".join(f'<span class="mr-chip">{escape(g)}</span>' for g in rec.genres)
    why = (
        f'<div class="mr-label">Why you may like it</div><div>{escape(rec.why)}</div>' if rec.why else ""
    )
    auto = '<div class="mr-auto">Reason auto-generated from CSV data (AI explanation not used).</div>' if rec.source == "auto" else ""
    return (
        '<div class="mr-card">'
        f'<div class="mr-poster" style="background:{_gradient(rec.title)}">'
        f'<div class="mr-top"><span class="mr-rank">#{rank}</span><span>{escape(rec.language)}</span></div>'
        f'<div><div class="mr-title">{escape(rec.title)}</div>'
        f'<div class="mr-meta">{rec.year} &nbsp;·&nbsp; ★ {rec.rating:.1f}/10</div>'
        f'<div class="mr-chips">{chips}</div></div></div>'
        f'<div class="mr-body"><div class="mr-label">Reason</div><div>{escape(rec.reason)}</div>{why}{auto}</div>'
        "</div>"
    )


def grid_html(recs) -> str:
    return '<div class="mr-grid">' + "".join(card_html(r, i) for i, r in enumerate(recs, 1)) + "</div>"
