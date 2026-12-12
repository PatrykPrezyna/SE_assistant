"""The progress report as a PowerPoint file (spec 0049).

Written with the standard library only: a .pptx is a zip of XML parts.
`build(report)` takes the plain data of `overview.report_data` and
returns the bytes of a six-slide deck: title, the trace then and now,
what changed in the model, method progress, the connected models, and
what needs attention.
"""

import io
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape

CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.presentationml.presentation"
)

EMU = 914400                       # one inch
WIDTH, HEIGHT = 12192000, 6858000  # 16:9
LEFT = int(0.7 * EMU)
INNER = WIDTH - 2 * LEFT

INK, MUTED, ACCENT = "1B2330", "5B6676", "1A62B8"
OK, WARN, TRACK, LINE = "1E7B46", "B25E09", "E6EAF0", "D5DAE2"

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

MAX_LINES = 8


def _clean(text):
    """Text that may stand in XML: no control characters."""
    return "".join(ch for ch in str(text) if ch in "\t" or ord(ch) >= 32)


def _day(iso):
    try:
        when = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return ""
    return when.astimezone(timezone.utc).strftime("%Y-%m-%d")


class _Slide:
    """Shapes of one slide. Positions and sizes are in EMU."""

    def __init__(self):
        self.shapes = []

    def _next(self):
        return len(self.shapes) + 2

    def text(self, x, y, w, h, lines, size=18, color=INK, bold=False):
        """A text box. `lines` is text, or a list of text or
        (text, {size, color, bold}) for a line of its own style."""
        if isinstance(lines, str):
            lines = [lines]
        paragraphs = []
        for line in lines:
            style = {}
            if isinstance(line, tuple):
                line, style = line
            run_size = style.get("size", size)
            run_color = style.get("color", color)
            run_bold = style.get("bold", bold)
            paragraphs.append(
                '<a:p><a:r><a:rPr lang="en-US" sz="%d" b="%d" dirty="0">'
                '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
                '<a:latin typeface="Segoe UI"/></a:rPr><a:t>%s</a:t></a:r></a:p>'
                % (run_size * 100, 1 if run_bold else 0, run_color,
                   escape(_clean(line))))
        sid = self._next()
        self.shapes.append(
            '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Text %d"/>'
            '<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr>'
            '<p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0" '
            'anchor="t"><a:normAutofit/></a:bodyPr><a:lstStyle/>%s</p:txBody></p:sp>'
            % (sid, sid, x, y, w, h, "".join(paragraphs)))

    def rect(self, x, y, w, h, fill):
        sid = self._next()
        self.shapes.append(
            '<p:sp><p:nvSpPr><p:cNvPr id="%d" name="Bar %d"/><p:cNvSpPr/><p:nvPr/>'
            '</p:nvSpPr><p:spPr><a:xfrm><a:off x="%d" y="%d"/>'
            '<a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            '<a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:ln><a:noFill/></a:ln>'
            '</p:spPr><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="en-US"/>'
            '</a:p></p:txBody></p:sp>' % (sid, sid, x, y, max(w, 1), max(h, 1), fill))

    def title(self, text, sub=""):
        self.text(LEFT, int(0.55 * EMU), INNER, int(0.6 * EMU), text, size=28, bold=True)
        self.rect(LEFT, int(1.2 * EMU), int(0.9 * EMU), int(0.05 * EMU), ACCENT)
        if sub:
            self.text(LEFT, int(1.35 * EMU), INNER, int(0.4 * EMU), sub,
                      size=14, color=MUTED)

    def xml(self):
        return (HEAD + '<p:sld %s><p:cSld><p:spTree>'
                '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
                '</p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
                '<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>'
                '</a:xfrm></p:grpSpPr>%s</p:spTree></p:cSld>'
                '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
                % (NS, "".join(self.shapes)))


def _capped(names, limit=MAX_LINES):
    names = list(names)
    if len(names) <= limit:
        return names
    return names[:limit - 1] + ["and %d more" % (len(names) - limit + 1)]


def _since_text(report):
    since = report.get("since")
    if not since:
        return ""
    return "since %s (%s)" % (since["name"], _day(since["at"]))


def _title_slide(report):
    slide = _Slide()
    slide.rect(0, 0, WIDTH, int(0.18 * EMU), ACCENT)
    slide.text(LEFT, int(2.2 * EMU), INNER, int(1.0 * EMU), report["project"],
               size=44, bold=True)
    heading = ("Progress " + _since_text(report)) if report.get("since") \
        else "Project status"
    slide.text(LEFT, int(3.3 * EMU), INNER, int(0.5 * EMU), heading,
               size=22, color=ACCENT)
    if report.get("summary"):
        slide.text(LEFT, int(4.0 * EMU), int(INNER * 0.75), int(1.0 * EMU),
                   report["summary"], size=16, color=MUTED)
    slide.text(LEFT, int(6.5 * EMU), INNER, int(0.4 * EMU),
               "Generated by System Explorer on %s" % _day(report["generated"]),
               size=12, color=MUTED)
    return slide


TRACE_ROWS = (
    ("stakeholders", "Stakeholders with a need"),
    ("needs", "Needs with a requirement"),
    ("satisfied", "Requirements satisfied"),
    ("verified", "Requirements verified"),
)


def _trace_slide(report):
    slide = _Slide()
    slide.title("Where the trace stands",
                "Counted from the model. " + (
                    "Before is the state at %s." % report["since"]["name"]
                    if report.get("since") else "No baseline to compare with yet."))
    now, then = report.get("status") or {}, report.get("statusThen") or {}
    y = int(2.1 * EMU)
    label_w, bar_x = int(3.6 * EMU), LEFT + int(3.8 * EMU)
    bar_w = int(4.6 * EMU)
    for key, label in TRACE_ROWS:
        part = now.get(key) or {}
        total, done = part.get("total") or 0, part.get("done") or 0
        slide.text(LEFT, y, label_w, int(0.4 * EMU), label, size=16)
        slide.rect(bar_x, y + int(0.08 * EMU), bar_w, int(0.2 * EMU), TRACK)
        if total and done:
            slide.rect(bar_x, y + int(0.08 * EMU), int(bar_w * min(done, total) / total),
                       int(0.2 * EMU), OK if done >= total else ACCENT)
        value = "%d of %d" % (done, total)
        before = then.get(key) if isinstance(then.get(key), dict) else None
        lines = [(value, {"bold": True})]
        if before is not None:
            was = "%d of %d" % (before.get("done") or 0, before.get("total") or 0)
            lines.append(("unchanged" if was == value else "was " + was,
                          {"size": 12, "color": MUTED}))
        slide.text(bar_x + bar_w + int(0.3 * EMU), y - int(0.02 * EMU),
                   int(2.4 * EMU), int(0.7 * EMU), lines, size=16)
        y += int(0.95 * EMU)
    warnings = now.get("warnings") or 0
    line = "%d model warning%s" % (warnings, "" if warnings == 1 else "s")
    if isinstance(then.get("warnings"), int) and then["warnings"] != warnings:
        line += " (was %d)" % then["warnings"]
    slide.text(LEFT, y + int(0.1 * EMU), INNER, int(0.4 * EMU), line, size=16,
               color=WARN if warnings else OK)
    return slide


def _change_line(row):
    """One element, and the field lines under a change (spec 0099)."""
    label = "%s (%s)" % (row["name"], row["kind"]) if row.get("kind") else row["name"]
    detail = row.get("detail") or []
    if detail:
        return label + " — " + "; ".join(detail)
    return label


def _changes_slide(report):
    slide = _Slide()
    changes = report.get("changes")
    if not changes:
        slide.title("What changed in the model")
        slide.text(LEFT, int(2.1 * EMU), INNER, int(1.0 * EMU), [
            "No baseline has been set, so there is nothing to compare with yet.",
            ("Set one on the Overview page at a meeting or a review; the next "
             "report tells the progress since then.", {"size": 14, "color": MUTED}),
        ], size=18)
        return slide
    since = _since_text(report)
    slide.title("What changed in the model", since[:1].upper() + since[1:])
    column = int(INNER / 3)
    for index, (key, label, color) in enumerate((
            ("added", "Added", OK), ("changed", "Changed", ACCENT),
            ("removed", "Removed", WARN))):
        rows = changes.get(key) or []
        x = LEFT + index * column
        slide.text(x, int(2.0 * EMU), column - int(0.3 * EMU), int(0.9 * EMU), [
            (str(len(rows)), {"size": 40, "bold": True, "color": color}),
        ])
        slide.text(x, int(2.85 * EMU), column - int(0.3 * EMU), int(0.4 * EMU),
                   label, size=14, color=MUTED)
        names = _capped(_change_line(r) for r in rows)
        if names:
            slide.text(x, int(3.4 * EMU), column - int(0.3 * EMU), int(3.2 * EMU),
                       names, size=13)
    return slide


METHOD_MARK = {"done": ("✓", OK), "open": ("●", ACCENT),
               "next": ("○", ACCENT), "later": ("○", MUTED)}
METHOD_WORD = {"done": "Done", "open": "In progress", "next": "Next",
               "later": "Not started", "optional": "Optional"}


def _method_slide(report):
    slide = _Slide()
    rows = report.get("method") or []
    # the optional additions are listed, not counted (spec 0059)
    core = [r for r in rows if not r.get("optional")]
    done = sum(1 for r in core if r["status"] == "done")
    slide.title("Method progress",
                "%d of %d activities done" % (done, len(core)) if rows
                else "The guided activities are not installed with this explorer.")
    y = int(2.0 * EMU)
    step = int(min(0.55, 4.6 / max(len(rows), 1)) * EMU)
    for row in rows:
        mark, color = METHOD_MARK.get(row["status"], METHOD_MARK["later"])
        slide.text(LEFT, y, int(0.4 * EMU), step, mark, size=16, color=color, bold=True)
        slide.text(LEFT + int(0.45 * EMU), y, int(6.5 * EMU), step, row["name"],
                   size=16, color=INK if row["status"] not in ("later", "optional")
                   else MUTED)
        word = METHOD_WORD.get(row["status"], "")
        rules = row.get("rules") or {}
        if row["status"] == "open" and rules.get("total"):
            word += " · %d of %d exit rules met" % (rules.get("met") or 0,
                                                         rules["total"])
        slide.text(LEFT + int(7.2 * EMU), y, int(4.5 * EMU), step, word,
                   size=14, color=color)
        y += step
    return slide


def _connections_slide(report):
    slide = _Slide()
    cards = report.get("connections") or []
    slide.title("Connected models",
                "Synchronizations " + _since_text(report) if report.get("since")
                else "Every synchronization reported so far")
    if not cards:
        slide.text(LEFT, int(2.1 * EMU), INNER, int(0.5 * EMU),
                   "No connected model is listed for this project.", size=18,
                   color=MUTED)
        return slide
    y = int(2.0 * EMU)
    room = int(4.7 * EMU)
    shown = cards[:4]
    block = int(room / len(shown))
    for card in shown:
        about = " · ".join(x for x in (card.get("tool"), card.get("discipline")) if x)
        if not card.get("lastSync"):
            state, color = "Not synchronized yet", MUTED
        elif card.get("behind"):
            state, color = "Model changed since the last synchronization", WARN
        else:
            state, color = "In step, last synchronized %s" % _day(card["lastSync"]), OK
        reports = card.get("reports") or []
        lines = [(card["name"] + ("  —  " + about if about else ""),
                  {"size": 16, "bold": True}),
                 (state + " · %d report%s in this period"
                  % (len(reports), "" if len(reports) == 1 else "s"),
                  {"size": 13, "color": color})]
        for entry in _capped(reports, 3):
            if isinstance(entry, str):
                lines.append((entry, {"size": 12, "color": MUTED}))
                continue
            count = entry.get("artifacts")
            tail = " · ".join(x for x in (
                entry.get("via"),
                "%d artifact%s" % (count, "" if count == 1 else "s")
                if isinstance(count, int) else "",
                _day(entry["at"])) if x)
            lines.append(("%s  %s  · %s" % (
                entry["id"], entry.get("message") or "Synchronized", tail),
                {"size": 12, "color": MUTED}))
        slide.text(LEFT, y, INNER, block - int(0.1 * EMU), lines)
        y += block
    if len(cards) > len(shown):
        slide.text(LEFT, int(6.75 * EMU), INNER, int(0.3 * EMU),
                   "and %d more connected models" % (len(cards) - len(shown)),
                   size=12, color=MUTED)
    return slide


def _attention_slide(report):
    slide = _Slide()
    items = report.get("attention") or []
    slide.title("Needs attention",
                "%d item%s" % (len(items), "" if len(items) == 1 else "s")
                if items else "")
    if not items:
        slide.text(LEFT, int(2.1 * EMU), INNER, int(0.5 * EMU),
                   "Nothing needs attention.", size=20, color=OK)
        return slide
    slide.text(LEFT, int(2.0 * EMU), INNER, int(4.6 * EMU),
               ["•  " + text for text in _capped(items, 10)], size=15)
    return slide


def slides(report):
    return [_title_slide(report), _trace_slide(report), _changes_slide(report),
            _method_slide(report), _connections_slide(report),
            _attention_slide(report)]


# ---- the fixed parts of the package ----

def _rels(pairs):
    return (HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">' + "".join(
                '<Relationship Id="%s" Type="%s" Target="%s"/>' % row
                for row in pairs) + '</Relationships>')


THEME = (HEAD + '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
         'name="System Explorer"><a:themeElements>'
         '<a:clrScheme name="System Explorer">'
         '<a:dk1><a:srgbClr val="1B2330"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
         '<a:dk2><a:srgbClr val="5B6676"/></a:dk2><a:lt2><a:srgbClr val="F4F6F9"/></a:lt2>'
         '<a:accent1><a:srgbClr val="1A62B8"/></a:accent1>'
         '<a:accent2><a:srgbClr val="1E7B46"/></a:accent2>'
         '<a:accent3><a:srgbClr val="B25E09"/></a:accent3>'
         '<a:accent4><a:srgbClr val="7A4FC0"/></a:accent4>'
         '<a:accent5><a:srgbClr val="0E8A94"/></a:accent5>'
         '<a:accent6><a:srgbClr val="B3261E"/></a:accent6>'
         '<a:hlink><a:srgbClr val="1A62B8"/></a:hlink>'
         '<a:folHlink><a:srgbClr val="7A4FC0"/></a:folHlink></a:clrScheme>'
         '<a:fontScheme name="System Explorer">'
         '<a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/>'
         '</a:majorFont>'
         '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/>'
         '</a:minorFont></a:fontScheme>'
         '<a:fmtScheme name="System Explorer"><a:fillStyleLst>'
         + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 +
         '</a:fillStyleLst><a:lnStyleLst>'
         + ('<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
            '<a:prstDash val="solid"/></a:ln>') * 3 +
         '</a:lnStyleLst><a:effectStyleLst>'
         + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3 +
         '</a:effectStyleLst><a:bgFillStyleLst>'
         + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 +
         '</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')

_EMPTY_TREE = ('<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
               '<a:effectLst/></p:bgPr></p:bg><p:spTree>'
               '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
               '</p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
               '<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>'
               '</a:xfrm></p:grpSpPr></p:spTree></p:cSld>')

MASTER = (HEAD + '<p:sldMaster %s>' % NS + _EMPTY_TREE +
          '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
          'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
          'accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
          '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/>'
          '</p:sldLayoutIdLst></p:sldMaster>')

LAYOUT = (HEAD + '<p:sldLayout %s type="blank" preserve="1">' % NS
          + '<p:cSld name="Blank"><p:spTree>'
          '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/>'
          '</p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/>'
          '<a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/>'
          '</a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
          '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')


def build(report):
    """The .pptx file of `report`, as bytes."""
    deck = slides(report)
    count = len(deck)
    types = (HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
             'content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-'
             'package.relationships+xml"/>'
             '<Default Extension="xml" ContentType="application/xml"/>'
             '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.'
             'openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
             '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="'
             'application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
             '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="'
             'application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
             '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.'
             'openxmlformats-officedocument.theme+xml"/>'
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.'
             'openxmlformats-package.core-properties+xml"/>'
             + "".join(
                 '<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/'
                 'vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % n
                 for n in range(1, count + 1))
             + '</Types>')
    presentation = (
        HEAD + '<p:presentation %s saveSubsetFonts="1">' % NS
        + '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/>'
        '</p:sldMasterIdLst><p:sldIdLst>'
        + "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + n, n + 2)
                  for n in range(1, count + 1))
        + '</p:sldIdLst><p:sldSz cx="%d" cy="%d"/>' % (WIDTH, HEIGHT)
        + '<p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    presentation_rels = _rels(
        [("rId1", REL + "/slideMaster", "slideMasters/slideMaster1.xml"),
         ("rId2", REL + "/theme", "theme/theme1.xml")]
        + [("rId%d" % (n + 2), REL + "/slide", "slides/slide%d.xml" % n)
           for n in range(1, count + 1)])
    title = "%s — progress report" % report.get("project", "Project")
    stamp = report.get("generated") or datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")
    core = (HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/'
            'package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" '
            'xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>System Explorer</dc:creator>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created>'
            '<dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified>'
            '</cp:coreProperties>' % (escape(_clean(title)), stamp, stamp))

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", _rels([
            ("rId1", REL + "/officeDocument", "ppt/presentation.xml"),
            ("rId2", "http://schemas.openxmlformats.org/package/2006/relationships/"
                     "metadata/core-properties", "docProps/core.xml")]))
        z.writestr("docProps/core.xml", core)
        z.writestr("ppt/presentation.xml", presentation)
        z.writestr("ppt/_rels/presentation.xml.rels", presentation_rels)
        z.writestr("ppt/theme/theme1.xml", THEME)
        z.writestr("ppt/slideMasters/slideMaster1.xml", MASTER)
        z.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", _rels([
            ("rId1", REL + "/slideLayout", "../slideLayouts/slideLayout1.xml"),
            ("rId2", REL + "/theme", "../theme/theme1.xml")]))
        z.writestr("ppt/slideLayouts/slideLayout1.xml", LAYOUT)
        z.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _rels([
            ("rId1", REL + "/slideMaster", "../slideMasters/slideMaster1.xml")]))
        for n, slide in enumerate(deck, 1):
            z.writestr("ppt/slides/slide%d.xml" % n, slide.xml())
            z.writestr("ppt/slides/_rels/slide%d.xml.rels" % n, _rels([
                ("rId1", REL + "/slideLayout", "../slideLayouts/slideLayout1.xml")]))
    return out.getvalue()
