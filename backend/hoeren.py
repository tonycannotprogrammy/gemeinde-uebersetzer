"""Spracherkennung (Live-Dolmetschen): Audio-Stücke an einen whisper.cpp-Server schicken.

Einstellung „whisper_server“: eine Adresse pro Zeile, die erste erreichbare gewinnt, z. B.
    http://192.168.1.50:8080        ← Gemeinde-PC
Auf dem Rechner läuft:  whisper-server -m ggml-large-v3-turbo.bin --host 0.0.0.0 --port 8080

Schnittstelle (whisper.cpp examples/server): POST /inference, multipart/form-data mit
„file“ (WAV, 16 kHz, mono, 16 bit) und Optionen; Antwort {"text": "..."}.
Die Oberfläche schneidet das Mikrofon an Sprechpausen in Stücke und schickt sie einzeln.
"""
import json
import re
import socket
import urllib.error
import urllib.request
import uuid

from . import einstellungen, glossar, uebersetzen
from .buecher import normalisiere

ZEITLIMIT_VERBINDUNG = 2.5
ZEITLIMIT = 60
MAX_AUDIO = 4 * 1024 * 1024   # ~2 Minuten bei 16 kHz/16 bit – reicht für ein Stück reichlich

# Whisper „hört“ in Stille oder Musik gern Sätze, die nie gesagt wurden (aus Untertiteln gelernt).
PHANTOM = re.compile(
    r"(mulțumesc|multumesc) pentru (vizionare|atenție)|abon(ează|eaza)-te|subtitr|"
    r"untertitel|vielen dank (fürs|für's) zuschauen|amara\.org|copyright|www\.|"
    r"^\W*(\[|\()?(musik|muzică|muzica|music|applaus|aplauze)(\]|\))?\W*$", re.I)


class HoerFehler(Exception):
    def __init__(self, meldung, status=503):
        super().__init__(meldung)
        self.meldung = meldung
        self.status = status


def server_liste():
    roh = einstellungen.lade().get("whisper_server") or ""
    return [z.split()[0].rstrip("/") for z in str(roh).splitlines()
            if z.strip().startswith(("http://", "https://"))]


def eingerichtet():
    return bool(server_liste())


def _erreichbar(adresse):
    try:
        with urllib.request.urlopen(adresse + "/", timeout=ZEITLIMIT_VERBINDUNG) as a:
            a.read(64)
        return True
    except urllib.error.HTTPError as e:   # antwortet überhaupt → läuft
        e.close()
        return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


def waehle_server():
    liste = server_liste()
    if not liste:
        raise HoerFehler("Es ist noch kein Spracherkennungs-Server eingetragen (⚙ Einstellungen).", 400)
    for adresse in liste:
        if _erreichbar(adresse):
            return adresse
    raise HoerFehler("Spracherkennung nicht erreichbar (" + ", ".join(liste) + "). "
                     "Läuft „whisper-server“ auf dem Rechner?")


def _hinweis_woerter(sprache):
    """Namen aus dem Glossar (Personen, Gemeinden, Orte) als Hörhilfe – Whisper schreibt sie dann richtig.

    Bewusst NUR Namen: Allgemeine Wörter wie „Dumnezeu“ kennt Whisper ohnehin. Und eine lange Wortliste
    als Hinweis plappert Whisper in leisen Momenten gern nach („Sfânta Treime, Mântuitorul …“).
    """
    if sprache not in ("ro", "de"):
        sprache = "ro"
    text = ""
    for e in glossar.namen():
        w = glossar.erste_variante(e[sprache])
        if len(text) + len(w) > 220:
            break
        text += w + ", "
    return text.rstrip(", ")


def _woerter(text):
    return [(m.start(), m.end(), normalisiere(m.group())) for m in re.finditer(r"\w+", text)]


def ohne_echo(text, hinweis):
    """Entfernt Stellen, an denen Whisper die Hinweis-Liste nachplappert: mindestens zwei Einträge der
    Liste direkt hintereinander, in derselben Reihenfolge wie in der Liste (das letzte Wort darf abgeschnitten sein)."""
    if not hinweis or not text:
        return text
    liste = [[w for _, _, w in _woerter(t)] for t in hinweis.split(",")]
    liste = [t for t in liste if t]
    woerter = _woerter(text)

    def passt(i, eintrag):
        if i + len(eintrag) > len(woerter):
            return False
        for k, w in enumerate(eintrag):
            t = woerter[i + k][2]
            abgeschnitten = k == len(eintrag) - 1 and len(t) >= 4 and w.startswith(t)
            if t != w and not abgeschnitten:
                return False
        return True

    weg = []  # (von, bis) im Originaltext
    i = 0
    while i < len(woerter):
        lauf, j, zuletzt = 0, i, -1
        while j < len(woerter):
            treffer = next((n for n in range(zuletzt + 1, min(zuletzt + 3, len(liste))) if passt(j, liste[n])), None)
            if treffer is None and lauf == 0:
                treffer = next((n for n, t in enumerate(liste) if passt(j, t)), None)
            if treffer is None:
                break
            j += len(liste[treffer])
            zuletzt = treffer
            lauf += 1
        if lauf >= 2:
            weg.append((woerter[i][0], woerter[j - 1][1]))
            i = j
        else:
            i += 1
    for von, bis in reversed(weg):
        text = text[:von] + text[bis:]
    text = re.sub(r"^[\s,.;:!?…-]+", "", text)
    return " ".join(re.sub(r"\s+([,.;:!?])", r"\1", re.sub(r"([,;])(\s*[,;])+", r"\1", text)).split())


def _multipart(felder, wav):
    grenze = uuid.uuid4().hex
    teile = []
    for name, wert in felder.items():
        teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{wert}\r\n'.encode("utf-8"))
    teile.append(f'--{grenze}\r\nContent-Disposition: form-data; name="file"; filename="stueck.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n'.encode() + wav + b"\r\n")
    teile.append(f"--{grenze}--\r\n".encode())
    return b"".join(teile), f"multipart/form-data; boundary={grenze}"


def erkenne(wav, sprache="auto"):
    """WAV-Bytes → {"text", "sprache"} (sprache "ro"/"de"/None). Leerer Text = nichts Verwertbares gehört."""
    if not wav or len(wav) < 44 or wav[:4] != b"RIFF" or wav[8:12] != b"WAVE":
        raise HoerFehler("Das ist keine WAV-Aufnahme.", 400)
    if len(wav) > MAX_AUDIO:
        raise HoerFehler("Das Audio-Stück ist zu lang.", 400)
    sprache = sprache if sprache in ("ro", "de") else "auto"
    adresse = waehle_server()
    felder = {"response_format": "json", "temperature": "0.0", "no_timestamps": "true", "language": sprache}
    hinweis = _hinweis_woerter(sprache)
    if hinweis:
        felder["prompt"] = hinweis
    body, art = _multipart(felder, wav)
    req = urllib.request.Request(adresse + "/inference", data=body, headers={"Content-Type": art})
    try:
        with urllib.request.urlopen(req, timeout=ZEITLIMIT) as a:
            antwort = json.loads(a.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        try:
            grund = json.loads(e.read().decode("utf-8")).get("error", "")
        except (ValueError, OSError):
            grund = ""
        finally:
            e.close()
        raise HoerFehler(f"Spracherkennung meldet Fehler {e.code}. {grund}".strip(), 502) from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, OSError):
        raise HoerFehler("Die Verbindung zur Spracherkennung ist abgebrochen.") from None
    except ValueError:
        raise HoerFehler("Die Spracherkennung hat eine unverständliche Antwort geschickt.", 502) from None
    if antwort.get("error"):
        raise HoerFehler("Spracherkennung: " + str(antwort["error"]), 502)
    text = ohne_echo(" ".join(str(antwort.get("text") or "").split()), hinweis)
    if not re.search(r"\w", text) or PHANTOM.search(text):
        text = ""
    erkannt = sprache if sprache != "auto" else (uebersetzen.erkenne_sprache(text) if text else None)
    return {"text": text, "sprache": erkannt}
