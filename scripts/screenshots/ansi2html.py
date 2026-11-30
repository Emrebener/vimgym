"""ansi2html.py CAPTURE HTML COLS: turn a `tmux capture-pane -e -p` dump into an HTML page that
draws it cell for cell, in Catppuccin Mocha and JetBrainsMono Nerd Font Mono, for make.sh to
screenshot."""
import html
import re
import sys

TEXT, BASE = "#cdd6f4", "#1e1e2e"  # Catppuccin Mocha text and base

# The 16 ANSI colours, as Mocha draws them, for any 4-bit colour code in the capture.
ANSI16 = ["#45475a", "#f38ba8", "#a6e3a1", "#f9e2af", "#89b4fa", "#f5c2e7", "#94e2d5", "#bac2de",
          "#585b70", "#f38ba8", "#a6e3a1", "#f9e2af", "#89b4fa", "#f5c2e7", "#94e2d5", "#a6adc8"]

SGR = re.compile(r"\x1b\[([0-9;:]*)m")
OTHER = re.compile(r"\x1b(\[[0-9;?]*[A-Za-ln-z]|\][^\x07]*\x07|[()][A-Z0-9])")  # not SGR


def colour256(n):
    if n < 16:
        return ANSI16[n]
    if n < 232:
        n -= 16
        steps = [0, 95, 135, 175, 215, 255]
        return "#%02x%02x%02x" % (steps[n // 36], steps[n // 6 % 6], steps[n % 6])
    v = 8 + (n - 232) * 10
    return "#%02x%02x%02x" % (v, v, v)


def fresh():
    return {"fg": None, "bg": None, "bold": False, "faint": False, "italic": False, "under": False}


def apply_sgr(st, params):
    ps = [int(p) if p else 0 for p in re.split("[;:]", params)] or [0]
    k = 0
    while k < len(ps):
        p = ps[k]
        if p == 0:
            st = fresh()
        elif p == 1:
            st["bold"] = True
        elif p == 2:
            st["faint"] = True
        elif p == 3:
            st["italic"] = True
        elif p == 4:
            st["under"] = True
        elif p == 22:
            st["bold"] = st["faint"] = False
        elif p == 23:
            st["italic"] = False
        elif p == 24:
            st["under"] = False
        elif p == 39:
            st["fg"] = None
        elif p == 49:
            st["bg"] = None
        elif 30 <= p <= 37 or 90 <= p <= 97:
            st["fg"] = ANSI16[p - 30 if p < 90 else p - 82]
        elif 40 <= p <= 47 or 100 <= p <= 107:
            st["bg"] = ANSI16[p - 40 if p < 100 else p - 92]
        elif p in (38, 48) and k + 1 < len(ps):
            key = "fg" if p == 38 else "bg"
            if ps[k + 1] == 2:
                st[key] = "#%02x%02x%02x" % tuple(ps[k + 2:k + 5])
                k += 4
            elif ps[k + 1] == 5:
                st[key] = colour256(ps[k + 2])
                k += 2
        k += 1
    return st


def render_line(line):
    line = OTHER.sub("", line)
    st, pos, col, parts = fresh(), 0, 0, []

    def emit(text, st):
        nonlocal col
        cells = []
        for ch in text:  # a tab moves to the next 8-column stop, as in the terminal
            if ch == "\t":
                n = 8 - col % 8
                cells.append(" " * n)
                col += n
            else:
                cells.append(ch)
                col += 1
        if not cells:
            return
        css = ["color:%s" % (st["fg"] or TEXT)]
        if st["bg"]:
            css.append("background:%s" % st["bg"])
        if st["bold"]:
            css.append("font-weight:bold")
        if st["faint"]:
            css.append("opacity:.6")
        if st["italic"]:
            css.append("font-style:italic")
        if st["under"]:
            css.append("text-decoration:underline")
        parts.append('<span style="%s">%s</span>' % (";".join(css), html.escape("".join(cells))))

    for m in SGR.finditer(line):
        emit(line[pos:m.start()], st)
        st = apply_sgr(dict(st), m.group(1))
        pos = m.end()
    emit(line[pos:], st)
    return '<div class="l">%s</div>' % "".join(parts)


def main():
    src, dst, cols = sys.argv[1], sys.argv[2], int(sys.argv[3])
    with open(src, encoding="utf-8") as f:
        body = "\n".join(render_line(l) for l in f.read().rstrip("\n").split("\n"))
    page = f"""<!doctype html><meta charset="utf-8"><style>
html, body {{ margin: 0; background: {BASE}; }}
.t {{ font-family: "JetBrainsMono Nerd Font Mono"; font-size: 16px; line-height: 21px;
     padding: 14px 16px; width: {cols}ch; color: {TEXT}; font-variant-ligatures: none; }}
.l {{ white-space: pre; height: 21px; overflow: hidden; }}
</style><div class="t">{body}</div>"""
    with open(dst, "w", encoding="utf-8") as f:
        f.write(page)


main()
