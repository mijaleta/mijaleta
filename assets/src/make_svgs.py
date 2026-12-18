"""Build the generated parts of the profile README: section headers, the "What I work on"
panel (assets/focus.webp, from the Blender tiles), featured-work cards and the experience timeline.

The palette and fonts match the Blender renders (skyline/post.py). Fonts are subset to the
glyphs each file uses and embedded as WOFF2, because an SVG shown through <img> cannot load
external fonts.

usage: python assets/src/make_svgs.py        (writes into assets/svg/)
"""
import base64
import io
import os
from xml.sax.saxutils import escape

from fontTools import subset
from fontTools.ttLib import TTFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FONTS = os.path.join(ROOT, "skyline", "fonts")
OUT = os.path.join(ROOT, "assets", "svg")

BG = "#070B14"
BG2 = "#0B1220"
EDGE = "#1A2335"
EMERALD = "#00D66E"
MINT = "#6FF0B5"
AMBER = "#FF8A1C"
INK = "#04120B"
WHITE = "#ECEFF5"
MUTED = "#7E8CA4"
DIM = "#5C687E"

FACES = {
    "display": "Unbounded-Black.ttf",
    "mono": "JetBrainsMono-Medium.ttf",
    "monob": "JetBrainsMono-Bold.ttf",
}


def font_css(texts):
    """@font-face rules with each font subset to the characters in texts[face]."""
    rules = []
    for face, fname in FACES.items():
        chars = "".join(sorted(set(texts.get(face, "")))) + " "
        if len(chars) <= 1:
            continue
        font = TTFont(os.path.join(FONTS, fname), recalcTimestamp=False)  # keep output byte-stable
        opts = subset.Options()
        opts.flavor = "woff2"
        opts.layout_features = ["kern", "liga"]
        sub = subset.Subsetter(opts)
        sub.populate(text=chars)
        sub.subset(font)
        buf = io.BytesIO()
        font.flavor = "woff2"
        font.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode()
        rules.append(f"@font-face{{font-family:{face};src:url(data:font/woff2;base64,{b64}) format('woff2');}}")
    return "\n".join(rules)


class Doc:
    """Collects SVG elements and the text drawn with each font."""

    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.parts = []
        self.texts = {k: "" for k in FACES}
        self.defs = []

    def add(self, s):
        self.parts.append(s)

    def text(self, x, y, s, face="mono", size=14, fill=WHITE, anchor="start", extra=""):
        self.texts[face] += s
        self.add(
            f'<text x="{x}" y="{y}" font-family="{face}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" {extra}>{escape(s)}</text>'
        )

    def svg(self):
        css = font_css(self.texts)
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{escape(self.title)}">\n'
            f"<title>{escape(self.title)}</title>\n"
            f"<defs><style>{css}</style>{''.join(self.defs)}</defs>\n" + "\n".join(self.parts) + "\n</svg>\n"
        )

    def save(self, name):
        os.makedirs(OUT, exist_ok=True)
        path = os.path.join(OUT, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.svg())
        print(f"{path}  {os.path.getsize(path) / 1024:.1f} KB")


def panel(d, x, y, w, h, r=14, grad_id="bg"):
    d.defs.append(
        f'<linearGradient id="{grad_id}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{BG2}"/><stop offset="1" stop-color="{BG}"/></linearGradient>'
    )
    d.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="url(#{grad_id})" stroke="{EDGE}"/>')


def brackets(d, x0, y0, x1, y1, color, length=14, width=2, opacity=1.0):
    for cx, cy, sx, sy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
        d.add(
            f'<path d="M{cx} {cy + sy * length} L{cx} {cy} L{cx + sx * length} {cy}" fill="none" '
            f'stroke="{color}" stroke-width="{width}" stroke-linecap="square" opacity="{opacity}"/>'
        )


def tag(d, x, y, text, bg=EMERALD, fg=INK, size=12, face="monob", pad=8):
    """Detector-style filled class label; (x, y) is its top-left. Returns its width."""
    w = round(len(text) * size * 0.6 + 2 * pad)
    h = size + 10
    d.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{bg}"/>')
    d.text(x + pad, y + h - 7, text, face=face, size=size, fill=fg)
    return w


# ---------------------------------------------------------------- section headers
SECTIONS = [
    ("01", "featured_work", "Featured work"),
    ("02", "tech_stack", "Tech stack"),
    ("03", "contributions", "Contribution skyline"),
]


def section_header(num, key, title):
    W, H = 1120, 46
    d = Doc(W, H, title)
    d.defs.append(
        f'<linearGradient id="line" x1="0" x2="1"><stop offset="0" stop-color="{EMERALD}" stop-opacity="0.9"/>'
        f'<stop offset="0.6" stop-color="{EMERALD}" stop-opacity="0.25"/>'
        f'<stop offset="1" stop-color="{EMERALD}" stop-opacity="0"/></linearGradient>'
        f'<linearGradient id="glint" x1="0" x2="1"><stop offset="0" stop-color="{MINT}" stop-opacity="0"/>'
        f'<stop offset="0.5" stop-color="{MINT}" stop-opacity="1"/><stop offset="1" stop-color="{MINT}" stop-opacity="0"/>'
        "</linearGradient>"
    )
    panel(d, 0.5, 0.5, W - 1, H - 1, r=10)
    label = f"{num} · {key}"
    tw = tag(d, 16, 12, label, size=11)
    d.text(16 + tw + 14, 29, title, face="display", size=17, fill=WHITE)
    d.add(f'<rect x="16" y="{H - 7}" width="{W - 32}" height="1" fill="url(#line)"/>')
    d.defs.append(f'<clipPath id="inside"><rect x="16" y="0" width="{W - 32}" height="{H}"/></clipPath>')
    d.add(
        f'<rect x="-160" y="{H - 8}" width="160" height="3" fill="url(#glint)" clip-path="url(#inside)">'
        f'<animate attributeName="x" values="-160;{W};{W}" keyTimes="0;0.55;1" dur="7s" repeatCount="indefinite"/></rect>'
    )
    d.save(f"h-{key}.svg")


# ---------------------------------------------------------------- featured work cards
PROJECTS = [
    {
        "file": "p-poultry.svg",
        "label": "poultry_disease 0.97",
        "accent": EMERALD,
        "title": ["Poultry Disease", "Detection"],
        "body": [
            "Computer-vision system that spots signs of",
            "disease in hens from farm video, built on",
            "video data I annotated in-house.",
        ],
        "chips": ["computer vision", "video annotation", "python"],
    },
    {
        "file": "p-prosecutors.svg",
        "label": "microservices 0.98",
        "accent": AMBER,
        "title": ["Prosecutors Information", "& Service Platform"],
        "body": [
            "Microservice platform with document",
            "authentication, registration and licensing;",
            "I remediated its security-audit findings.",
        ],
        "chips": ["django rest", "microservices", "redis pub/sub"],
    },
    {
        "file": "p-afaan.svg",
        "label": "low_resource_nlp 0.96",
        "accent": AMBER,
        "title": ["Afaan Oromo", "NLP Dataset"],
        "body": [
            "A dataset for natural-language processing",
            "in Afaan Oromo, a widely spoken language",
            "with very few NLP resources.",
        ],
        "chips": ["nlp", "dataset", "afaan oromo"],
    },
    {
        "file": "p-digest.svg",
        "label": "ai_agent 0.95",
        "accent": EMERALD,
        "title": ["daily-digest", "AI Agent"],
        "body": [
            "Personal generative-AI agent that gathers",
            "and summarises what matters each day,",
            "built on the Groq API.",
        ],
        "chips": ["llm agents", "langgraph", "crewai", "groq"],
    },
]


def lattice(d, cx, cy, r, color):
    """Small node lattice, echoing the hero render."""
    import math

    pts = []
    for k in range(7):
        a = math.tau * k / 7 - math.pi / 2
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    pts.append((cx, cy))
    edges = [(i, (i + 1) % 7) for i in range(7)] + [(i, 7) for i in range(0, 7, 2)] + [(i, (i + 3) % 7) for i in range(7)]
    for a, b in edges:
        (x0, y0), (x1, y1) = pts[a], pts[b]
        d.add(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{color}" stroke-width="1.2" opacity="0.55"/>')
    for i, (x, y) in enumerate(pts):
        d.add(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{WHITE}">'
            f'<animate attributeName="opacity" values="1;0.35;1" dur="{2.4 + 0.3 * i:.1f}s" repeatCount="indefinite"/></circle>'
        )


def card(p):
    W, H = 540, 280
    d = Doc(W, H, f"{' '.join(p['title'])}: {' '.join(p['body'])}")
    panel(d, 0.5, 0.5, W - 1, H - 1, r=14)
    a = p["accent"]
    brackets(d, 14, 14, W - 14, H - 14, a, length=16, width=2)
    d.add(f'<rect x="14" y="14" width="{W - 28}" height="{H - 28}" fill="none" stroke="{a}" stroke-opacity="0.18"/>')
    tag(d, 14, 14, p["label"], bg=a)
    lattice(d, W - 70, 78, 30, a)
    y = 86
    for line in p["title"]:
        d.text(34, y, line, face="display", size=23, fill=WHITE)
        y += 30
    y += 8
    for line in p["body"]:
        d.text(34, y, line, size=13.5, fill=MUTED)
        y += 20
    x = 34
    cy = H - 50
    for c in p["chips"]:
        w = round(len(c) * 12 * 0.6 + 18)
        d.add(f'<rect x="{x}" y="{cy}" width="{w}" height="22" rx="11" fill="none" stroke="{a}" stroke-opacity="0.6"/>')
        d.text(x + w / 2, cy + 15, c, size=12, fill=WHITE, anchor="middle")
        x += w + 8
    d.save(p["file"])


# ---------------------------------------------------------------- experience timeline
EXPERIENCE = [
    ("2026 — now", "AI Task Author (contract)", "AfterQuery · Tensium", "SWE-bench-style tasks and reward-hack-resistant verifiers", True, EMERALD),
    ("2026 — now", "AI Task Author (contract)", "RustLabs Experts", "Terminal-Bench and Terminal-Bench Science tasks for frontier agents", True, EMERALD),
    ("2025 — now", "Senior Full Stack Developer", "Ethiopian Artificial Intelligence Institute", "full-stack AI apps, RAG chatbots, BI dashboards", True, AMBER),
    ("2024 — now", "Senior Computer Vision Engineer", "Ethiopian Artificial Intelligence Institute", "detection pipelines, video annotation, model deployment", True, AMBER),
    ("2024", "Senior Backend Developer", "DrongoERP", "scalable APIs, schema design, biometric-device integration", False, MUTED),
    ("2020 — 2024", "Full-Stack Developer", "Debo Engineering PLC", "Java, Python and React web apps; an SMS gateway", False, MUTED),
    ("2024", "B.Sc. Software Engineering", "Jimma University", "thesis: an AI-guided tractor that plants maize and drops fertilizer", False, MUTED),
]


def timeline():
    W = 1120
    row = 74
    top = 44
    H = top + row * len(EXPERIENCE) + 10
    d = Doc(W, H, "Experience timeline")
    panel(d, 0.5, 0.5, W - 1, H - 1, r=14)
    x_line = 196
    d.add(f'<line x1="{x_line}" y1="{top - 6}" x2="{x_line}" y2="{H - 30}" stroke="{EDGE}" stroke-width="2"/>')
    for i, (when, role, org, what, live, col) in enumerate(EXPERIENCE):
        y = top + i * row
        d.text(x_line - 26, y + 18, when, face="monob", size=13, fill=MUTED, anchor="end")
        if live:
            d.add(
                f'<circle cx="{x_line}" cy="{y + 13}" r="7" fill="none" stroke="{col}" stroke-width="2">'
                f'<animate attributeName="r" values="6;13;6" dur="2.6s" begin="{i * 0.4:.1f}s" repeatCount="indefinite"/>'
                f'<animate attributeName="opacity" values="0.9;0;0.9" dur="2.6s" begin="{i * 0.4:.1f}s" repeatCount="indefinite"/></circle>'
            )
        d.add(f'<circle cx="{x_line}" cy="{y + 13}" r="6" fill="{col if live else BG}" stroke="{col}" stroke-width="2"/>')
        d.text(x_line + 28, y + 19, role, face="display", size=17, fill=WHITE)
        d.text(x_line + 28, y + 41, org, face="monob", size=13, fill=col if live else MINT)
        d.text(x_line + 28, y + 60, what, size=13, fill=MUTED)
    d.save("experience.svg")


# ---------------------------------------------------------------- "What I work on" panel
FOCUS = [
    ("vision", "AI & Computer Vision", ["Detection and video-analysis", "pipelines, annotation,", "model deployment"]),
    ("rag", "LLM & RAG apps", ["RAG chatbots and AI APIs,", "agents (LangGraph, CrewAI),", "Groq API, MCP"]),
    ("stack", "Full-stack", ["Django, Java, Node.js,", "React + TypeScript,", "PostgreSQL, Docker, CI/CD"]),
    ("evals", "Evaluation", ["SWE-bench and Terminal-", "Bench tasks, robust", "verifiers and tests"]),
]


def focus_panel():
    """One rounded panel: the four Blender tiles with a title and a short caption under each."""
    from PIL import Image, ImageDraw, ImageFont

    S = 2  # draw at 2x, downsample for crisp text
    W, H, R = 1120, 352, 14
    img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    hexrgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
    dr.rounded_rectangle((0, 0, W * S - 1, H * S - 1), radius=R * S, fill=hexrgb(BG), outline=hexrgb(EDGE), width=S)
    f_title = ImageFont.truetype(os.path.join(FONTS, "Unbounded-Black.ttf"), 17 * S)
    f_body = ImageFont.truetype(os.path.join(FONTS, "JetBrainsMono-Medium.ttf"), 13 * S)
    col = W / 4
    tile = 190
    for i, (name, title, body) in enumerate(FOCUS):
        cx = col * i + col / 2
        t = Image.open(os.path.join(ROOT, "assets", f"{name}.webp")).convert("RGBA").resize((tile * S, tile * S), Image.LANCZOS)
        img.alpha_composite(t, (int((cx - tile / 2) * S), 26 * S))
        y = 26 + tile + 30
        dr.text((cx * S, y * S), title, font=f_title, fill=hexrgb(WHITE), anchor="ms")
        y += 26
        for line in body:
            dr.text((cx * S, y * S), line, font=f_body, fill=hexrgb(MUTED), anchor="ms")
            y += 20
    for i in range(1, 4):
        x = int(col * i * S)
        dr.line((x, 36 * S, x, (H - 36) * S), fill=hexrgb(EDGE), width=S)
    out = img.resize((W, H), Image.LANCZOS)
    path = os.path.join(ROOT, "assets", "focus.webp")
    out.save(path, "WEBP", quality=92, method=6)
    print(f"{path}  {os.path.getsize(path) / 1024:.1f} KB")


if __name__ == "__main__":
    for s in SECTIONS:
        section_header(*s)
    for p in PROJECTS:
        card(p)
    # Not on the profile at the moment; run these to bring the sections back:
    # focus_panel()  -> assets/focus.webp
    # timeline()     -> assets/svg/experience.svg
