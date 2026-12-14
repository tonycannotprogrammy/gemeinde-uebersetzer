"""Bibelstellen verstehen und Kapitel Rumänisch/Deutsch nebeneinander liefern."""
import json
import os
import re

from .buecher import BUECHER, INDEX, JOEL, MALEACHI, PSALMEN, name_de, name_ro, normalisiere, schluessel

DATEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "bibel")


class StellenFehler(ValueError):
    """Eingabe ist keine verständliche Bibelstelle. Die Meldung ist für Nutzer gedacht."""


# ---------------------------------------------------------------- Daten laden

_bibeln = {}


def bibel(sprache):
    if sprache not in _bibeln:
        with open(os.path.join(DATEN, sprache + ".json"), encoding="utf-8") as f:
            _bibeln[sprache] = json.load(f)
    return _bibeln[sprache]


def kapitel_ro(buch, kap):
    return bibel("ro")["books"][buch][kap - 1]


def kapitel_de(buch, kap):
    return bibel("de")["books"][buch][kap - 1]


def anzahl_kapitel(buch):
    return len(bibel("ro")["books"][buch])


# ------------------------------------------------- Stellenangabe verstehen

_STELLE = re.compile(
    r"""^\s*
    (?: (?P<zahl>[1-3]) \.?\s* | (?P<roem>i{1,3}) (?:\.\s*|\s+) )?   # 1. / 2 / II
    (?P<name>[a-z][a-z .]*?)                                          # Buchname
    \s* (?P<kap>\d+)?                                                 # Kapitel
    (?: \s*[,:.\s]\s* (?P<von>\d+)                                    # Vers
        (?: \s*[-–—]\s* (?P<bis>\d+) )? )?                            # bis Vers
    \s*[.]?\s*$""",
    re.VERBOSE,
)


def _abstand(a, b):
    """Tippfehler-Abstand (Damerau-Levenshtein): vertauschte, fehlende, zusätzliche oder falsche Buchstaben."""
    d = [[max(i, j) if not i or not j else 0 for j in range(len(b) + 1)] for i in range(len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            k = a[i - 1] != b[j - 1]
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + k)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
    return d[-1][-1]


def _ohne_nummer(alias):
    return alias.lstrip("0123456789")


def _familie(buecher):
    """Bücher, die sich nur in der Nummer unterscheiden (1/2 Corinteni, 1–5 Mose) → aufsteigend, sonst None."""
    if len(buecher) > 1 and any(len({_ohne_nummer(schluessel(name(b))) for b in buecher}) == 1
                                for name in (name_ro, name_de)):
        return sorted(buecher)
    return None


def kandidaten(name):
    """Buchname → {buch: sprachen} der passenden Bücher (genau, als Anfang, ohne Nummer, mit Tippfehlern)."""
    k = schluessel(name)
    if not k:
        return {}
    if k in INDEX:
        buch, sprachen = INDEX[k]
        return {buch: set(sprachen)}
    mit_nummer = k[:1].isdigit()
    treffer = {}
    for alias, (buch, sprachen) in INDEX.items():
        # „cor“ / „corinteni“ / „kor“ passen auch ohne die Nummer davor
        if alias.startswith(k) or (not mit_nummer and _ohne_nummer(alias).startswith(k)):
            treffer.setdefault(buch, set()).update(sprachen)
    if treffer or len(k) < 4:
        return treffer
    # Tippfehler („corintenii“, „efesenii“, „mattäus“): ähnlichster Name bzw. Namensanfang
    grenze = 1 if len(k) <= 6 else 2
    beste = {}
    for alias, (buch, sprachen) in INDEX.items():
        for a in {alias, _ohne_nummer(alias)} if not mit_nummer else {alias}:
            if len(a) < 4:
                continue
            d = min(_abstand(k, a), _abstand(k, a[:len(k)]) + (1 if len(a) > len(k) else 0))
            if d <= grenze:
                beste.setdefault(d, {}).setdefault(buch, set()).update(sprachen)
    return beste[min(beste)] if beste else {}


def finde_buch(name, alternativen=None):
    """Buchname → (buch, sprachen). Bei „cor“ (1. oder 2. Corinteni?) gilt das erste; die anderen kommen
    in die Liste alternativen (für „Auch: 2 Corinteni 13“)."""
    if not schluessel(name):
        raise StellenFehler("Bitte ein Buch angeben, z. B. „Joh 3,16“ oder „Ioan 3:16“.")
    treffer = kandidaten(name)
    if len(treffer) == 1:
        return next(iter(treffer.items()))
    if not treffer:
        raise StellenFehler(f"Buch „{name.strip()}“ nicht gefunden.")
    familie = _familie(treffer)
    if familie:
        if alternativen is not None:
            alternativen.extend(familie[1:])
        return familie[0], treffer[familie[0]]
    namen = ", ".join(f"{name_de(b)} ({name_ro(b)})" for b in sorted(treffer)[:5])
    raise StellenFehler(f"„{name.strip()}“ ist nicht eindeutig: {namen}. Bitte genauer schreiben.")


def zerlege(eingabe):
    """Text wie „Joh 3,16-18“ → dict(buch, kap, von, bis, sprachen). Wirft StellenFehler."""
    text = normalisiere(eingabe or "")
    m = _STELLE.match(text)
    if not m:
        raise StellenFehler("Stelle nicht verstanden. Beispiele: „Joh 3,16“, „Ps 23“, „1 Corinteni 13:4-7“.")
    zahl = m.group("zahl") or (str(len(m.group("roem"))) if m.group("roem") else "")
    alternativen = []
    buch, sprachen = finde_buch(zahl + m.group("name"), alternativen)
    kap = int(m.group("kap") or 1)
    von = int(m.group("von")) if m.group("von") else None
    bis = int(m.group("bis")) if m.group("bis") else von
    if von and bis < von:
        von, bis = bis, von
    return {"buch": buch, "kap": kap, "von": von, "bis": bis, "sprachen": sprachen, "alternativen": alternativen}


# ------------------------------------- Unterschiedliche Verszählung (RO ↔ DE)
#
# Luther 1912 zählt Psalm-Überschriften als eigene Verse, Cornilescu nicht.
# Joel und Maleachi sind anders in Kapitel aufgeteilt. Alles andere wird
# einfach nach Versnummer nebeneinander gestellt.


def _psalm_versatz(kap):
    return len(kapitel_de(PSALMEN, kap)) - len(kapitel_ro(PSALMEN, kap))


def ro_zu_de(buch, kap, vers):
    """RO-Zählung → (DE-Kapitel, [DE-Verse])."""
    if buch == PSALMEN:
        v = _psalm_versatz(kap)
        return kap, (list(range(1, vers + v + 1)) if vers == 1 else [vers + v])
    if buch == JOEL and kap == 2 and vers >= 28:
        return 3, [vers - 27]
    if buch == JOEL and kap == 3:
        return 4, [vers]
    if buch == MALEACHI and kap == 4:
        return 3, [vers + 18]
    return kap, [vers]


def de_zu_ro(buch, kap, vers):
    """DE-Zählung → (RO-Kapitel, RO-Vers)."""
    if buch == PSALMEN and 1 <= kap <= 150:
        return kap, max(1, vers - _psalm_versatz(kap))
    if buch == JOEL and kap == 3:
        return 2, vers + 27
    if buch == JOEL and kap == 4:
        return 3, vers
    if buch == MALEACHI and kap == 3 and vers >= 19:
        return 4, vers - 18
    return kap, vers


def _sonderfall(buch, kap):
    return buch == PSALMEN or (buch == JOEL and kap in (2, 3)) or (buch == MALEACHI and kap in (3, 4))


def _anzahl_verse_de(buch, kap):
    kapitel = bibel("de")["books"][buch]
    return len(kapitel[kap - 1]) if 1 <= kap <= len(kapitel) else 0


def _passt(buch, kap, von, bis, sprache):
    """Liegt die Stelle in der Zählung dieser Sprache im gültigen Bereich?"""
    if sprache == "ro":
        if not 1 <= kap <= anzahl_kapitel(buch):
            return False
        return von is None or bis <= len(kapitel_ro(buch, kap))
    n = _anzahl_verse_de(buch, kap)
    return n > 0 and (von is None or bis <= n)


# --------------------------------------------------------- Kapitel liefern


def nachschlagen(eingabe=None, buch=None, kap=None):
    """Liefert ein Kapitel RO/DE nebeneinander als dict für das Frontend.

    Entweder Text-Eingabe („Joh 3,16“) oder direkt buch (0–65) + kap (RO-Zählung).
    """
    alternativen, deutsch = [], False
    if eingabe is not None:
        st = zerlege(eingabe)
        alternativen, deutsch = st["alternativen"], st["sprachen"] == {"de"}
        buch, kap, von, bis = st["buch"], st["kap"], st["von"], st["bis"]
        # Welche Zählung ist gemeint? Deutscher Buchname → deutsche Zählung,
        # sonst rumänische. Passt die Stelle dort nicht, die andere versuchen.
        reihenfolge = ["de", "ro"] if st["sprachen"] == {"de"} else ["ro", "de"]
        sprache = next((s for s in reihenfolge if _passt(buch, kap, von, bis, s)), None)
        if sprache is None:
            n = anzahl_kapitel(buch)
            if kap > n and kap > len(bibel("de")["books"][buch]):
                raise StellenFehler(f"{name_de(buch)} hat nur {n} Kapitel.")
            sprache = reihenfolge[0]  # Vers zu groß: Kapitel trotzdem zeigen
        if sprache == "de" and _sonderfall(buch, kap) or (buch == JOEL and kap == 4):
            k1, v1 = de_zu_ro(buch, kap, von or 1)
            if von is not None:
                _, v2 = de_zu_ro(buch, kap, bis)
                von, bis = v1, v2
            kap = k1
        kap = min(kap, anzahl_kapitel(buch))
    else:
        von = bis = None
        if not (0 <= buch < len(BUECHER)) or not (1 <= kap <= anzahl_kapitel(buch)):
            raise StellenFehler("Dieses Kapitel gibt es nicht.")

    ro = kapitel_ro(buch, kap)
    zeilen = []
    de_kapitel_gesehen = set()
    for nr, text in enumerate(ro, start=1):
        dk, dverse = ro_zu_de(buch, kap, nr)
        de_kapitel_gesehen.add(dk)
        de_texte = []
        de = kapitel_de(buch, dk) if _anzahl_verse_de(buch, dk) else []
        for dv in dverse:
            if dv <= len(de):
                de_texte.append(de[dv - 1])
        if dverse and dverse[0] <= len(de):
            nummer = str(dverse[0]) if len(dverse) == 1 else f"{dverse[0]}–{dverse[-1]}"
            if dk != kap:
                nummer = f"{dk},{nummer}"
        else:
            nummer = ""
        zeilen.append({"ro_nr": nr, "ro": text, "de_nr": nummer, "de": " ".join(de_texte)})

    # Deutsche Verse, die in der RO-Zählung fehlen, hinten anhängen
    if not _sonderfall(buch, kap):
        de = kapitel_de(buch, kap) if _anzahl_verse_de(buch, kap) else []
        for nr in range(len(ro) + 1, len(de) + 1):
            zeilen.append({"ro_nr": None, "ro": "", "de_nr": str(nr), "de": de[nr - 1]})

    abweichend = any(z["de_nr"] != str(z["ro_nr"]) for z in zeilen)
    if von is not None and von > len(ro):
        hinweis = f"Vers {von} gibt es in diesem Kapitel nicht – ganzes Kapitel wird gezeigt."
        von = bis = None
    elif abweichend:
        hinweis = "Die Verszählung von Luther und Cornilescu weicht in diesem Kapitel ab."
    else:
        hinweis = None

    return {
        "buch": buch,
        "kapitel": kap,
        "anzahl_kapitel": anzahl_kapitel(buch),
        "titel_de": f"{name_de(buch)} {sorted(de_kapitel_gesehen)[0]}",
        "titel_ro": f"{name_ro(buch)} {kap}",
        "von": von,
        "bis": min(bis, len(ro)) if bis else None,
        "zeilen": zeilen,
        "hinweis": hinweis,
        "uebersetzung_de": bibel("de")["name"],
        "uebersetzung_ro": bibel("ro")["name"],
        # „cor 13“ → 1 Corinteni 13; hier die anderen Möglichkeiten (2 Corinteni 13) zum Anklicken
        "alternativen": [(f"{name_de(b)} {kap}" + (f",{von}" if von else "") if deutsch
                          else f"{name_ro(b)} {kap}" + (f":{von}" if von else ""))
                         + (f"-{bis}" if bis and bis != von else "")
                         for b in alternativen if kap <= anzahl_kapitel(b)],
    }


def buecherliste():
    return [{"de": name_de(i), "ro": name_ro(i), "kapitel": anzahl_kapitel(i)} for i in range(len(BUECHER))]
