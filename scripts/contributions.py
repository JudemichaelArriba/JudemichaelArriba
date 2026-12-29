"""Draw the last year of GitHub contributions as 3D pixel blocks.

Runs daily from .github/workflows/contributions.yml and writes
assets/contributions.svg. Only the Python standard library is used.
"""
import datetime
import json
import math
import os
import sys
import urllib.request

OUT = "assets/contributions.svg"
QUERY = """query($login: String!) { user(login: $login) { contributionsCollection {
  contributionCalendar { totalContributions weeks { contributionDays {
    date weekday contributionCount contributionLevel } } } } } }"""
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

# Pixel font: every byte is one column, lowest bit at the top.
FONT = {
    ' ': "000000",
    ',': "807030",
    '0': "3E5149453E",
    '1': "427F40",
    '2': "7249494946",
    '3': "2141494D33",
    '4': "1814127F10",
    '5': "2745454539",
    '6': "3C4A494931",
    '7': "4121110907",
    '8': "3649494936",
    '9': "464949291E",
    'A': "7C1211127C",
    'D': "7F4141413E",
    'F': "7F09090901",
    'J': "2040413F01",
    'L': "7F40404040",
    'M': "7F021C027F",
    'N': "7F0408107F",
    'O': "3E4141413E",
    'S': "2649494932",
    'a': "2054547840",
    'b': "7F28444438",
    'c': "3844444428",
    'd': "384444287F",
    'e': "3854545418",
    'g': "18A4A49C78",
    'h': "7F08040478",
    'i': "447D40",
    'k': "7F102844",
    'l': "417F40",
    'n': "7C08040478",
    'o': "3844444438",
    'p': "FC18242418",
    'r': "7C08040408",
    's': "4854545424",
    't': "04043F4424",
    'u': "3C4040207C",
    'v': "1C2040201C",
    'y': "4C9090907C",
}

# Block colours per level: (top, left side, right side), then the highlight.
BLOCKS = [("#322d74", "#28245f", "#201d50"), ("#6a56c8", "#4c3ca0", "#3a2d80"),
          ("#d868b8", "#a8468e", "#7c3270"), ("#ff9468", "#d8644c", "#a4443e"),
          ("#ffe08a", "#f0a848", "#c07434")]
SHINE = ["#4a44a0", "#a898ff", "#ffb0e4", "#ffd0a8", "#fffbe0"]
W, H = 423, 246
SWEEPS = 14


def fetch(login, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        {"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "contribution-chart"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get("errors") or not data.get("data", {}).get("user"):
        sys.exit(f"GitHub did not return contributions: {data}")
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def text_pixels(text):
    pixels, x = set(), 0
    for ch in text:
        for column in bytes.fromhex(FONT[ch]):
            pixels |= {(x, y) for y in range(8) if column >> y & 1}
            x += 1
        x += 1
    return pixels, x - 1


def triple(b):
    """Scale3x: enlarge the font and keep the diagonals smooth."""
    out = set()
    for x, y in {(x + i, y + j) for x, y in b for i in (-1, 0, 1) for j in (-1, 0, 1)}:
        A, B, C, D, E, F, G, K, I = [((x + i, y + j) in b) for j in (-1, 0, 1) for i in (-1, 0, 1)]
        db, bf = D == B and B != F and D != K, B == F and B != D and F != K
        kd, fk = K == D and K != F and D != B, F == K and F != B and K != D
        cells = [D if db else E, B if (db and E != C) or (bf and E != A) else E, F if bf else E,
                 D if (kd and E != A) or (db and E != G) else E, E, F if (bf and E != I) or (fk and E != C) else E,
                 D if kd else E, K if (fk and E != G) or (kd and E != I) else E, F if fk else E]
        out |= {(3 * x + n % 3, 3 * y + n // 3) for n, on in enumerate(cells) if on}
    return out


class Canvas:
    def __init__(self):
        self.pixels = {}

    def set(self, x, y, color):
        if 0 <= x < W and 0 <= y < H:
            self.pixels[x, y] = color

    def rect(self, x, y, w, h, color):
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.set(i, j, color)

    def text(self, x, y, text, color):
        pixels, width = text_pixels(text)
        for i, j in pixels:
            self.set(x + i, y + j, color)
        return width

    def line(self, a, b, color):
        (x0, y0), (x1, y1) = a, b
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        for k in range(n + 1):
            self.set(round(x0 + (x1 - x0) * k / n), round(y0 + (y1 - y0) * k / n), color)

    def polygon(self, points, color):
        for y in range(H):
            crossings = []
            for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
                if (y0 <= y + .5) != (y1 <= y + .5):
                    crossings.append(x0 + (y + .5 - y0) * (x1 - x0) / (y1 - y0))
            crossings.sort()
            for left, right in zip(crossings[::2], crossings[1::2]):
                for x in range(math.ceil(left - .5), math.ceil(right - .5)):
                    self.set(x, y, color)

    def svg(self):
        rows, paths = {}, {}
        for (x, y), color in self.pixels.items():
            rows.setdefault((color, y), []).append(x)
        for (color, y), xs in sorted(rows.items()):
            xs.sort()
            start = last = xs[0]
            for x in xs[1:] + [None]:
                if x is not None and x == last + 1:
                    last = x
                    continue
                n = last - start + 1
                paths.setdefault(color, []).append(f"M{start} {y}h{n}v1h-{n}z")
                start = last = x
        return "".join(f'<path fill="{color}" d="{"".join(d)}"/>' for color, d in paths.items())


def draw(calendar):
    weeks = [week["contributionDays"] for week in calendar["weeks"]]
    days = [day for week in weeks for day in week]
    total, busiest = calendar["totalContributions"], max(1, *(day["contributionCount"] for day in days))
    streak = best = 0
    for day in days:
        streak = streak + 1 if day["contributionCount"] else 0
        best = max(best, streak)

    c = Canvas()
    for k, color in enumerate(("#12133a", "#151640", "#17184a", "#1a1a50", "#1e1c56", "#241e5d", "#2a2064")):
        c.rect(0, k * 36, W, 36, color)
    for y in range(6, H, 12):
        for x in range(6, W, 12):
            c.set(x, y, "#2c2c66")

    def at(week, day):
        return 82 + (week - day) * 6, 40 + (week + day) * 3

    # Platform with a neon edge.
    n, e = len(weeks), 1.2
    corners = [at(-e, -e), at(n + e, -e), at(n + e, 7 + e), at(-e, 7 + e)]
    for k in range(9, 0, -1):
        c.polygon([(x, y + k) for x, y in corners], "#ff7fa6" if k == 9 else "#3a2a78" if k > 6 else "#2c2464")
    c.polygon(corners, "#231f5a")
    edge = [(round(x), round(y)) for x, y in corners]
    for a, b in zip(edge, edge[1:] + edge[:1]):
        c.line(a, b, "#5a4cb0")

    # Blocks, from the back to the front.
    tops = {}
    cells = sorted(((w + d["weekday"], d["weekday"], w, d) for w, week in enumerate(weeks) for d in week),
                   key=lambda cell: cell[:3])
    for _, weekday, week, day in cells:
        level, (x, y) = LEVELS[day["contributionLevel"]], at(week, weekday)
        top, left, right = BLOCKS[level]
        height = 4 + round(44 * (day["contributionCount"] / busiest) ** .7) if level else 1
        for k in range(height, 0, -1):
            for a in range(-5, 5):
                p = x + a, y + 3 + int((4.5 - abs(a + .5)) // 2) - height + k
                c.set(*p, left if a < 0 else right)
                tops.pop(p, None)
        for row, half in enumerate((1, 3, 5, 3, 1)):
            for a in range(-half, half):
                p = x + a, y + 2 + row - height
                c.set(*p, top)
                tops[p] = week, level
        if level:
            for a, row in ((-1, 0), (0, 0), (-3, 1), (-2, 1), (-5, 2), (-4, 2)):
                c.set(x + a, y + 2 + row - height, SHINE[level])
            for k in range(2, height):
                c.set(x - 1, y + 5 - height + k, top)

    # A light that sweeps over the blocks.
    sweeps = [Canvas() for _ in range(SWEEPS)]
    for (x, y), (week, level) in tops.items():
        sweeps[week * SWEEPS // n].set(x, y, SHINE[level])

    # Month names along the front edge.
    for week, week_days in enumerate(weeks):
        for day in week_days:
            date = datetime.date.fromisoformat(day["date"])
            if date.day == 1:
                name, (x, y) = MONTHS[date.month - 1], at(week, 7 + e)
                c.text(round(x - text_pixels(name)[1] - 6), round(y + 8), name, "#a8a0e8")

    def number(x, y, value, caption, color, right=False):
        pixels, width = text_pixels(value)
        for i, j in triple(pixels):
            c.set(x + i - (width * 3 if right else 0), y + j, color)
        c.text(x - (text_pixels(caption)[1] if right else 0), y + 29, caption, "#c8c4f0")

    number(399, 14, f"{total:,}", "contributions in the last year", "#ffe08a", True)
    number(24, 170, str(best), "day best streak", "#ff9ad0")
    x = 24 + c.text(24, 226, "Less", "#a8a0e8") + 5
    for (top, _, _), shine in zip(BLOCKS, SHINE):
        c.rect(x, 227, 7, 6, top)
        c.rect(x, 227, 7, 1, shine)
        x += 9
    c.text(x + 2, 226, "More", "#a8a0e8")

    for layer in [c] + sweeps:
        for a, b in ((0, 0), (1, 0), (0, 1)):
            for p in ((a, b), (W - 1 - a, b), (a, H - 1 - b), (W - 1 - a, H - 1 - b)):
                layer.pixels.pop(p, None)
    title = f"{total:,} contributions in the last year, best streak {best} days. One block per day, taller on busier days."
    css = (".s{opacity:0;animation:s 6s steps(1) infinite}@keyframes s{0%{opacity:1}4%{opacity:0}}"
           + "".join(f".s{k}{{animation-delay:{k * .12:.2f}s}}" for k in range(SWEEPS))
           + "@media(prefers-reduced-motion:reduce){*{animation:none!important}}")
    layers = "".join(f'<g class="s s{k}">{layer.svg()}</g>' for k, layer in enumerate(sweeps))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W * 2}" height="{H * 2}" '
            f'shape-rendering="crispEdges" role="img" aria-label="{title}"><title>{title}</title>'
            f"<style>{css}</style>{c.svg()}{layers}</svg>\n")


if __name__ == "__main__":
    svg = draw(fetch(os.environ["GITHUB_REPOSITORY_OWNER"], os.environ["GITHUB_TOKEN"]))
    with open(OUT, "w", encoding="utf-8", newline="\n") as file:
        file.write(svg)
    print("Wrote", OUT)
