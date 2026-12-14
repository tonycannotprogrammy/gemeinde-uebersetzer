"""Bibelverse über ihren Wortlaut finden – auch ungenau, mit Tippfehlern und anderen Wortformen.

Beispiele:  „atat de mult a iubit dumnezeu lumea“  →  Ioan 3:16
            „denn also hat gott die welt geliebt“   →  Joh 3,16

Funktioniert ohne Internet. Der Suchindex wird einmal beim Start im Hintergrund gebaut
(ein paar Sekunden) und liegt dann im Arbeitsspeicher.

Bewertung je Vers: Summe über die Suchwörter, Gewicht = Seltenheit des Wortes (IDF),
abgeschwächt bei ungenauen Treffern (gleicher Wortstamm, Tippfehler). Dazu ein Bonus,
wenn Wörter in derselben Reihenfolge direkt hintereinander stehen.
"""
import math
import re
import threading

from . import bibel
from .buecher import name_de, name_ro, normalisiere

_WORT = re.compile(r"[a-z0-9]+")
_sperre = threading.Lock()
_index = {}  # sprache -> _Index


class _Index:
    def __init__(self, sprache):
        self.sprache = sprache
        self.verse = []      # [(buch, kap, vers, [wörter])]
        self.posting = {}    # wort -> [vers-nr]
        daten = bibel.bibel(sprache)["books"]
        for b, kapitel in enumerate(daten):
            for k, verse in enumerate(kapitel, start=1):
                for v, text in enumerate(verse, start=1):
                    woerter = woerter_von(text)
                    nr = len(self.verse)
                    self.verse.append((b, k, v, woerter))
                    for w in set(woerter):
                        self.posting.setdefault(w, []).append(nr)
        n = len(self.verse)
        self.idf = {w: math.log(1 + n / len(p)) for w, p in self.posting.items()}
        # Für ungenaue Suche: Wörter nach Länge und nach den ersten 3 Buchstaben
        self.nach_anfang = {}
        for w in self.posting:
            self.nach_anfang.setdefault(w[:3], []).append(w)
        self.nach_laenge = {}
        for w in self.posting:
            self.nach_laenge.setdefault(len(w), []).append(w)


def woerter_von(text):
    return _WORT.findall(normalisiere(text))


def _stamm(w):
    """Grober Wortstamm: genug Buchstaben, damit „lumea/lume/lumii“ oder „geliebt/geliebet“ passen."""
    return w if len(w) <= 4 else w[: max(4, len(w) - 3)]


def _abstand_hoechstens(a, b, grenze):
    """Levenshtein-Abstand, falls ≤ grenze, sonst grenze+1 (früh abbrechen)."""
    if abs(len(a) - len(b)) > grenze:
        return grenze + 1
    vorher = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        jetzt = [i]
        kleinster = i
        for j, cb in enumerate(b, start=1):
            wert = min(vorher[j] + 1, jetzt[j - 1] + 1, vorher[j - 1] + (ca != cb))
            jetzt.append(wert)
            kleinster = min(kleinster, wert)
        if kleinster > grenze:
            return grenze + 1
        vorher = jetzt
    return vorher[-1]


def _varianten(idx, wort):
    """Wort → {wort_im_index: faktor}. 1.0 = genau, 0.8 = gleicher Stamm, 0.6 = Tippfehler."""
    ergebnis = {}
    if wort in idx.posting:
        ergebnis[wort] = 1.0
    if len(wort) >= 4:
        stamm = _stamm(wort)
        for w in idx.nach_anfang.get(wort[:3], ()):
            if w != wort and _stamm(w) == stamm or (len(w) > len(stamm) and w.startswith(stamm) and len(w) - len(wort) <= 3):
                ergebnis.setdefault(w, 0.8)
    if len(wort) >= 5:
        grenze = 1 if len(wort) < 8 else 2
        for laenge in range(len(wort) - grenze, len(wort) + grenze + 1):
            for w in idx.nach_laenge.get(laenge, ()):
                if w not in ergebnis and w[0] == wort[0] and _abstand_hoechstens(wort, w, grenze) <= grenze:
                    ergebnis[w] = 0.6
    return ergebnis


def _hole_index(sprache):
    with _sperre:
        if sprache not in _index:
            _index[sprache] = _Index(sprache)
        return _index[sprache]


def wortschatz(sprache):
    """Alle (normalisierten) Wörter einer Bibel – für die Spracherkennung."""
    return _hole_index(sprache).posting


def vorbereiten():
    """Im Hintergrund aufrufen, damit die erste Suche nicht wartet."""
    for s in ("ro", "de"):
        _hole_index(s)


def _suche_in(idx, woerter):
    if not woerter:
        return [], 0.0
    gewicht_gesamt = 0.0
    punkte = {}      # vers-nr -> summe
    treffer_w = {}   # vers-nr -> {pos im suchtext}
    for pos, wort in enumerate(woerter):
        varianten = _varianten(idx, wort)
        gewicht = max((idx.idf[w] for w in varianten), default=math.log(1 + len(idx.verse)))
        gewicht_gesamt += gewicht
        beste = {}
        for w, faktor in varianten.items():
            wert = idx.idf[w] * faktor
            for nr in idx.posting[w]:
                if wert > beste.get(nr, 0):
                    beste[nr] = wert
        for nr, wert in beste.items():
            punkte[nr] = punkte.get(nr, 0) + wert
            treffer_w.setdefault(nr, set()).add(pos)
    # Nur die besten Kandidaten genauer anschauen (Reihenfolge-Bonus)
    kandidaten = sorted(punkte, key=punkte.get, reverse=True)[:60]
    ergebnis = []
    for nr in kandidaten:
        verswoerter = idx.verse[nr][3]
        stamm_pos = {}
        for i, w in enumerate(verswoerter):
            stamm_pos.setdefault(_stamm(w), []).append(i)
        folge = 0
        for a, b in zip(woerter, woerter[1:]):
            pa = stamm_pos.get(_stamm(a), ())
            pb = set(stamm_pos.get(_stamm(b), ()))
            if any(p + 1 in pb for p in pa):
                folge += 1
        anteil = punkte[nr] / gewicht_gesamt
        bonus = 0.25 * folge / max(1, len(woerter) - 1)
        # Lange Verse leicht abwerten, damit kurze genaue Treffer gewinnen
        laenge = 1 - min(0.15, max(0, len(verswoerter) - 3 * len(woerter)) / 200)
        ergebnis.append((min(1.0, (anteil + bonus) * laenge), nr, len(treffer_w[nr])))
    return ergebnis, gewicht_gesamt


def _ausgabe(sprache, nr, sicherheit):
    idx = _hole_index(sprache)
    b, k, v, _ = idx.verse[nr]
    if sprache == "ro":
        ro_kap, ro_vers = k, v
    else:
        ro_kap, ro_vers = bibel.de_zu_ro(b, k, v)
    de_kap, de_verse = bibel.ro_zu_de(b, ro_kap, ro_vers)
    try:
        de_text = " ".join(bibel.kapitel_de(b, de_kap)[x - 1] for x in de_verse)
    except IndexError:
        de_text = ""
    try:
        ro_text = bibel.kapitel_ro(b, ro_kap)[ro_vers - 1]
    except IndexError:
        ro_text = ""
    if sprache == "de":
        de_kap, de_verse = k, [v]
        de_text = bibel.kapitel_de(b, k)[v - 1]
    de_nr = str(de_verse[0]) if len(de_verse) == 1 else f"{de_verse[0]}–{de_verse[-1]}"
    return {
        "buch": b,
        "kapitel": ro_kap,          # RO-Zählung (zum Öffnen im Bibelfenster)
        "vers": ro_vers,
        "stelle_ro": f"{name_ro(b)} {ro_kap}:{ro_vers}",
        "stelle_de": f"{name_de(b)} {de_kap},{de_nr}",
        "ro": ro_text,
        "de": de_text,
        "gefunden_in": sprache,
        "sicherheit": round(sicherheit, 2),
    }


def suche(text, anzahl=8, sprache=None):
    """Freitext → passende Verse, bester zuerst. sprache=None durchsucht RO und DE."""
    woerter = woerter_von(text or "")[:40]
    if not woerter:
        return []
    alle = []
    for s in ([sprache] if sprache else ["ro", "de"]):
        ergebnis, _ = _suche_in(_hole_index(s), woerter)
        alle += [(wert, s, nr, n) for wert, nr, n in ergebnis]
    alle.sort(key=lambda x: x[0], reverse=True)
    gesehen, aus = set(), []
    for wert, s, nr, n in alle:
        if len(woerter) >= 2 and n < 2:
            continue
        a = _ausgabe(s, nr, wert)
        schluessel_ = (a["buch"], a["kapitel"], a["vers"])
        if schluessel_ in gesehen:
            continue
        gesehen.add(schluessel_)
        aus.append(a)
        if len(aus) >= anzahl:
            break
    return aus


# Zitate in einem längeren Text erkennen (Predigtnotizen, Ankündigungen …)
_SATZENDE = re.compile(r"(?<=[.!?;:])\s+|\n+")
MIN_WOERTER = 5
SCHWELLE = 0.62


def erkenne_zitate(text, hoechstens=5):
    """Sucht in jedem Satz/jeder Zeile nach einem Bibelzitat. Gibt nur sichere Treffer zurück.

    Kurze Stücke (Liedzeilen, Zeilenumbrüche mitten im Vers) werden mit dem nächsten Stück
    zusammengefasst; dann zählt der bessere Treffer von „zusammen“ und „nur das lange Stück“.
    """
    stuecke = [s.strip() for s in _SATZENDE.split(text or "") if s and s.strip()]
    kandidaten, puffer = [], ""
    for s in stuecke:
        if len(woerter_von(s)) >= MIN_WOERTER:
            kandidaten.append([s] + ([puffer + " " + s] if puffer else []))
            puffer = ""
        else:
            puffer = (puffer + " " + s).strip()
            if len(woerter_von(puffer)) >= MIN_WOERTER * 2:
                kandidaten.append([puffer])
                puffer = ""
    if puffer and len(woerter_von(puffer)) >= MIN_WOERTER:
        kandidaten.append([puffer])
    gefunden, gesehen = [], set()
    for varianten in kandidaten[:60]:
        bester, ausschnitt = None, ""
        for v in varianten:
            treffer = suche(v, anzahl=1)
            if treffer and (bester is None or treffer[0]["sicherheit"] > bester["sicherheit"]):
                bester, ausschnitt = treffer[0], v
        if not bester or bester["sicherheit"] < SCHWELLE:
            continue
        k = (bester["buch"], bester["kapitel"], bester["vers"])
        if k in gesehen:
            continue
        gesehen.add(k)
        bester["ausschnitt"] = ausschnitt[:160]
        gefunden.append(bester)
        if len(gefunden) >= hoechstens:
            break
    return gefunden
