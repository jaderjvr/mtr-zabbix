"""Desenha o relatório do MTR como imagem PNG: uma linha por salto, em colunas.

Dois desenhistas com o mesmo layout:
  * PillowBackend: fonte de verdade (Selawik, aberta e parecida com a Segoe UI do Windows), com acentos.
    Usado quando o Pillow está instalado e há um arquivo de fonte.
  * DotBackend: fonte de pontos 5x7 só com a biblioteca padrão (maiúsculas, sem acentos).
    Reserva, para o alerta nunca deixar de sair.

Fonte própria (por exemplo a Segoe UI, copiada de um Windows seu): variáveis MTR_FONT e MTR_FONT_BOLD
ou os arquivos fonts/regular.ttf e fonts/bold.ttf dentro da pasta de dados (/var/lib/mtr-zabbix).
"""
import math
import os
import struct
import time
import unicodedata
import zlib

PAD = 20
MAX_CHARS = 72          # textos maiores são cortados com reticências
DNS_MAX_PX = 420        # largura máxima da coluna DNS
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")

BG = (24, 26, 31)
STRIPE = (30, 33, 39)
RULE = (62, 66, 74)
TEXT = (222, 224, 228)
DIM = (128, 132, 140)
GREEN = (87, 201, 120)
RED = (240, 84, 84)
LOSS = (240, 84, 84)        # perda que persiste até o destino
NOISE = (240, 190, 70)      # perda isolada no meio do caminho
START_BG = (66, 30, 34)

# (título, alinhamento): a primeira coluna só leva a marca ">" do salto onde a perda começou
COLUMNS = [("", "l"), ("Salto", "r"), ("ASN", "l"), ("IP", "l"), ("DNS", "l"), ("Perda %", "r"), ("Env.", "r"),
           ("Último ms", "r"), ("Média ms", "r"), ("Melhor ms", "r"), ("Pior ms", "r"), ("Desv. ms", "r")]

_FONT_SRC = {
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00010 00100 01000 11111",
    "3": "11110 00001 00001 01110 00001 00001 11110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00010 01100",
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11110 10001 10001 10001 10001 10001 11110",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "Q": "01110 10001 10001 10001 10101 10010 01101",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "W": "10001 10001 10001 10101 10101 10101 01010",
    "X": "10001 10001 01010 00100 01010 10001 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "Z": "11111 00001 00010 00100 01000 10000 11111",
    " ": "00000 00000 00000 00000 00000 00000 00000",
    ".": "00000 00000 00000 00000 00000 01100 01100",
    ",": "00000 00000 00000 00000 01100 00100 01000",
    ":": "00000 01100 01100 00000 01100 01100 00000",
    "-": "00000 00000 00000 11111 00000 00000 00000",
    "_": "00000 00000 00000 00000 00000 00000 11111",
    "%": "11000 11001 00010 00100 01000 10011 00011",
    "(": "00010 00100 01000 01000 01000 00100 00010",
    ")": "01000 00100 00010 00010 00010 00100 01000",
    "?": "01110 10001 00001 00010 00100 00000 00100",
    "/": "00001 00001 00010 00100 01000 10000 10000",
    ">": "10000 01000 00100 00010 00100 01000 10000",
    "<": "00001 00010 00100 01000 00100 00010 00001",
}

FONT = {ch: [int(row, 2) for row in src.split()] for ch, src in _FONT_SRC.items()}


def ascii_upper(value):
    """Para a fonte de pontos: sem acentos e em maiúsculas."""
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", str(value)) if not unicodedata.combining(ch))
    return plain.upper()


def encode_png(width, height, rgb):
    """PNG RGB de 8 bits a partir de bytes RGB (sem filtro, para o arquivo ser previsível)."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    stride = width * 3
    raw = b"".join(b"\x00" + rgb[y * stride:(y + 1) * stride] for y in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6))
            + chunk(b"IEND", b""))


class DotBackend:
    """Fonte de pontos 5x7, só biblioteca padrão."""
    name = "dot"
    ellipsis = "..."
    gap = 24
    min_w = 800
    SCALE = {"title": 3}
    GLYPH_H = 7

    def scale(self, style):
        return self.SCALE.get(style, 2)

    def line_h(self, style):
        return 36 if style == "title" else 24

    def measure(self, s, style):
        return len(ascii_upper(s)) * 6 * self.scale(style)

    def new(self, width, height, bg):
        self.width, self.height = width, height
        self.rows = [bytearray(bytes(bg) * width) for _ in range(height)]

    def fill(self, x, y, w, h, color):
        x0, x1 = max(x, 0), min(x + w, self.width)
        if x1 <= x0:
            return
        chunk = bytes(color) * (x1 - x0)
        for yy in range(max(y, 0), min(y + h, self.height)):
            self.rows[yy][x0 * 3:x1 * 3] = chunk

    def text(self, x, y, s, color, style):
        scale = self.scale(style)
        y += (self.line_h(style) - self.GLYPH_H * scale) // 2
        for i, ch in enumerate(ascii_upper(s)):
            glyph = FONT.get(ch, FONT["?"])
            gx = x + i * 6 * scale
            for r, bits in enumerate(glyph):
                for c in range(5):
                    if bits >> (4 - c) & 1:
                        self.fill(gx + c * scale, y + r * scale, scale, scale, color)

    def png(self):
        return encode_png(self.width, self.height, b"".join(bytes(row) for row in self.rows))


class PillowBackend:
    """Fonte de verdade (TrueType) desenhada com o Pillow."""
    name = "pillow"
    ellipsis = "\u2026"
    gap = 26
    min_w = 1100
    STYLES = {"title": (True, 30, 46), "head": (True, 18, 36), "body": (False, 20, 32),
              "bold": (True, 20, 32), "small": (False, 17, 28)}   # (negrito, tamanho, altura da linha)

    def __init__(self, regular, bold):
        from PIL import ImageFont
        self.fonts = {name: ImageFont.truetype(bold if is_bold else regular, size)
                      for name, (is_bold, size, _) in self.STYLES.items()}

    def line_h(self, style):
        return self.STYLES[style][2]

    def measure(self, s, style):
        return int(math.ceil(self.fonts[style].getlength(s)))

    def new(self, width, height, bg):
        from PIL import Image, ImageDraw
        self.width, self.height = width, height
        self.image = Image.new("RGB", (width, height), bg)
        self.draw = ImageDraw.Draw(self.image)

    def fill(self, x, y, w, h, color):
        if w > 0 and h > 0:
            self.draw.rectangle([x, y, x + w - 1, y + h - 1], fill=color)

    def text(self, x, y, s, color, style):
        _, size, line = self.STYLES[style]
        self.draw.text((x, y + (line - size) // 2 - 2), s, fill=color, font=self.fonts[style])

    def png(self):
        return encode_png(self.width, self.height, self.image.tobytes())


def pillow_available():
    try:
        import PIL  # noqa: F401
    except ImportError:
        return False
    return True


def font_candidates():
    """Pares (regular, negrito) em ordem de preferência."""
    data = os.environ.get("MTR_ROUTE_DIR", "/var/lib/mtr-zabbix")
    found = []
    custom = os.environ.get("MTR_FONT")
    if custom:
        found.append((custom, os.environ.get("MTR_FONT_BOLD") or custom))
    found.append((os.path.join(data, "fonts", "regular.ttf"), os.path.join(data, "fonts", "bold.ttf")))
    found.append((os.path.join(FONT_DIR, "selawk.ttf"), os.path.join(FONT_DIR, "selawkb.ttf")))
    return found


def default_backend():
    if pillow_available():
        for regular, bold in font_candidates():
            if not os.path.isfile(regular):
                continue
            try:
                return PillowBackend(regular, bold if os.path.isfile(bold) else regular)
            except (OSError, ValueError, ImportError):
                continue
    return DotBackend()


def clean(value, limit=MAX_CHARS):
    """Texto seguro: uma linha só, sem caracteres de controle, com limite de tamanho."""
    s = "".join(ch if ch.isprintable() else " " for ch in str(value)).strip()
    return s if len(s) <= limit else s[:limit - 3] + "..."


def fit(be, text, max_px, style):
    """Corta o texto com reticências para caber em max_px."""
    if be.measure(text, style) <= max_px:
        return text
    while text and be.measure(text + be.ellipsis, style) > max_px:
        text = text[:-1]
    return text + be.ellipsis


def wrap(value, width=100, limit=3):
    words, lines, current = clean(str(value).replace("\n", " "), 400).split(), [], ""
    for word in words:
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = ""
        current = (current + " " + word).strip()
    lines.append(current)
    return lines[:limit]


def stamp(epoch):
    return time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(epoch)) if epoch else ""


def num(value, spec="%.1f"):
    return "-" if value is None else spec % value


def summary(data):
    """Linhas finais do relatório: (texto, cor, estilo)."""
    dst, start = data["dst"], data["start"]
    out = []
    if start["hop"]:
        out.append(("Perda iniciou no salto %d (%s)" % (start["hop"], clean(start["ip"])), RED, "bold"))
        if start["previous_ip"]:
            out.append(("Depois de %s" % clean(start["previous_ip"]), TEXT, "body"))
    elif dst["reached"]:
        out.append(("Sem perda até o destino", GREEN, "bold"))
    if not dst["reached"]:
        out.append(("Destino não alcançado", RED, "bold"))
    out.append(("Perda no destino %.1f%%   Latência %.1f ms" % (dst["loss"], dst["latency"]), DIM, "small"))
    return out


class Page:
    """Guarda as operações de desenho e a largura necessária; o desenho vem depois, com o tamanho final."""

    def __init__(self, be):
        self.be, self.ops, self.y, self.need = be, [], PAD + 8, 0

    def text(self, x, s, color, style="body"):
        self.ops.append(("text", x, self.y, s, color, style))
        self.need = max(self.need, x + self.be.measure(s, style) + PAD)

    def fill(self, x, w, h, color):  # x=None: a largura toda
        self.ops.append(("fill", x, self.y, w, h, color))

    def advance(self, style):
        self.y += self.be.line_h(style)


def table(page, data, start_hop):
    be = page.be
    rows = []
    for h in data["hops"]:
        mark = ">" if start_hop and h["hop"] == start_hop else ""
        rows.append([mark, str(h["hop"]), clean(h.get("asn", "")) or "-", clean(h["ip"]), clean(h.get("name", "")) or "-",
                     "%.1f" % h["loss"], num(h.get("sent"), "%d"), num(h.get("last")), num(h["latency"]),
                     num(h.get("best")), num(h.get("worst")), num(h.get("stdev"))])
    widths = []
    for i, (title, _) in enumerate(COLUMNS):
        w = max([be.measure(title, "head"), be.measure(">" if i == 0 else "", "bold")]
                + [be.measure(r[i], "bold") for r in rows])   # a coluna da marca ">" tem largura fixa
        widths.append(min(w, DNS_MAX_PX) if title == "DNS" else w)
    xs, x = [], PAD + 10
    for w in widths:
        xs.append(x)
        x += w + be.gap

    def cells(values, style, color):
        for i, (value, (_, align)) in enumerate(zip(values, COLUMNS)):
            value = fit(be, value, widths[i], style)
            left = xs[i] + (widths[i] - be.measure(value, style) if align == "r" else 0)
            page.text(left, value, color, style)

    cells([c[0] for c in COLUMNS], "head", DIM)
    page.advance("head")
    page.fill(PAD // 2, None, 1, RULE)
    page.y += 4
    for n, (h, values) in enumerate(zip(data["hops"], rows)):
        starting = bool(values[0])
        if starting:
            page.fill(PAD // 2, None, be.line_h("body"), START_BG)
        elif n % 2:
            page.fill(PAD // 2, None, be.line_h("body"), STRIPE)
        if h["loss"] <= 0:
            color = TEXT
        elif start_hop and h["hop"] >= start_hop:
            color = LOSS
        else:
            color = NOISE
        if h["loss"] > 0:
            page.fill(PAD // 2, 4, be.line_h("body"), color)   # barrinha à esquerda das linhas com perda
        cells(values, "bold" if starting else "body", color)
        page.advance("body")


def render_report(data, heading, accent, backend=None):
    """Devolve o PNG de uma coleta (o dict que o mtr_route.py gera)."""
    be = backend or default_backend()
    page = Page(be)
    page.text(PAD, clean(heading), accent, "title")
    page.advance("title")
    page.text(PAD, "Destino %s" % clean(data.get("address", "")), TEXT, "bold")
    page.advance("bold")
    if data.get("time"):
        page.text(PAD, stamp(data["time"]), DIM, "small")
        page.advance("small")
    page.y += 10

    if data.get("status") != 1:
        page.text(PAD, "Falha na coleta do MTR", RED, "bold")
        page.advance("bold")
        for line in wrap(data.get("error", "")):
            page.text(PAD, line, TEXT)
            page.advance("body")
    else:
        table(page, data, data["start"]["hop"])
        page.y += 12
        for text, color, style in summary(data):
            page.text(PAD, text, color, style)
            page.advance(style)

    width = max(page.need, be.min_w)
    height = page.y + PAD
    be.new(width, height, BG)
    be.fill(0, 0, width, 8, accent)
    for op in page.ops:
        if op[0] == "fill":
            _, x, y, w, h, color = op
            be.fill(PAD // 2 if x is None else x, y, (width - PAD) if w is None else w, h, color)
        else:
            _, x, y, s, color, style = op
            be.text(x, y, s, color, style)
    return be.png()
