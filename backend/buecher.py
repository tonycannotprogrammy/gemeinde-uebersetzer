"""Die 66 Bücher der Bibel mit deutschen und rumänischen Namen und Abkürzungen.

Der erste Name jeder Liste ist der Anzeigename. Groß-/Kleinschreibung, Punkte,
Leerzeichen und Diakritika spielen beim Suchen keine Rolle.
"""
import unicodedata

# (deutsch, rumänisch) – Reihenfolge wie in den Bibeldateien (Index 0 = Genesis)
BUECHER = [
    (["1. Mose", "1 Mo", "1 Mos", "Genesis", "Gen", "Gn"], ["Geneza", "Gen", "Gn"]),
    (["2. Mose", "2 Mo", "2 Mos", "Exodus", "Ex"], ["Exodul", "Exod", "Ex"]),
    (["3. Mose", "3 Mo", "3 Mos", "Levitikus", "Lev"], ["Leviticul", "Levitic", "Lev"]),
    (["4. Mose", "4 Mo", "4 Mos", "Numeri", "Num"], ["Numeri", "Num", "Nm"]),
    (["5. Mose", "5 Mo", "5 Mos", "Deuteronomium", "Dtn"], ["Deuteronomul", "Deut", "Dt"]),
    (["Josua", "Jos"], ["Iosua", "Ios"]),
    (["Richter", "Ri", "Ric"], ["Judecători", "Judecatori", "Judc"]),
    (["Rut", "Ruth"], ["Rut"]),
    (["1. Samuel", "1 Sam", "1 Sm"], ["1 Samuel", "1 Sam", "1 Sa"]),
    (["2. Samuel", "2 Sam", "2 Sm"], ["2 Samuel", "2 Sam", "2 Sa"]),
    (["1. Könige", "1 Kön", "1 Kö", "1 Kg", "1 Kgs"], ["1 Împăraţi", "1 Regi", "1 Împ"]),
    (["2. Könige", "2 Kön", "2 Kö", "2 Kg", "2 Kgs"], ["2 Împăraţi", "2 Regi", "2 Împ"]),
    (["1. Chronik", "1 Chr", "1 Chron"], ["1 Cronici", "1 Cron", "1 Cr"]),
    (["2. Chronik", "2 Chr", "2 Chron"], ["2 Cronici", "2 Cron", "2 Cr"]),
    (["Esra", "Esr"], ["Ezra", "Ezr"]),
    (["Nehemia", "Neh"], ["Neemia", "Neem", "Ne"]),
    (["Ester", "Esther", "Est"], ["Estera", "Est"]),
    (["Hiob", "Hi", "Ijob"], ["Iov"]),
    (["Psalm", "Psalmen", "Ps", "Psa"], ["Psalmi", "Psalmii", "Psalmul", "Psalm", "Ps"]),
    (["Sprüche", "Spr", "Sprichwörter"], ["Proverbe", "Proverbele", "Prov", "Pr"]),
    (["Prediger", "Pred", "Kohelet", "Koh"], ["Eclesiastul", "Ecclesiastul", "Ecl", "Ec"]),
    (["Hoheslied", "Hohelied", "Hld"], ["Cântarea Cântărilor", "Cântarea", "Cânt", "Cnt"]),
    (["Jesaja", "Jes"], ["Isaia", "Is"]),
    (["Jeremia", "Jer"], ["Ieremia", "Ier"]),
    (["Klagelieder", "Klgl", "Klg"], ["Plângerile lui Ieremia", "Plângerile", "Plângeri", "Plâng", "Plg"]),
    (["Hesekiel", "Hes", "Ezechiel"], ["Ezechiel", "Ezec", "Ez"]),
    (["Daniel", "Dan", "Dn"], ["Daniel", "Dan", "Dn"]),
    (["Hosea", "Hos"], ["Osea", "Os"]),
    (["Joel", "Joe"], ["Ioel", "Ioe"]),
    (["Amos", "Am"], ["Amos", "Am"]),
    (["Obadja", "Obd", "Ob"], ["Obadia", "Obad", "Ob"]),
    (["Jona", "Jon"], ["Iona", "Ion"]),
    (["Micha", "Mi"], ["Mica", "Mic"]),
    (["Nahum", "Nah"], ["Naum", "Na"]),
    (["Habakuk", "Hab"], ["Habacuc", "Hab"]),
    (["Zefanja", "Zephanja", "Zef"], ["Ţefania", "Ţef"]),
    (["Haggai", "Hag"], ["Hagai", "Hag"]),
    (["Sacharja", "Sach"], ["Zaharia", "Zah"]),
    (["Maleachi", "Mal"], ["Maleahi", "Mal"]),
    (["Matthäus", "Matth", "Mt"], ["Matei", "Mat", "Mt"]),
    (["Markus", "Mk", "Mark"], ["Marcu", "Marc", "Mc"]),
    (["Lukas", "Lk", "Luk"], ["Luca", "Lc"]),
    (["Johannes", "Joh"], ["Ioan", "In"]),
    (["Apostelgeschichte", "Apg"], ["Faptele Apostolilor", "Faptele", "Fapte", "Fapt", "Fap"]),
    (["Römer", "Röm"], ["Romani", "Rom"]),
    (["1. Korinther", "1 Kor"], ["1 Corinteni", "1 Cor"]),
    (["2. Korinther", "2 Kor"], ["2 Corinteni", "2 Cor"]),
    (["Galater", "Gal"], ["Galateni", "Gal"]),
    (["Epheser", "Eph"], ["Efeseni", "Ef"]),
    (["Philipper", "Phil"], ["Filipeni", "Filip", "Fil"]),
    (["Kolosser", "Kol"], ["Coloseni", "Col"]),
    (["1. Thessalonicher", "1 Thess", "1 Thes"], ["1 Tesaloniceni", "1 Tes"]),
    (["2. Thessalonicher", "2 Thess", "2 Thes"], ["2 Tesaloniceni", "2 Tes"]),
    (["1. Timotheus", "1 Tim"], ["1 Timotei", "1 Tim"]),
    (["2. Timotheus", "2 Tim"], ["2 Timotei", "2 Tim"]),
    (["Titus", "Tit"], ["Tit"]),
    (["Philemon", "Phlm", "Philem"], ["Filimon", "Filim", "Flm"]),
    (["Hebräer", "Hebr", "Heb"], ["Evrei", "Evr"]),
    (["Jakobus", "Jak"], ["Iacov", "Iac"]),
    (["1. Petrus", "1 Petr", "1 Pt"], ["1 Petru", "1 Pet", "1 Pt"]),
    (["2. Petrus", "2 Petr", "2 Pt"], ["2 Petru", "2 Pet", "2 Pt"]),
    (["1. Johannes", "1 Joh"], ["1 Ioan", "1 In"]),
    (["2. Johannes", "2 Joh"], ["2 Ioan", "2 In"]),
    (["3. Johannes", "3 Joh"], ["3 Ioan", "3 In"]),
    (["Judas", "Jud"], ["Iuda", "Iud"]),
    (["Offenbarung", "Offb", "Offenb", "Apokalypse"], ["Apocalipsa", "Apoc", "Ap"]),
]

PSALMEN, JOEL, MALEACHI = 18, 28, 38


def normalisiere(text):
    """Kleinbuchstaben, ohne Diakritika. ş/ș → s, ţ/ț → t, ß → ss, ă/â → a, î → i."""
    text = text.lower().replace("ß", "ss")
    zerlegt = unicodedata.normalize("NFKD", text)
    return "".join(z for z in zerlegt if not unicodedata.combining(z))


def schluessel(name):
    """Suchschlüssel eines Buchnamens: normalisiert, ohne Punkte und Leerzeichen."""
    return "".join(z for z in normalisiere(name) if z.isalnum())


def _baue_index():
    index = {}  # schluessel -> (buch, {"de", "ro"})
    for nr, (de, ro) in enumerate(BUECHER):
        for sprache, namen in (("de", de), ("ro", ro)):
            for name in namen:
                k = schluessel(name)
                if k in index and index[k][0] != nr:
                    raise ValueError(f"Buchname doppelt vergeben: {name}")
                index.setdefault(k, (nr, set()))[1].add(sprache)
    return index


INDEX = _baue_index()


def name_de(buch):
    return BUECHER[buch][0][0]


def name_ro(buch):
    return BUECHER[buch][1][0]
