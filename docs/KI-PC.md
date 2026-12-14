# Den KI-PC einrichten

Übersetzt wird von einem **eigenen Sprachmodell** auf einem PC mit Grafikkarte im Gemeinde-Netz. Der Laptop schickt den Text übers Netzwerk dorthin – kostenlos, und der Text verlässt das Gebäude nicht. Ohne KI-PC geht es auch: Dann übersetzt DeepL (siehe README), Bibel und Glossar laufen ohnehin auf dem Laptop.

**Was der PC braucht:** eine NVIDIA-Grafikkarte mit mindestens 8 GB (gut: 12 GB, z. B. RTX 3060), Windows oder Linux.

[← zurück zur Übersicht](../README.md)

---

## 1. Sprachmodell (Ollama) – für Übersetzen und Lieder

1. Ollama installieren: **[ollama.com/download](https://ollama.com/download)**.
2. Ollama muss Anfragen aus dem Netzwerk annehmen:
   - **Windows:** *Einstellungen → System → Info → Erweiterte Systemeinstellungen → Umgebungsvariablen* → neue Variable `OLLAMA_HOST` mit Wert `0.0.0.0`. Ollama beenden (Symbol unten rechts) und neu starten. Wenn die Windows-Firewall fragt: **Private Netzwerke erlauben**.
   - **Linux:** `sudo systemctl edit ollama`, eintragen:
     ```
     [Service]
     Environment="OLLAMA_HOST=0.0.0.0"
     ```
     dann `sudo systemctl restart ollama`.
3. Das Modell laden (einmalig, einige GB) – in der Eingabeaufforderung bzw. im Terminal:
   ```
   ollama pull translategemma:12b
   ```
   Bei nur 8 GB Grafikspeicher stattdessen `translategemma:4b`.
4. Dem PC im Router eine **feste IP-Adresse** geben (z. B. `192.168.1.50`), sonst ändert sie sich irgendwann.
5. Am Laptop: **☰ Menü → ⚙ Einstellungen → Sprachmodell-Server**:
   ```
   http://192.168.1.50:11434 translategemma:12b
   ```
   Mehrere Zeilen sind möglich – der erste erreichbare Server übersetzt.

Die erste Übersetzung nach dem Einschalten dauert bis zu 30 Sekunden (das Modell wird in die Grafikkarte geladen). Danach bleibt es 2 Stunden geladen.

## 2. Spracherkennung (whisper.cpp) – nur für „Live“ (noch im Test)

- **Windows:** Bei [github.com/ggml-org/whisper.cpp → Releases](https://github.com/ggml-org/whisper.cpp/releases) die Windows-Version mit CUDA („cublas“) laden und entpacken. Das Modell [`ggml-large-v3-turbo.bin`](https://huggingface.co/ggerganov/whisper.cpp/tree/main) in denselben Ordner legen. Starten:
  ```
  whisper-server.exe -m ggml-large-v3-turbo.bin --host 0.0.0.0 --port 8080
  ```
- **Linux:** whisper.cpp mit CUDA bauen (Anleitung im whisper.cpp-Repository), `whisper-server` genauso starten.
- **Mac (zum Ausprobieren):** `brew install whisper-cpp`, dann `whisper-server` wie oben.

Am Laptop: **⚙ Einstellungen → Spracherkennungs-Server** `http://192.168.1.50:8080`, dann **☰ Menü → 🎙 Live-Reiter zeigen**.

Tipps: Den Ton **vom Mischpult** in den Laptop geben statt über ein Raummikrofon. Predigt und Ansagen klappen gut, Gesang mit Musik schlecht – Lieder besser über den Reiter „Lieder“. Namen aus dem Glossar (👤) bekommt die Spracherkennung als Hörhilfe.

---

## 3. Der PC hat noch andere Aufgaben (Livestream, Liedtexte am Beamer)

Oft gibt es keinen freien PC. Die wichtigste Regel: **Die eigentliche Aufgabe des PCs darf nie leiden.**

**Welcher PC?** Wenn es einen Stream-PC (z. B. OBS) und einen Beamer-PC (z. B. ProPresenter, EasyWorship) gibt: **den Stream-PC.** Stream-Programme kodieren auf NVIDIA-Karten mit einem eigenen Chip (NVENC), den das Sprachmodell nicht bremst. Der Beamer-PC zeigt live im Saal – jeder Ruckler fällt sofort allen auf.

**Grafikspeicher ist der Engpass.** Läuft er voll, wird alles langsam – oder das Stream-Programm bekommt keinen Speicher mehr. Ungefährer Bedarf:

| Was | Grafikspeicher |
|---|---|
| Stream (1080p, NVENC) | 0,5–1 GB |
| `translategemma:12b` | ca. 8 GB |
| `translategemma:4b` | ca. 3,5 GB |
| whisper `large-v3-turbo` (Live) | ca. 1,5–2 GB |
| whisper `large-v3-turbo-q5_0` (Live, kleiner) | ca. 1 GB |

Faustregel: Während gestreamt **und** übersetzt wird, sollen laut `nvidia-smi` noch **mindestens 1,5 GB frei** sein. Sonst ein kleineres Modell nehmen.

**Ollama zurückhaltend einstellen** (Umgebungsvariablen wie oben bei `OLLAMA_HOST`, danach Ollama neu starten):

| Variable | Wert | Warum |
|---|---|---|
| `OLLAMA_NUM_PARALLEL` | `1` | nur eine Übersetzung gleichzeitig |
| `OLLAMA_MAX_LOADED_MODELS` | `1` | nie zwei Modelle im Speicher |
| `OLLAMA_FLASH_ATTENTION` | `1` | spart Speicher |
| `OLLAMA_KV_CACHE_TYPE` | `q8_0` | spart Speicher, kaum Qualitätsverlust |
| `OLLAMA_GPU_OVERHEAD` | `1073741824` | hält 1 GB für das Stream-Programm frei |

**OBS als Administrator starten** (Rechtsklick → „Als Administrator ausführen“). Dann gibt Windows OBS beim Grafikchip Vorrang.

**Vor dem ersten Gottesdienst testen**, z. B. bei der Probe mit laufendem Stream: In OBS *Ansicht → Statistiken* öffnen, am Laptop ein langes Lied übersetzen. „Verpasste Frames wegen Rendering-Verzögerung“ muss bei **0 %** bleiben – sonst `translategemma:4b` nehmen.

**Fällt der KI-PC aus** (aus, neu gestartet, Netzwerk weg), übersetzt automatisch DeepL weiter – falls eingerichtet.
