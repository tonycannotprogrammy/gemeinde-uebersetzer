# Gemeinde-Übersetzer · Traducător

**Dolmetschen im Gottesdienst, Rumänisch ↔ Deutsch – auf einem Bildschirm.** Übersetzen, Bibel, Glossar und Lieder; kostenlos, und die Texte bleiben in der Gemeinde.

![Übersetzen mit Glossar und erkanntem Bibelvers](docs/bilder/uebersetzen.png)

> **English:** A free, self-hosted helper for interpreting church services **Romanian ↔ German**. Runs on Linux, Windows or macOS, translates with your **own AI model** (Ollama on a PC with a GPU) and falls back to **DeepL**. Built-in Bible (Cornilescu / Luther 1912) with fuzzy verse search, a glossary that enforces your terms and keeps **names untranslated**, songs from Romanian song sites, phone access via **QR-code login**. Python standard library only. Docs below are in German.

---

## Was kann das?

**Übersetzen** (Bild oben) – Text einfügen, Enter (neue Zeile: Umschalt+Enter). Die Sprache wird erkannt. Glossar-Begriffe werden eingehalten, **Namen** (Personen, Gemeinden) bleiben unübersetzt, zitierte **Bibelverse** stehen im echten Wortlaut darunter.

| | |
|---|---|
| **Bibel** – `Joh 3,16`, `Ioan 3:16`, `Ps 23` – oder einfach Worte aus dem Vers, auch ungenau. Rumänisch und Deutsch Vers für Vers. Funktioniert ohne Internet. | **Lieder** – suchen bei *Resurse Creștine* und *Versuri Creștine* (oder einen Link von *melodia.ro* einfügen), mit einem Klick übersetzen, Strophe für Strophe korrigieren. Gespeicherte Lieder sind sofort wieder da. |
| ![Bibel](docs/bilder/bibel.png) | ![Lieder](docs/bilder/lieder.png) |
| **Handys verwalten** – Dolmetscher melden sich einmal per **QR-Code** an; der Admin bestimmt, wer was darf. | **Auf dem Handy** – Lieder strophenweise oder erst ganz Rumänisch, dann Deutsch; Rumänisch lässt sich einklappen. |
| ![Benutzer und QR-Code](docs/bilder/benutzer-qr.png) | <img src="docs/bilder/handy-lied.png" alt="Lied auf dem Handy" width="300"> |

Dazu: **Live-Dolmetschen** (Spracherkennung, noch im Test), Hell/Dunkel, Tastenkürzel für alles, Papierkorb und automatische Sicherungen.

![Dunkler Modus](docs/bilder/bibel-dunkel.png)

---

## Was braucht man?

| | wofür | Pflicht? |
|---|---|---|
| **Laptop/PC** mit Linux, Windows oder Mac | Hier läuft das Programm – am besten ein Gerät nur dafür. Am rundesten läuft es unter **Linux** (Fedora, Ubuntu). | ja |
| **PC mit NVIDIA-Grafikkarte** im Gemeinde-Netz | Das eigene Sprachmodell (kostenlos, gute Qualität). Darf auch der Stream-PC sein. | empfohlen |
| **DeepL-Schlüssel** (kostenlos) | Ersatz, wenn der PC aus ist. Braucht Internet. | empfohlen |

Bibel und Glossar gehen immer – auch ohne PC und ohne Internet.

---

## Einrichten

### 1a. Laptop mit Linux (empfohlen, ca. 10 Minuten)

1. Hier auf GitHub oben **Code → Download ZIP**, die Datei im Ordner „Downloads“ entpacken.
2. Den entpackten Ordner öffnen, Rechtsklick auf eine freie Fläche → **„Im Terminal öffnen“**.
3. Eintippen und Enter:
   ```
   bash install.sh
   ```
4. Das Programm fragt nacheinander (alles lässt sich später ändern):
   - **Sprachmodell-Server** – Adresse des KI-PCs, z. B. `http://192.168.1.50:11434 translategemma:12b`. Leer lassen, wenn es (noch) keinen gibt. Darunter kann man jedem Rechner einen **Anzeigenamen** geben (z. B. „Stream-PC“) – der erscheint oben rechts im Programm.
   - **Admin-PIN** – mindestens 4 Zeichen, gut merken. Damit ändert man Einstellungen und verwaltet Handys.
   - **DeepL-Schlüssel** – siehe unten. Leer lassen geht.
   - **Bildschirm nie sperren?** → Enter (ja).
   - **Automatisch anmelden?** → `j`, wenn der Laptop nur dafür da ist. Dann startet er nach dem Einschalten direkt in den Übersetzer.
5. Fertig, wenn **„✔ Fertig!“** erscheint. Der Übersetzer öffnet sich als **Vollbild ohne Browserleiste**. Schließen mit **Alt+F4**, zu anderen Fenstern mit **Alt+Tab**, wieder öffnen über das Menü „Gemeinde-Übersetzer“.

**Neue Version einspielen:** neue ZIP entpacken, darin `bash update.sh`. Daten und Einstellungen bleiben.

### 1b. Windows oder Mac

Das Programm ist eine Web-App mit kleinem Server in Python – es braucht **nur Python 3**, sonst nichts.

1. **Python 3** installieren: [python.org/downloads](https://www.python.org/downloads/). Unter Windows beim Installieren **„Add python.exe to PATH“** anhaken.
2. Hier oben **Code → Download ZIP**, entpacken und den Ordner an einen festen Platz legen (z. B. „Dokumente“).
3. Starten mit Doppelklick:
   - **Windows:** `Windows-starten.bat`. Beim ersten Mal fragt die Windows-Firewall – **Private Netzwerke erlauben** (nur nötig für Handys).
   - **Mac:** `Mac-starten.command`. Beim ersten Mal: **Rechtsklick → Öffnen** (der Mac kennt das Programm noch nicht).
4. Der Übersetzer öffnet sich im Vollbild (in Edge oder Chrome, sonst Firefox). Schließen: **Alt+F4** (Windows) bzw. **⌘Q** (Mac).
5. Beim ersten Öffnen von **☰ Menü → ⚙ Einstellungen** den **Admin-PIN** festlegen und die Server eintragen.

**Automatisch beim Anmelden starten:** im Programmordner einmal `python3 starten.py --autostart an` ausführen (Windows: `py starten.py --autostart an`). Ausschalten mit `… --autostart aus`.

Unter Windows und Mac noch nicht in der Praxis erprobt – Rückmeldungen willkommen. Die Daten liegen dort unter `%APPDATA%\Gemeinde-Uebersetzer` bzw. `~/Library/Application Support/Gemeinde-Uebersetzer`.

### 2. KI-PC (einmalig)

Ollama installieren und ein Modell laden – Schritt für Schritt für Windows und Linux in **[docs/KI-PC.md](docs/KI-PC.md)**. Dort steht auch, worauf man achten muss, wenn der PC gleichzeitig streamt.

### 3. DeepL-Schlüssel (optional)

1. Auf **[deepl.com/pro-api](https://www.deepl.com/pro-api)** ein Konto für die **DeepL API Free** anlegen (nicht das normale DeepL-Abo).
2. Im Konto unter **„API-Schlüssel“** den Schlüssel kopieren (er endet auf `:fx`).
3. Im Übersetzer: **☰ Menü → ⚙ Einstellungen → DeepL**.

Free kostet nie etwas (500.000 Zeichen im Monat; ein Sonntag braucht ca. 10.000–20.000). Ein bezahlter Pro-Schlüssel geht auch – dann hört das Programm zur Sicherheit bei 500.000 Zeichen im Monat von selbst auf (änderbar).

### 4. In der Gemeinde

- Dem **Laptop** und dem **KI-PC** im Router eine **feste IP-Adresse** geben – sonst ändern sie sich irgendwann, und Handys müssen neu angemeldet werden.
- Wurde zu Hause eingerichtet: In der Gemeinde unter ⚙ Einstellungen die Adresse des KI-PCs anpassen.

---

## Bedienung

**Reiter:** Übersetzen · Bibel · Lieder. Alles Weitere im **☰ Menü** (Glossar, Papierkorb, Sicherung, Einstellungen, Handys). Auf Handys zeigt das Menü nur, was dort auch geht – Einstellungen, Sicherung, Papierkorb und Benutzer gibt es nur am Übersetzer-PC.

**Bibel:** Stelle eintippen – abgekürzt, ohne Nummer oder mit Tippfehlern: `cor 13`, `Kor 13`, `corintenii 13` finden den 1. Korintherbrief, „2 Corinteni 13“ steht als Vorschlag daneben. Oder einfach Worte aus dem Vers. Unter dem Suchfeld wählst du, wonach gesucht wird: **Automatisch** (erkennt es selbst), nur **📖 Stelle** oder nur **🔎 Wortlaut** – praktisch, wenn ein Wort zufällig wie ein Buchname aussieht.

**Glossar:** Begriffe, die immer gleich übersetzt werden sollen („Cina Domnului → das Abendmahl“), mit **＋ Neu**. **Namen** (Prediger, die Gemeinde selbst, Orte) mit **＋ Name** – die werden nie übersetzt (das zweite Feld füllt sich von selbst), und die Spracherkennung schreibt sie richtig. Falsch übersetztes Wort? Maus drauf → **✎ Falsch? → Ins Glossar**.

**Viele Begriffe auf einmal:** im Glossar **⭱ Importieren** – aus **Excel**, **LibreOffice**, **Word**, **CSV** oder Text (eine Zeile pro Begriff: `Dumnezeu = Gott`; eine Zeile mit nur einem Namen wird ein 👤 Name). Vorher zeigt eine Vorschau alles an: filtern, auswählen, was schon da ist oder unvollständig ist, bleibt draußen.

**Lieder:** Titel oder eine Zeile eintippen, **Enter**. Ein Lied von melodia.ro: dort öffnen, Link kopieren, ins Suchfeld einfügen, **Enter**. Korrigieren direkt im deutschen Text – gespeichert wird automatisch. Passt alles: **✓ Passt so**. Seltenes (Original bearbeiten, Löschen) steckt unter **⋯ Mehr**.

**Tastenkürzel** – **Strg+H** zeigt alle, **Strg gedrückt halten** zeigt sie an den Knöpfen. Auf dem **Mac** gilt **⌥** statt Strg (⌘ gehört dort dem Browser):

| | |
|---|---|
| **Strg + ← / →** | Reiter wechseln (ganz rechts: Menü, Enter öffnet) |
| **Strg + 1 / 2 / 4** · **Strg + 3** | Übersetzen / Bibel / Lieder · Glossar |
| **Enter** · Strg + Enter | übersetzen (Umschalt + Enter: neue Zeile) |
| **Strg + K** · **Strg + G** · **Strg + U** | kopieren · ins Glossar · Richtung umdrehen |
| **Strg + F** | ins Suchfeld |
| **Strg + ↑ / ↓** · **Strg + U** | Bibel: voriges / nächstes Kapitel · Suchart wechseln |
| **Strg + S** | Lied als geprüft speichern |
| **Esc** | Feld leeren |

---

## Handys anmelden

<img src="docs/bilder/handy-anmelden.png" alt="Anmeldeseite auf dem Handy" width="220" align="right">

Am Laptop **☰ Menü → 👥 Benutzer & Handys** (Admin-PIN), Namen eintragen, **＋ Anlegen & QR-Code**. Die Person scannt den Code mit der Handy-Kamera – fertig. Handy und Laptop müssen im selben WLAN sein.

- Ein QR-Code gilt **15 Minuten** und für **ein** Gerät. Ohne Anmeldung sieht ein Handy nur „Bitte QR-Code scannen“.
- **Rechte:** nachschlagen & übersetzen – mit Haken bei **bearbeiten** auch Glossar und Lieder ändern. Einstellungen und Handys verwaltet nur der Laptop.
- Der Admin sieht alle angemeldeten Geräte und kann jedes einzeln abmelden.
- „Live“ geht auf dem Handy nicht (Browser erlauben das Mikrofon dort nicht).

---

## Daten und Sicherung

Die Daten liegen – wie bei Apps üblich – getrennt vom Programm in einem versteckten Ordner und sind mehrfach geschützt:

- **Jede Änderung wird sofort gespeichert**, ohne Speichern-Knopf, und so, dass auch ein Stromausfall nichts kaputt macht.
- **Papierkorb** (☰ Menü): Gelöschte Lieder und Glossar-Begriffe kommen zurück. Direkt nach dem Löschen gibt es außerdem **↩ Rückgängig**.
- **Tagesstände** der letzten 60 Tage und eine **zweite Kopie** an einem anderen Ort. Wird der Datenordner gelöscht oder beschädigt, holt sich das Programm beim Start alles selbst zurück.
- **USB-Stick:** Alles oben liegt auf demselben Laptop. Gegen einen kaputten oder gestohlenen Laptop: **☰ Menü → 💾 Sicherung**, Stick einstecken, ein Klick. Nach 30 Tagen ohne Sicherung erinnert ein Punkt am Menü.

---

## Wenn etwas nicht geht

| Problem | Lösung |
|---|---|
| „Kein Sprachmodell-Server erreichbar“ | Läuft der KI-PC? Gleiches Netzwerk? Stimmt die Adresse unter ⚙ Einstellungen? Bis dahin übersetzt DeepL (falls eingerichtet). |
| „Das Modell … ist nicht installiert“ | Auf dem KI-PC `ollama pull <modell>` (genau der Name aus den Einstellungen). |
| Erste Übersetzung dauert lange | Das Modell wird geladen (bis 30 s), danach geht es schnell. |
| DeepL: „Schlüssel ungültig“ / „Kontingent aufgebraucht“ | Schlüssel unter ⚙ Einstellungen neu eintragen / bis nächsten Monat warten. |
| Übersetzer ist weg | **Alt+Tab** – oder im Menü „Gemeinde-Übersetzer“ starten. |
| Handy: „Bitte anmelden“, obwohl schon gescannt | Der Laptop hat eine neue Adresse (anderes WLAN). Einmal neu scannen; der Dialog „Benutzer & Handys“ zeigt betroffene Geräte an. |
| Etwas gelöscht | ☰ Menü → 🗑 Papierkorb → **↩ Wiederherstellen**. |
| Seite lädt gar nicht | Laptop neu starten. |

Mehr Technik (Aufbau, Sicherheit, Speicherorte, Liederseiten): **[docs/TECHNIK.md](docs/TECHNIK.md)**.

---

## Lizenz

MIT (siehe [LICENSE](LICENSE)) – jede Gemeinde darf das Programm frei benutzen, anpassen und weitergeben. Bibeltexte: Cornilescu (RCCV) und Luther 1912, gemeinfrei. Die Bilder oben zeigen Beispieldaten.
