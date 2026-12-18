"""Übersetzen mit einem eigenen Sprachmodell über Ollama – auf diesem Laptop oder auf einem PC im Netzwerk.

Einstellung „llm_server“: eine Zeile pro Server, „Adresse Modell“, der erste erreichbare gewinnt, z. B.
    http://192.168.1.50:11434 translategemma:12b     ← Gemeinde-PC mit RTX 3060
    http://127.0.0.1:11434 translategemma:4b          ← Laptop selbst (langsam, aber ohne Netz)

Glossar: Alle Glossar-Begriffe, die (auch gebeugt) im Text vorkommen, bekommt das Modell als Fachbegriffe
mit. Pflicht sind nur Begriffe, die GENAU so im Text stehen: Fehlt so einer in der Übersetzung, wird sie in
einem zweiten Schritt gezielt korrigiert („Nachbessern“). Was danach immer noch fehlt, meldet die Oberfläche mit ⚠.
"""
import json
import socket
import urllib.error
import urllib.request

from . import einstellungen, glossar

ZEITLIMIT_VERBINDUNG = 2.5   # Sekunden, bis ein Server als „nicht erreichbar“ gilt
ZEITLIMIT_ANTWORT = 600      # Laptop-CPU kann bei langen Liedern Minuten brauchen
NAMEN = {"ro": ("Romanian", "ro"), "de": ("German", "de")}
KONTEXT = 8192
KEEP_ALIVE = -1               # Modell bleibt geladen, bis Ollama beendet wird (kein Nachladen mitten im Gottesdienst)


class LokalFehler(Exception):
    def __init__(self, meldung, status=503):
        super().__init__(meldung)
        self.meldung = meldung
        self.status = status


def server_liste():
    """[(adresse, modell)] aus den Einstellungen."""
    roh = einstellungen.lade().get("llm_server") or ""
    liste = []
    for zeile in str(roh).splitlines():
        teile = zeile.split()
        if len(teile) >= 2 and teile[0].startswith(("http://", "https://")):
            liste.append((teile[0].rstrip("/"), teile[1]))
    return liste


def eingerichtet():
    return bool(server_liste())


def _erreichbar(adresse):
    try:
        with urllib.request.urlopen(adresse + "/api/version", timeout=ZEITLIMIT_VERBINDUNG) as a:
            a.read()
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def fehlendes_modell(adresse, modell):
    """Fürs Speichern der Einstellungen: None, wenn das Modell auf dem Server installiert ist oder der Server
    gerade nicht antwortet (dann lässt sich nichts prüfen) – sonst die Liste der dort installierten Modelle."""
    try:
        with urllib.request.urlopen(adresse + "/api/tags", timeout=ZEITLIMIT_VERBINDUNG) as a:
            namen = [str(m.get("name") or "") for m in json.loads(a.read().decode("utf-8")).get("models", [])]
    except (urllib.error.URLError, OSError, ValueError, AttributeError):
        return None
    if modell in namen or (":" not in modell and modell + ":latest" in namen):
        return None
    return namen


def waehle_server():
    """Erster erreichbarer Server → (adresse, modell). Wirft LokalFehler, wenn keiner antwortet."""
    liste = server_liste()
    if not liste:
        raise LokalFehler("Es ist noch kein Sprachmodell-Server eingetragen (Einstellungen).", 400)
    for adresse, modell in liste:
        if _erreichbar(adresse):
            return adresse, modell
    raise LokalFehler("Kein Sprachmodell-Server erreichbar (" + ", ".join(a for a, _ in liste) + "). "
                      "Läuft der Gemeinde-PC und ist das Netzwerkkabel drin?")


# ------------------------------------------------------------ Anweisungen ans Modell


def _glossar_zeilen(begriffe, quelle, ziel):
    return "\n".join(f"- {e[quelle]} = {e[ziel]}" for e in begriffe)


ANREDE = ("In German, address the congregation with 'ihr/euch' and a single person with 'du' "
          "(church style), never with 'Sie'.\n")


def anweisung(text, quelle, ziel, begriffe, modell):
    qn, qc = NAMEN[quelle]
    zn, zc = NAMEN[ziel]
    glossar_teil = ANREDE if ziel == "de" else ""
    namen = [e for e in begriffe if glossar.ist_name(e)]
    begriffe = [e for e in begriffe if not glossar.ist_name(e)]
    if namen:
        glossar_teil += (
            "These are names of people, churches or places. Do not translate them; keep them exactly as written: "
            + "; ".join(sorted({glossar.vorgabe(e, ziel) for e in namen})) + "\n"
        )
    if begriffe:
        glossar_teil += (
            f"Use exactly these {zn} terms from the church glossary (inflect them to fit the grammar; "
            f"if several are listed, pick the one that fits):\n{_glossar_zeilen(begriffe, quelle, ziel)}\n"
        )
    if "translategemma" in modell:
        # Offizielles Format von TranslateGemma (ein Nutzer-Text, zwei Leerzeilen vor dem Text)
        return (
            f"You are a professional {qn} ({qc}) to {zn} ({zc}) translator. Your goal is to accurately convey "
            f"the meaning and nuances of the original {qn} text while adhering to {zn} grammar, vocabulary, "
            f"and cultural sensitivities.\n"
            + glossar_teil
            + f"Produce only the {zn} translation, without any additional explanations or commentary. "
            f"Please translate the following {qn} text into {zn}:\n\n\n{text}"
        )
    return (
        f"You translate for a Romanian-German Pentecostal church. Translate the following {qn} text into "
        f"natural, correct {zn}. Keep the meaning, the tone and every line break (songs: one line per line). "
        f"Bible quotes: use the wording of the Luther 1912 (German) or Cornilescu (Romanian) Bible.\n"
        + glossar_teil
        + f"Answer with the {zn} translation only, no explanations.\n\n{text}"
    )


def anweisung_nachbessern(original, uebersetzung, fehlend, quelle, ziel):
    qn, _ = NAMEN[quelle]
    zn, _ = NAMEN[ziel]
    return (
        f"Here is a {qn} text and its {zn} translation. Correct the translation so that it uses these "
        f"glossary terms (inflected to fit the sentence). Change nothing else. "
        f"Answer with the corrected {zn} text only.\n"
        f"Glossary:\n{_glossar_zeilen(fehlend, quelle, ziel)}\n\n"
        f"{qn}:\n{original}\n\n{zn}:\n{uebersetzung}"
    )


# ------------------------------------------------------------ Aufruf


def _chat(adresse, modell, inhalt, stueck=None, max_tokens=None):
    """Fragt das Modell. Mit stueck(text) wird die Antwort Stück für Stück weitergereicht."""
    daten = {
        "model": modell,
        "messages": [{"role": "user", "content": inhalt}],
        "stream": True,
        "keep_alive": KEEP_ALIVE,    # Modell im Grafikspeicher lassen (Gottesdienst)
        # Fester Kontext: ein wechselnder würde das Modell jedes Mal neu laden. 8192 reicht für lange Lieder
        # und belegt wenig Grafikspeicher (wichtig, wenn auf dem PC auch OBS oder ProPresenter läuft).
        "options": {"temperature": 0, "num_ctx": KONTEXT},
    }
    if max_tokens:
        daten["options"]["num_predict"] = max_tokens
    req = urllib.request.Request(adresse + "/api/chat", data=json.dumps(daten).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    teile = []
    try:
        with urllib.request.urlopen(req, timeout=ZEITLIMIT_ANTWORT) as antwort:
            for zeile in antwort:
                if not zeile.strip():
                    continue
                d = json.loads(zeile)
                if d.get("error"):
                    raise LokalFehler("Sprachmodell: " + str(d["error"]), 502)
                t = (d.get("message") or {}).get("content", "")
                if t:
                    teile.append(t)
                    if stueck:
                        stueck(t)
                if d.get("done"):
                    break
    except urllib.error.HTTPError as e:
        try:
            grund = json.loads(e.read().decode("utf-8")).get("error", "")
        except (ValueError, OSError):
            grund = ""
        finally:
            e.close()
        if e.code == 404 or "not found" in grund:
            raise LokalFehler(f"Das Modell „{modell}“ ist auf {adresse} nicht installiert "
                              f"(dort einmal „ollama pull {modell}“ ausführen).", 502) from None
        raise LokalFehler(f"Sprachmodell-Server meldet Fehler {e.code}. {grund}".strip(), 502) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise LokalFehler("Die Verbindung zum Sprachmodell ist abgebrochen. Bitte nochmal versuchen.") from None
    except ValueError:
        raise LokalFehler("Das Sprachmodell hat eine unverständliche Antwort geschickt.", 502) from None
    return "".join(teile).strip()


def uebersetze(text, quelle, ziel, stueck=None, melde=None):
    """→ dict(text, begriffe, fehlend, modell, server). melde(ereignis) für Zwischenstände."""
    adresse, modell = waehle_server()
    if melde:
        melde({"modell": modell, "server": adresse})
    begriffe = glossar.begriffe_im_text(text, quelle)   # Vorschläge fürs Modell (auch gebeugt)
    pflicht = glossar.pflicht_begriffe(text, quelle)    # genau so im Text → muss rein
    begriffe += [e for e in pflicht if e not in begriffe]
    ergebnis = _chat(adresse, modell, anweisung(text, quelle, ziel, begriffe, modell), stueck)
    fehlend = glossar.fehlende_begriffe(ergebnis, pflicht, ziel)
    if fehlend:
        if melde:
            melde({"nachbessern": [e[quelle] for e in fehlend]})
        besser = _chat(adresse, modell, anweisung_nachbessern(text, ergebnis, fehlend, quelle, ziel))
        # Nur übernehmen, wenn es wirklich besser ist und nicht ausufert
        if besser and len(besser) < len(ergebnis) * 1.5 + 40:
            neu_fehlend = glossar.fehlende_begriffe(besser, pflicht, ziel)
            if len(neu_fehlend) < len(fehlend):
                ergebnis, fehlend = besser, neu_fehlend
    return {"text": ergebnis, "begriffe": begriffe, "fehlend": fehlend, "modell": modell, "server": adresse}


# ------------------------------------------------------------ Ein Wort im Satz (Maus darüber)

_wort_cache = {}


def wort(wort, satz, quelle, ziel):
    """Bedeutung eines Wortes so, wie es im Satz gemeint ist → dict(uebersetzung, grundform, modell)."""
    schluessel = (wort, satz, quelle, ziel)
    if schluessel in _wort_cache:
        return _wort_cache[schluessel]
    adresse, modell = waehle_server()
    qn, _ = NAMEN[quelle]
    zn, _ = NAMEN[ziel]
    antwort = _chat(adresse, modell, (
        f"Sentence ({qn}): {satz}\nWord: {wort}\n"
        f"Give the {zn} translation of this word as it is used in this sentence, and its {qn} dictionary form.\n"
        f"Answer in exactly this format and nothing else:\n<{zn} translation> | <{qn} dictionary form>"
    ), max_tokens=32)
    zeile = antwort.strip().splitlines()[0] if antwort.strip() else ""
    teile = [t.strip(" \"'*<>") for t in zeile.split("|")]
    ergebnis = {"uebersetzung": teile[0] if teile and teile[0] else None,
                "grundform": teile[1] if len(teile) > 1 and teile[1] and teile[1].lower() != wort.lower() else None,
                "modell": modell}
    if len(_wort_cache) > 2000:
        _wort_cache.clear()
    _wort_cache[schluessel] = ergebnis
    return ergebnis
