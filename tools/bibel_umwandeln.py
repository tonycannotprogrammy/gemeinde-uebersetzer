#!/usr/bin/env python3
"""Wandelt die Bibel-XML-Dateien aus github.com/seven1m/open-bibles in kompakte JSON-Dateien um.

Wird nur EINMAL beim Entwickeln gebraucht. Das Ergebnis (data/bibel/*.json) wird mitgeliefert.

Aufruf:
    python3 tools/bibel_umwandeln.py <ordner-mit-xml-dateien>

Erwartet im Ordner:
    deu-luther1912.osis.xml   (Luther 1912, OSIS)
    ron-rccv.usfx.xml         (Romanian Corrected Cornilescu Version, USFX)

Ausgabe-Format (je Sprache eine Datei):
    {"name": "...", "books": [ [ [vers1, vers2, ...], ...Kapitel ], ...66 Bücher ]}
    Vers n steht an Index n-1. Fehlende Verse sind leere Strings.
"""
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

HIER = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.path.join(HIER, "..", "data", "bibel")


def leerzeichen(text):
    return re.sub(r"\s+", " ", text).strip()


def setze_vers(buch, kap, vers, text):
    while len(buch) < kap:
        buch.append([])
    kapitel = buch[kap - 1]
    while len(kapitel) < vers:
        kapitel.append("")
    kapitel[vers - 1] = leerzeichen(text)


def lies_osis(pfad):
    """Luther 1912: <div type=book><chapter><verse osisID='Gen.1.1'>Text <note>..</note></verse>"""
    ns = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"
    baum = ET.parse(pfad)
    buecher = []
    for div in baum.iter(ns + "div"):
        if div.get("type") != "book":
            continue
        buch = []
        for verse in div.iter(ns + "verse"):
            _, kap, vers = verse.get("osisID").split(".")
            teile = [verse.text or ""]
            for kind in verse:
                inhalt = "".join(kind.itertext()).strip()
                if kind.tag == ns + "note" and inhalt:
                    teile.append(" (" + inhalt + ")")
                else:
                    teile.append(inhalt)
                teile.append(kind.tail or "")
            setze_vers(buch, int(kap), int(vers), "".join(teile))
        buecher.append(buch)
    return buecher


def lies_usfx(pfad):
    """Cornilescu: <book><p><c id=1/> <v id=1/>Text <wj>..</wj> <v id=2/>..."""
    baum = ET.parse(pfad)
    buecher = []
    for book in baum.getroot().iter("book"):
        buch = []
        zustand = {"kap": 0, "vers": 0, "text": []}

        def abschliessen():
            if zustand["kap"] and zustand["vers"]:
                setze_vers(buch, zustand["kap"], zustand["vers"], "".join(zustand["text"]))
            zustand["text"] = []

        def gehe(el, sammeln):
            for kind in el:
                if kind.tag == "c":
                    abschliessen()
                    zustand["kap"] = int(kind.get("id"))
                    zustand["vers"] = 0
                elif kind.tag == "v":
                    abschliessen()
                    zustand["vers"] = int(kind.get("id"))
                elif kind.tag in ("id", "ide", "h") or (kind.tag == "p" and kind.get("sfm") == "mt"):
                    pass  # Kopfdaten, Buchtitel
                else:
                    if kind.text and zustand["vers"]:
                        zustand["text"].append(kind.text)
                    gehe(kind, sammeln)
                if kind.tail and zustand["vers"]:
                    zustand["text"].append(kind.tail)

        gehe(book, True)
        abschliessen()
        buecher.append(buch)
    return buecher


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    quelle = sys.argv[1]
    os.makedirs(ZIEL, exist_ok=True)
    auftraege = [
        ("de", "Luther 1912", lies_osis, "deu-luther1912.osis.xml"),
        ("ro", "Cornilescu (revidiert, RCCV)", lies_usfx, "ron-rccv.usfx.xml"),
    ]
    for code, name, leser, datei in auftraege:
        buecher = leser(os.path.join(quelle, datei))
        if len(buecher) != 66:
            sys.exit(f"{datei}: {len(buecher)} Bücher statt 66")
        anzahl = sum(len(k) for b in buecher for k in b)
        ziel = os.path.join(ZIEL, code + ".json")
        with open(ziel, "w", encoding="utf-8") as f:
            json.dump({"name": name, "books": buecher}, f, ensure_ascii=False, separators=(",", ":"))
        print(f"{code}: {anzahl} Verse -> {os.path.normpath(ziel)} ({os.path.getsize(ziel) // 1024} KB)")


if __name__ == "__main__":
    main()
