"""Two ways to hand a result to someone else: one web page that needs nothing else, and a PDF."""
import io
import json
import os
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib.styles import ParagraphStyle

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
HOT, INK, SOFT, RULE, PANEL = (colors.HexColor(c) for c in ("#f2542b", "#17110e", "#6a5d56", "#e2d8d2", "#f6f1ee"))
EDGE = 48
WIDTH = A4[0] - 2 * EDGE


def page(report, mac):
    def text(name):
        with open(os.path.join(WEB, name), encoding="utf-8") as fh:
            return fh.read()
    safe = {k: mac.get(k) for k in ("name", "chip", "groups", "gpu", "summary")}
    data = json.dumps({"r": report, "mac": safe}).replace("<", "\\u003c")
    title = f"{report['mac'] or 'Mac'} scores {report['overall']:,}" if report["overall"] else "PowerScope result"
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><style>{text("style.css")}</style></head><body>
<header class="top"><span class="logo"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M3 3h12v12H3zM17 3h12v12H17zM3 17h12v12H3z"/><path class="hot" d="M17 17h12v12H17z"/></svg>PowerScope</span></header>
<main><div class="band" id="top"></div><section class="wrap"><h2>The Mac</h2><div class="facts" id="facts"></div></section><div id="body"></div></main>
<footer><p>Made with PowerScope. Scores compare Macs tested with PowerScope, not with other benchmarks.</p></footer>
<script>{text("view.js")}
const {{ r, mac }} = {data};
$("#top").innerHTML = verdict(r); $("#body").innerHTML = reportHtml(r);
$("#facts").innerHTML = (mac.summary || []).filter((s) => s[1]).map(([k, v, s]) => `<div><span>${{esc(k)}}</span><b>${{esc(v)}}</b><small>${{esc(s)}}</small></div>`).join("");
plotReport(r, document); countUp(document);</script></body></html>"""


def _style(size, bold=False, colour=INK, after=0, before=0):
    return ParagraphStyle(f"s{size}{bold}{colour}{after}{before}", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size, leading=size * 1.35,
                          textColor=colour, spaceAfter=after, spaceBefore=before, keepWithNext=before > 0)


BODY, SMALL, HEAD = _style(9.5), _style(8.5, colour=SOFT), _style(16, True, after=6, before=18)


def _p(value, style=BODY):
    return Paragraph(escape(str(value)), style)


def _table(rows, shares, header=False):
    out = Table([[c if not isinstance(c, str) else _p(c, SMALL if header and i == 0 else BODY) for c in r] for i, r in enumerate(rows)],
                colWidths=[WIDTH * s for s in shares], repeatRows=1 if header else 0)
    out.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (0, -1), 0),
                             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return out


class Bar:
    """A bar on a shared scale, with a tick at 1x."""
    def __init__(self, share, tick):
        self.share, self.tick = share, tick

    def cell(self, width=250):
        from reportlab.graphics.shapes import Drawing, Line, Rect
        d = Drawing(width, 12)
        d.add(Rect(0, 1, width, 10, fillColor=PANEL, strokeColor=None))
        d.add(Rect(0, 1, width * self.share, 10, fillColor=HOT, strokeColor=None))
        d.add(Line(width * self.tick, -1, width * self.tick, 13, strokeColor=INK, strokeWidth=1.2))
        return d


def pdf(r, mac, checks):
    def first(canvas: Canvas, _doc):
        top = A4[1]
        canvas.setFillColor(HOT)
        canvas.rect(0, top - 210, A4[0], 210, stroke=0, fill=1)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 13)
        canvas.drawString(EDGE, top - 40, "PowerScope")
        canvas.setFont("Helvetica-Bold", 84 if r["overall"] else 36)
        canvas.drawString(EDGE - 4, top - 125, f"{r['overall']:,}" if r["overall"] else "No overall score")
        for i, (size, words) in enumerate(((15, r["headline"] + (f"  Grade {r['grade'][0]}." if r["grade"] else "")),
                                           (10, f"{r['mac']}, {r['chip']}. {r['plan']} test, {r['when']}."))):
            canvas.setFont("Helvetica-Bold" if not i else "Helvetica", size)
            canvas.drawString(EDGE, top - 158 - i * 20, words)
        foot(canvas, _doc)

    def foot(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(SOFT)
        canvas.drawString(EDGE, 26, "Points are for comparing PowerScope results. 1,000 is its reference mid-range laptop.")
        canvas.drawRightString(A4[0] - EDGE, 26, str(doc.page))

    story = [Spacer(1, 172), _p(r["summary"], _style(11))]
    if r["parts"]:
        top = max(2000, *(p["score"] for p in r["parts"])) * 1.02
        story += [_p("How each part did", HEAD), _table([[_p(p["name"], _style(10, True)), Bar(p["score"] / top, 1000 / top).cell(), f"{p['times']}  ({p['score']:,})"]
                                                         for p in r["parts"]], (0.24, 0.54, 0.22))]
    if any(u["tone"] != "none" for u in r["uses"]):
        story += [_p("What it is good for", HEAD), _table([[u["name"], _p(u["level"], _style(9.5, True)), u["why"]] for u in r["uses"]], (0.28, 0.16, 0.56))]
    if r["notes"]:
        words = {"good": "Good", "warn": "Look at this", "bad": "Problem"}
        story += [_p("What we noticed", HEAD), _table([[_p(words[n[0]], _style(9.5, True)), f"{n[1]}. {n[2]}"] for n in r["notes"]], (0.18, 0.82))]
    if mac.get("summary"):
        story += [_p("The Mac", HEAD), _table([[_p(k, SMALL), _p(v, _style(9.5, True)), s] for k, v, s in mac["summary"] if v], (0.2, 0.4, 0.4))]
    if checks:
        story += [_p("Hardware check", HEAD), _table([[k, v] for k, v in checks.items()], (0.3, 0.7))]
    if r["metrics"]:
        story.append(_p("Every number", HEAD))
        for m in r["metrics"]:
            digits = lambda v: f"{v:,.{0 if v >= 100 else 1}f}"
            story += [_table([[m["title"], "Result", "Reference", "Speed"]] + [
                [x["name"], f"{digits(x['value'])} {x['unit']}", digits(x["usual"]), f"{x['points'] / 1000:.1f}x"] for x in m["rows"]], (0.34, 0.28, 0.2, 0.18), True), Spacer(1, 12)]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=EDGE - 6, rightMargin=EDGE - 6, topMargin=44, bottomMargin=48, title="PowerScope result", author="PowerScope").build(
        story, onFirstPage=first, onLaterPages=foot)
    return out.getvalue()
