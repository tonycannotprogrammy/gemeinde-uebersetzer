"""QR-Codes erzeugen (ohne Zusatzpakete) – für die Anmeldung von Handys per Kamera.

Byte-Modus, Fehlerkorrektur M, Versionen 1–10 (bis 213 Zeichen – reicht für eine Anmelde-Adresse).
Aufbau nach ISO/IEC 18004, angelehnt an den bekannten Referenz-Generator von Project Nayuki.
"""

# Version → (Blöcke, Korrektur-Bytes pro Block) für Stufe M
_BLOECKE_M = {1: (1, 10), 2: (1, 16), 3: (1, 26), 4: (2, 18), 5: (2, 24),
              6: (4, 16), 7: (4, 18), 8: (4, 22), 9: (5, 22), 10: (5, 26)}
_AUSRICHTUNG = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
                7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50]}
_FORMAT_M = 0  # Bits für Stufe M im Formatfeld


def _roh_bytes(v):
    n = (16 * v + 128) * v + 64
    if v >= 2:
        a = v // 7 + 2
        n -= (25 * a - 10) * a - 55
        if v >= 7:
            n -= 36
    return n // 8


def _daten_bytes(v):
    bloecke, ecc = _BLOECKE_M[v]
    return _roh_bytes(v) - bloecke * ecc


# ------------------------------------------------------------ Reed-Solomon über GF(256)

def _mal(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _teiler(grad):
    r = [0] * (grad - 1) + [1]
    wurzel = 1
    for _ in range(grad):
        for j in range(grad):
            r[j] = _mal(r[j], wurzel)
            if j + 1 < grad:
                r[j] ^= r[j + 1]
        wurzel = _mal(wurzel, 0x02)
    return r


def _rest(daten, teiler):
    r = [0] * len(teiler)
    for b in daten:
        faktor = b ^ r.pop(0)
        r.append(0)
        for i, k in enumerate(teiler):
            r[i] ^= _mal(k, faktor)
    return r


# ------------------------------------------------------------ Kodieren

def _codewoerter(daten, v):
    bits = []

    def schreibe(wert, n):
        bits.extend((wert >> i) & 1 for i in range(n - 1, -1, -1))

    schreibe(0b0100, 4)                       # Byte-Modus
    schreibe(len(daten), 8 if v < 10 else 16)
    for b in daten:
        schreibe(b, 8)
    kapazitaet = _daten_bytes(v) * 8
    schreibe(0, min(4, kapazitaet - len(bits)))
    schreibe(0, (-len(bits)) % 8)
    fuell = 0xEC
    while len(bits) < kapazitaet:
        schreibe(fuell, 8)
        fuell ^= 0xEC ^ 0x11
    nutz = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

    bloecke, ecc = _BLOECKE_M[v]
    roh = _roh_bytes(v)
    kurze = bloecke - roh % bloecke
    kurz_laenge = roh // bloecke
    teiler = _teiler(ecc)
    liste, k = [], 0
    for i in range(bloecke):
        n = kurz_laenge - ecc + (0 if i < kurze else 1)
        stueck = nutz[k:k + n]
        k += n
        block = stueck + _rest(stueck, teiler)
        if i < kurze:
            block.insert(kurz_laenge - ecc, None)   # Platzhalter, damit alle Blöcke gleich lang sind
        liste.append(block)
    aus = []
    for i in range(len(liste[0])):
        for j, block in enumerate(liste):
            if block[i] is not None:
                aus.append(block[i])
    return aus


class _Matrix:
    def __init__(self, v):
        self.v = v
        self.n = v * 4 + 17
        self.feld = [[False] * self.n for _ in range(self.n)]
        self.fest = [[False] * self.n for _ in range(self.n)]

    def setze(self, x, y, dunkel):
        self.feld[y][x] = dunkel
        self.fest[y][x] = True

    def muster(self):
        n = self.n
        for i in range(n):
            self.setze(6, i, i % 2 == 0)
            self.setze(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        self.setze(x, y, max(abs(dx), abs(dy)) not in (2, 4))
        pos = _AUSRICHTUNG[self.v]
        letzte = len(pos) - 1
        for i, a in enumerate(pos):
            for j, b in enumerate(pos):
                if (i, j) in ((0, 0), (0, letzte), (letzte, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.setze(a + dx, b + dy, max(abs(dx), abs(dy)) != 1)
        self.format(0)
        if self.v >= 7:
            rest = self.v
            for _ in range(12):
                rest = (rest << 1) ^ ((rest >> 11) * 0x1F25)
            bits = self.v << 12 | rest
            for i in range(18):
                bit = (bits >> i) & 1 == 1
                a, b = n - 11 + i % 3, i // 3
                self.setze(a, b, bit)
                self.setze(b, a, bit)

    def format(self, maske):
        n = self.n
        daten = _FORMAT_M << 3 | maske
        rest = daten
        for _ in range(10):
            rest = (rest << 1) ^ ((rest >> 9) * 0x537)
        bits = (daten << 10 | rest) ^ 0x5412
        b = lambda i: (bits >> i) & 1 == 1  # noqa: E731
        for i in range(6):
            self.setze(8, i, b(i))
        self.setze(8, 7, b(6))
        self.setze(8, 8, b(7))
        self.setze(7, 8, b(8))
        for i in range(9, 15):
            self.setze(14 - i, 8, b(i))
        for i in range(8):
            self.setze(n - 1 - i, 8, b(i))
        for i in range(8, 15):
            self.setze(8, n - 15 + i, b(i))
        self.setze(8, n - 8, True)

    def daten(self, woerter):
        n, i = self.n, 0
        rechts = n - 1
        while rechts >= 1:
            if rechts == 6:
                rechts = 5
            for senk in range(n):
                for j in range(2):
                    x = rechts - j
                    hoch = ((rechts + 1) & 2) == 0
                    y = n - 1 - senk if hoch else senk
                    if not self.fest[y][x] and i < len(woerter) * 8:
                        self.feld[y][x] = (woerter[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            rechts -= 2

    def maskiere(self, m):
        regel = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
                 lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
                 lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
                 lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0][m]
        for y in range(self.n):
            for x in range(self.n):
                if not self.fest[y][x] and regel(x, y):
                    self.feld[y][x] = not self.feld[y][x]

    def strafpunkte(self):
        """Vereinfachte Bewertung (Reihen, Blöcke, Hell/Dunkel-Verhältnis) – jede Maske ist gültig,
        die Bewertung sorgt nur für ein gut lesbares Muster."""
        n, f, p = self.n, self.feld, 0
        for zeilen in (f, list(zip(*f))):
            for z in zeilen:
                lauf = 1
                for i in range(1, n):
                    if z[i] == z[i - 1]:
                        lauf += 1
                        if lauf == 5:
                            p += 3
                        elif lauf > 5:
                            p += 1
                    else:
                        lauf = 1
        for y in range(n - 1):
            for x in range(n - 1):
                if f[y][x] == f[y][x + 1] == f[y + 1][x] == f[y + 1][x + 1]:
                    p += 3
        dunkel = sum(map(sum, f))
        p += abs(dunkel * 20 - n * n * 10) // (n * n) * 10
        return p


def matrix(text):
    """Text → Liste von Zeilen mit True = dunkel."""
    daten = text.encode("utf-8")
    v = next((v for v in range(1, 11) if len(daten) + (2 if v < 10 else 3) <= _daten_bytes(v)), None)
    if v is None:
        raise ValueError("Text zu lang für den QR-Code.")
    woerter = _codewoerter(daten, v)
    beste = None
    for m in range(8):
        q = _Matrix(v)
        q.muster()
        q.daten(woerter)
        q.maskiere(m)
        q.format(m)
        p = q.strafpunkte()
        if beste is None or p < beste[0]:
            beste = (p, q)
    return beste[1].feld


def svg(text, rand=4):
    """QR-Code als SVG (schwarz auf weiß, mit Ruhezone)."""
    m = matrix(text)
    n = len(m) + 2 * rand
    pfad = "".join(f"M{x + rand},{y + rand}h1v1h-1z" for y, z in enumerate(m) for x, d in enumerate(z) if d)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><path d="{pfad}" fill="#000"/></svg>')
