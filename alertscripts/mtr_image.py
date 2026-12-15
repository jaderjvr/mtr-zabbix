"""Desenha o relatório do MTR como imagem PNG, só com a biblioteca padrão do Python.

A fonte é de pontos (5x7) e só tem maiúsculas, números e pontuação; por isso a imagem
sai sem acentos. Caracteres desconhecidos viram "?".
"""
import struct
import time
import zlib

SCALE = 3
ADVANCE = 6 * SCALE     # largura de uma letra, com espaço
LINE = 10 * SCALE       # altura de uma linha
PAD = 18
MAX_CHARS = 72          # linhas maiores são cortadas com "..."

BG = (24, 26, 31)
TEXT = (222, 224, 228)
DIM = (128, 132, 140)
GREEN = (87, 201, 120)
RED = (240, 84, 84)
LOSS = (240, 84, 84)        # perda que persiste até o destino
NOISE = (240, 190, 70)      # perda isolada no meio do caminho
START_BG = (66, 30, 34)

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


class Canvas:
    def __init__(self, width, height, color):
        self.width, self.height = width, height
        self.rows = [bytearray(bytes(color) * width) for _ in range(height)]

    def fill(self, x, y, w, h, color):
        x0, x1 = max(x, 0), min(x + w, self.width)
        if x1 <= x0:
            return
        chunk = bytes(color) * (x1 - x0)
        for yy in range(max(y, 0), min(y + h, self.height)):
            self.rows[yy][x0 * 3:x1 * 3] = chunk

    def text(self, x, y, s, color):
        for i, ch in enumerate(s):
            glyph = FONT.get(ch.upper(), FONT["?"])
            gx = x + i * ADVANCE
            for r, bits in enumerate(glyph):
                for c in range(5):
                    if bits >> (4 - c) & 1:
                        self.fill(gx + c * SCALE, y + r * SCALE, SCALE, SCALE, color)

    def png(self):
        def chunk(kind, body):
            return (struct.pack(">I", len(body)) + kind + body
                    + struct.pack(">I", zlib.crc32(kind + body)))
        raw = b"".join(b"\x00" + bytes(row) for row in self.rows)
        return (b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 6))
                + chunk(b"IEND", b""))


def clean(value, limit=MAX_CHARS):
    """Texto seguro para a fonte: uma linha só, sem controle, com limite de tamanho."""
    s = "".join(ch if ch.isprintable() else " " for ch in str(value)).strip()
    return s if len(s) <= limit else s[:limit - 3] + "..."


def wrap(value, width=MAX_CHARS, limit=3):
    words, lines, current = clean(str(value).replace("\n", " ")).split(), [], ""
    for word in words:
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = ""
        current = (current + " " + word).strip()
    lines.append(current)
    return lines[:limit]


def stamp(epoch):
    return time.strftime("%d/%m/%Y %H:%M:%S", time.localtime(epoch)) if epoch else ""


def summary(data):
    """Linhas finais do relatório: (texto, cor)."""
    dst, start = data["dst"], data["start"]
    out = []
    if start["hop"]:
        out.append(("PERDA INICIOU NO SALTO %d (%s)" % (start["hop"], clean(start["ip"])), RED))
        if start["previous_ip"]:
            out.append(("DEPOIS DE %s" % clean(start["previous_ip"]), TEXT))
    elif dst["reached"]:
        out.append(("SEM PERDA ATE O DESTINO", GREEN))
    if not dst["reached"]:
        out.append(("DESTINO NAO ALCANCADO", RED))
    out.append(("PERDA NO DESTINO %.1f%%  LATENCIA %.1f MS" % (dst["loss"], dst["latency"]), DIM))
    return out


def render_report(data, heading, accent):
    """Devolve o PNG de uma coleta (o dict que o mtr_route.py gera)."""
    title = [(heading, accent)]
    title.append(("DESTINO %s" % clean(data.get("address", "")), TEXT))
    if data.get("time"):
        title.append((stamp(data["time"]), DIM))

    if data.get("status") != 1:
        body = [("FALHA NA COLETA DO MTR", RED)] + [(line, TEXT) for line in wrap(data.get("error", ""))]
        table, foot = [], []
    else:
        hops = data["hops"]
        start_hop = data["start"]["hop"]
        ip_w = max([len(clean(h["ip"])) for h in hops] + [15])
        asn_w = max([len(clean(h.get("asn", ""))) for h in hops] + [6])
        body = []
        head = "  %5s  %-*s  %-*s  %6s  %8s" % ("SALTO", ip_w, "IP", asn_w, "ASN", "PERDA%", "MEDIA MS")
        table = [(head, DIM, False)]
        for h in hops:
            if h["loss"] <= 0:
                color = TEXT
            elif start_hop and h["hop"] >= start_hop:
                color = LOSS
            else:
                color = NOISE
            mark = ">" if h["hop"] == start_hop and start_hop else " "
            row = "%s %5d  %-*s  %-*s  %6.1f  %8.1f" % (
                mark, h["hop"], ip_w, clean(h["ip"]), asn_w, clean(h.get("asn", "")) or "-", h["loss"], h["latency"])
            table.append((row, color, mark == ">"))
            if h.get("name"):  # nome DNS numa segunda linha, para a imagem não ficar larga demais
                table.append((" " * 9 + clean(h["name"], 56), DIM, mark == ">"))
        foot = summary(data)

    lines = len(title) + len(body) + len(table) + len(foot) + (2 if table else 1)
    longest = max(len(s) for s, *_ in title + body + table + foot)
    width = max(longest, 46) * ADVANCE + 2 * PAD
    height = lines * LINE + 2 * PAD + 10
    canvas = Canvas(width, height, BG)
    canvas.fill(0, 0, width, 8, accent)

    y = PAD + 10
    for text, color in title:
        canvas.text(PAD, y, text, color)
        y += LINE
    y += LINE // 2
    for text, color in body:
        canvas.text(PAD, y, text, color)
        y += LINE
    for text, color, highlight in table:
        if highlight:
            canvas.fill(PAD // 2, y - 4, width - PAD, LINE - 2, START_BG)
        canvas.text(PAD, y, text, color)
        y += LINE
    if foot:
        y += LINE // 2
        for text, color in foot:
            canvas.text(PAD, y, text, color)
            y += LINE
    return canvas.png()
