"use strict";
/* Gemeinde-Übersetzer – Oberfläche. Kein Framework, kein Build-Schritt. */

const $ = (sel) => document.querySelector(sel);

// ================================================================== Hilfen

async function api(pfad, daten, methode) {
  const opt = daten === undefined ? {} : {
    method: methode || "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(daten || {}),
  };
  let antwort;
  try {
    antwort = await fetch(pfad, opt);
  } catch (e) {
    throw new Error("Der Übersetzer-Dienst antwortet nicht. Bitte den Computer neu starten.");
  }
  let json = {};
  try { json = await antwort.json(); } catch (e) { /* leer */ }
  if (antwort.status === 401 && json.anmelden) { location.reload(); }   // Handy abgemeldet → Anmeldeseite
  if (!antwort.ok) throw new Error(json.fehler || "Unbekannter Fehler (" + antwort.status + ").");
  return json;
}

let toastTimer;
function toast(text, knopfText, aktion) {
  const t = $("#toast");
  t.textContent = fuerMac(text);
  t.classList.toggle("mit-knopf", !!aktion);
  if (aktion) {   // z. B. „↩ Rückgängig“ – bleibt länger stehen
    const k = document.createElement("button");
    k.type = "button"; k.className = "toast-knopf"; k.textContent = knopfText;
    k.addEventListener("click", () => { t.classList.remove("sichtbar"); aktion(); });
    t.append(k);
  }
  t.classList.add("sichtbar");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("sichtbar"), aktion ? 10000 : Math.max(1800, text.length * 70));
}

async function kopiere(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (e) {
    const hilfe = document.createElement("textarea");
    hilfe.value = text;
    document.body.appendChild(hilfe);
    hilfe.select();
    document.execCommand("copy");
    hilfe.remove();
  }
  toast("Kopiert ✓  ·  Copiat");
}

function knopf(klasse, text, titel, aktion) {
  const k = document.createElement("button");
  k.type = "button"; k.className = klasse; k.textContent = text; k.title = titel;
  k.setAttribute("aria-label", titel);
  k.addEventListener("click", aktion);
  return k;
}
function el(tag, klasse, text) {
  const e = document.createElement(tag);
  if (klasse) e.className = klasse;
  if (text !== undefined) e.textContent = text;
  return e;
}

// Tastenkürzel: Windows/Linux mit Strg, Mac mit ⌥ (Option).
// Nicht ⌘: ⌘+Zahl wechselt im Browser die Tabs, ⌘←/→ blättert zurück/vor, ⌘, öffnet Browser-Einstellungen,
// ⌘L/⌘D … sind belegt. ⌥ ist auf dem Mac weder vom Browser noch vom System belegt.
const MAC = document.documentElement.classList.contains("mac");
const MOD_TASTE = MAC ? "Alt" : "Control";
const mod = (ev) => (MAC ? ev.altKey && !ev.metaKey && !ev.ctrlKey : ev.ctrlKey && !ev.metaKey && !ev.altKey);
// Mit ⌥ liefert der Mac Sonderzeichen (⌥K = „˚“) – deshalb die Taste an ihrer Position erkennen.
function taste(ev) {
  if (!MAC || !ev.altKey) return ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
  const c = ev.code || "";
  if (/^Key[A-Z]$/.test(c)) return c.slice(3).toLowerCase();
  if (/^Digit\d$/.test(c)) return c.slice(5);
  return { Comma: ",", Period: "." }[c] || ev.key;
}
// Texte mit „Strg“/„Alt“ für den Mac umschreiben
const fuerMac = (t) => !MAC ? t : t.replace(/Alt ?\+ ?F4/g, "⌘Q").replace(/Alt ?\+ ?Tab/g, "⌘Tab")
  .replace(/Strg ?\+ ?/g, "⌥").replace(/Strg/g, "⌥");
if (MAC) {
  for (const e of document.querySelectorAll("[data-kuerzel]")) e.dataset.kuerzel = fuerMac(e.dataset.kuerzel);
  for (const e of document.querySelectorAll("[title]")) e.title = fuerMac(e.title);
  for (const e of document.querySelectorAll("kbd")) e.textContent = fuerMac(e.textContent);
}

// Klein, ohne Diakritika (ș=ş=s, ț=ţ=t, ă=â=a, î=i, ä=a …), ß=ss – wie im Server
function norm(t) {
  return t.toLowerCase().replace(/ß/g, "ss").normalize("NFD").replace(/\p{M}/gu, "");
}
function normMitIndex(t) {
  let n = ""; const idx = [];
  for (let i = 0; i < t.length; i++) for (const c of norm(t[i])) { n += c; idx.push(i); }
  return { n, idx };
}
const SPRACHNAME = { ro: "Rumänisch", de: "Deutsch" };
const anderes = (s) => (s === "ro" ? "de" : "ro");

// ================================================================== Reiter, Menü, Hell/Dunkel

const REITER = ["uebersetzen", "bibel", "lieder", "live"];
let letzterStatus = null;   // letzte Antwort von /api/status (für die Anzeige oben rechts)
const sichtbareReiter = () => REITER.filter((r) => !$("#reiter-" + r).hidden);
const aktuellerReiter = () => REITER.find((r) => !$("#seite-" + r).hidden) || "uebersetzen";

function zeigeReiter(name) {
  if (!sichtbareReiter().includes(name)) name = "uebersetzen";
  $("#menue-knopf").classList.remove("gewaehlt");
  for (const r of REITER) {
    $("#seite-" + r).hidden = r !== name;
    $("#reiter-" + r).setAttribute("aria-selected", String(r === name));
  }
  ({ bibel: $("#stelle"), lieder: $("#lied-suche"), live: $("#live-start") }[name] || quelle).focus();
  if (name === "live") { ladeStatus(); fuelleEingaenge(); }   // frisch prüfen: Live braucht Spracherkennung UND Übersetzer
  else zeigeStatusPille();
}
$("#reiter-uebersetzen").addEventListener("click", () => zeigeReiter("uebersetzen"));
$("#reiter-bibel").addEventListener("click", () => zeigeReiter("bibel"));
$("#reiter-lieder").addEventListener("click", () => zeigeReiter("lieder"));
$("#reiter-live").addEventListener("click", () => zeigeReiter("live"));

const menue = $("#menue");
const menuePunkte = () => [...menue.querySelectorAll("[role=menuitem]")].filter((p) => !p.hidden);
function menueAuf(auf, fokus) {
  const warAuf = !menue.hidden;
  menue.hidden = !auf;
  $("#menue-knopf").setAttribute("aria-expanded", String(auf));
  if (auf && fokus) menuePunkte()[0].focus();
  if (!auf && warAuf && menue.contains(document.activeElement)) $("#menue-knopf").focus();
}
// ev.detail === 0: mit Enter/Leertaste geöffnet → gleich den ersten Punkt anwählen (dann ↑/↓, Enter)
$("#menue-knopf").addEventListener("click", (ev) => { ev.stopPropagation(); menueAuf(menue.hidden, ev.detail === 0); });
$("#menue-knopf").addEventListener("blur", () => $("#menue-knopf").classList.remove("gewaehlt"));
menue.addEventListener("keydown", (ev) => {
  const punkte = menuePunkte();
  const i = punkte.indexOf(document.activeElement);
  if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
    ev.preventDefault();
    punkte[(i + (ev.key === "ArrowDown" ? 1 : -1) + punkte.length) % punkte.length].focus();
  } else if (ev.key === "Home" || ev.key === "End") {
    ev.preventDefault();
    punkte[ev.key === "Home" ? 0 : punkte.length - 1].focus();
  } else if (ev.key === "Escape") {
    ev.preventDefault();
    ev.stopPropagation();
    menueAuf(false);
    $("#menue-knopf").focus();
  } else if (ev.key === "Tab") {
    menueAuf(false);
  }
});
document.addEventListener("click", (ev) => { if (!menue.contains(ev.target)) menueAuf(false); });
menue.addEventListener("click", (ev) => {
  const a = ev.target.closest("[data-aktion]")?.dataset.aktion;
  menueAuf(false);
  if (a === "glossar") oeffneGlossar();
  if (a === "thema") { themaGewaehlt = true; setzeThema(document.documentElement.dataset.thema === "dunkel" ? "hell" : "dunkel", true); }
  if (a === "einstellungen") oeffneEinstellungen();
  if (a === "papierkorb") oeffnePapierkorb();
  if (a === "sicherung") oeffneSicherung();
  if (a === "kuerzel") zeigeKuerzelHilfe();
  if (a === "benutzer") oeffneBenutzer();
  if (a === "abmelden" && confirm("Dieses Gerät abmelden? Zum erneuten Anmelden braucht es einen neuen QR-Code.")) {
    api("/api/abmelden", {}).finally(() => location.reload());
  }
  if (a === "live") { setzeLive(!liveAn()); toast(liveAn() ? "Live-Reiter eingeblendet (Strg+5)" : "Live-Reiter ausgeblendet"); }
});

// Live-Dolmetschen ist noch im Test: Reiter nur auf Wunsch zeigen (Einstellung bleibt auf diesem Gerät)
function liveAn() { try { return localStorage.getItem("live") === "an"; } catch (e) { return false; } }
function setzeLive(an) {
  if (FERN) an = false;   // Mikrofon geht im Netz ohne https nicht
  try { localStorage.setItem("live", an ? "an" : "aus"); } catch (e) { /* egal */ }
  $("#reiter-live").hidden = !an;
  $("#menue-live-zustand").textContent = an ? "an" : "aus";
  if (!an && aktuellerReiter() === "live") {
    if (typeof stoppeLive === "function" && live.an) stoppeLive();
    zeigeReiter("uebersetzen");
  }
}

// Strg + ← / →: Reiter wechseln. Rechts neben dem letzten Reiter kommt das Menü (dann Enter = öffnen).
function wechsleReiter(schritt) {
  const ziele = [...sichtbareReiter(), "menue"];
  const knopfMenue = $("#menue-knopf");
  const jetzt = !menue.hidden || knopfMenue.classList.contains("gewaehlt") ? "menue" : aktuellerReiter();
  menueAuf(false);
  const neu = ziele[(ziele.indexOf(jetzt) + schritt + ziele.length) % ziele.length];
  if (neu === "menue") {
    knopfMenue.classList.add("gewaehlt");
    knopfMenue.focus();
  } else {
    zeigeReiter(neu);
    document.activeElement.select?.();
  }
}
$("#sicherung-datei").addEventListener("change", async (ev) => {
  const datei = ev.target.files[0];
  ev.target.value = "";
  if (!datei) return;
  try {
    let daten;
    try { daten = JSON.parse(await datei.text()); } catch (e) { throw new Error("Diese Datei ist keine Sicherung."); }
    const r = await api("/api/sicherung/import", daten);
    toast("Eingespielt: " + r.glossar.neu + " Glossar-Begriffe und " + r.lieder + " Lieder neu" +
      " (schon Vorhandenes bleibt unverändert)");
    await ladeGlossar();
    zeigeLiedListe();
  } catch (e) { toast(e.message); }
});

function setzeThema(thema, merken) {
  document.documentElement.dataset.thema = thema;
  if (merken) try { localStorage.setItem("thema", thema); } catch (e) { /* egal */ }
}
const dunkelSystem = matchMedia("(prefers-color-scheme: dark)");
let themaGewaehlt = false;
try { themaGewaehlt = !!localStorage.getItem("thema"); } catch (e) { /* egal */ }
if (!themaGewaehlt) {
  setzeThema(dunkelSystem.matches ? "dunkel" : "hell", false);
  dunkelSystem.addEventListener("change", () => !themaGewaehlt && setzeThema(dunkelSystem.matches ? "dunkel" : "hell", false));
}

// Oben rechts: wer übersetzt gerade?
let NUR_LESEN = document.documentElement.classList.contains("nur-lesen");   // Handy ohne Recht „bearbeiten“
let FERN = document.documentElement.classList.contains("fern");             // Handy/Tablet im Netz
async function ladeStatus() {
  try {
    const s = await api("/api/status");
    NUR_LESEN = !!s.nur_lesen;
    FERN = !!s.fern;
    document.documentElement.classList.toggle("nur-lesen", NUR_LESEN);
    document.documentElement.classList.toggle("fern", FERN);
    $("#nur-lesen-hinweis").hidden = !FERN;
    $("#nur-lesen-hinweis").textContent = "📱 Angemeldet als " + (s.benutzer || "?") + " · " +
      (NUR_LESEN ? "nachschlagen & übersetzen" : "darf Glossar & Lieder bearbeiten");
    $("#menue-benutzer").textContent = s.benutzer || "";
    if (FERN && aktuellerReiter() === "live") zeigeReiter("uebersetzen");
    letzterStatus = s;
  } catch (e) {
    letzterStatus = { kaputt: true };
  }
  zeigeStatusPille();
}

// Die Anzeige zeigt immer, was die aktuelle Seite braucht: Live → Spracherkennung + Übersetzer, sonst nur den Übersetzer.
function zeigeStatusPille() {
  const p = $("#status"), s = letzterStatus;
  if (!s) return;
  const setze = (an, text, titel, warnung) => {
    p.className = "status-pille " + (an ? "an" : "aus") + (warnung ? " warnung" : "");
    p.textContent = text;
    p.title = titel || "";
  };
  if (s.kaputt) return setze(false, "○ Dienst antwortet nicht");
  const a = s.aktiv;
  if (aktuellerReiter() === "live") {
    if (!s.hoeren) return setze(false, "○ Keine Spracherkennung eingerichtet", "Unter ☰ Menü → ⚙ Einstellungen eintragen.");
    if (s.hoeren !== "bereit") return setze(false, "○ Spracherkennung nicht erreichbar", "Läuft „whisper-server“ auf dem KI-PC?");
    if (!a) return setze(false, "○ Übersetzer nicht erreichbar", "Die Spracherkennung (" + s.hoeren_name + ") läuft, aber kein Übersetzer antwortet.");
    const wer = s.hoeren_name === a.name ? a.name : s.hoeren_name + " + " + a.name;
    return setze(true, "● Live bereit: " + wer,
      "Spracherkennung: " + s.hoeren_name + " · Übersetzung: " + a.name + (a.art === "lokal" ? " (" + a.modell + ")" : ""));
  }
  if (!a) {
    return setze(false, s.lokal_eingerichtet ? "○ Übersetzer nicht erreichbar" : "○ Kein Übersetzer eingerichtet",
      "Bibel und Glossar funktionieren trotzdem.");
  }
  if (a.art === "lokal") return setze(true, "● Übersetzer: " + a.name, "Übersetzt mit dem Sprachmodell " + a.modell + " auf „" + a.name + "“");
  const v = s.verbrauch;
  setze(true, "● Übersetzer: DeepL", "DeepL " + (v.tarif || "") + ": " + v.zeichen.toLocaleString("de") + " von " +
    v.limit.toLocaleString("de") + " Zeichen diesen Monat (vom Programm gezählt)", v.zeichen / Math.max(1, v.limit) >= 0.8);
}

// ================================================================== Übersetzen

const quelle = $("#quelltext");
const ergebnis = $("#ergebnis");
const hinweise = $("#hinweise");
let ziel = "de";
let zielVonHand = false;
let letzte = null;       // {text, quelle, ziel, motor, begriffe, fehlend}
let laeuft = null;       // AbortController der laufenden Übersetzung

function setzeZiel(z, vonHand) {
  ziel = z;
  if (vonHand) zielVonHand = true;
  $("#richtung-text").textContent = SPRACHNAME[anderes(z)] + " → " + SPRACHNAME[z];
}
$("#richtung").addEventListener("click", () => { setzeZiel(anderes(ziel), true); quelle.focus(); zeigeHinweise(); });

// Grobe Spracherkennung beim Tippen (der Server prüft genauer)
const RO_WOERTER = new Set("si şi și in în de la cu pe ca că nu este sa să care dumnezeu pentru isus domnul lui am fost sunt iar mai".split(" "));
const DE_WOERTER = new Set("und der die das ist nicht ich zu mit den sich gott auf ein eine wir ihr er sie es herr jesus dem des von".split(" "));
function rateSprache(text) {
  let ro = (text.match(/[ăâîșşțţ]/gi) || []).length * 2;
  let de = (text.match(/[äöüß]/gi) || []).length * 2;
  for (const w of text.toLowerCase().split(/[^a-zăâîșşțţäöüß]+/)) {
    if (RO_WOERTER.has(w)) ro++;
    if (DE_WOERTER.has(w)) de++;
  }
  if (ro === de) return null;
  return ro > de ? "ro" : "de";
}

let tippTimer;
// Text gelöscht (auch mit Esc) → alte Übersetzung weg, laufende abbrechen
function leereErgebnis() {
  if (laeuft) laeuft.abort();
  letzte = null;
  auswahlErgebnis = "";
  bibelZitate = [];
  ergebnis.classList.remove("fehler");
  ergebnis.textContent = "";
  ergebnis.append(el("span", "leer", "Die Übersetzung erscheint hier."));
  $("#ergebnis-kopieren").disabled = true;
  $("#motor").textContent = "";
  hinweise.textContent = "";
}
quelle.addEventListener("input", () => {
  if (!quelle.value.trim()) { zielVonHand = false; leereErgebnis(); }
  const s = rateSprache(quelle.value);
  if (s && !zielVonHand) setzeZiel(anderes(s), false);
  auswahlQuelle = "";
  clearTimeout(tippTimer);
  tippTimer = setTimeout(zeigeHinweise, 200);
});

async function uebersetze() {
  const text = quelle.value.trim();
  if (!text) { quelle.focus(); return; }
  if (laeuft) laeuft.abort();
  const steuerung = new AbortController();
  laeuft = steuerung;
  const knopfU = $("#uebersetzen");
  knopfU.disabled = true;
  letzte = null;
  auswahlErgebnis = "";
  ergebnis.classList.remove("fehler");
  ergebnis.textContent = "";
  ergebnis.append(el("span", "leer", "Übersetze …"));
  $("#ergebnis-kopieren").disabled = true;
  $("#motor").textContent = "";
  bibelZitate = [];
  const zitate = api("/api/bibel/zitate", { text }).catch(() => []);
  let roh = "", angefangen = false;

  const fehler = (meldung) => {
    ergebnis.textContent = meldung;
    ergebnis.classList.add("fehler");
  };
  try {
    const antwort = await fetch("/api/translate", {
      method: "POST", headers: { "Content-Type": "application/json" }, signal: steuerung.signal,
      body: JSON.stringify({ text, ziel, von_hand: zielVonHand }),
    });
    const leser = antwort.body.getReader();
    const dec = new TextDecoder();
    let puffer = "";
    for (;;) {
      const { value, done } = await leser.read();
      if (done) break;
      puffer += dec.decode(value, { stream: true });
      let i;
      while ((i = puffer.indexOf("\n")) >= 0) {
        const zeile = puffer.slice(0, i).trim();
        puffer = puffer.slice(i + 1);
        if (!zeile) continue;
        const d = JSON.parse(zeile);
        if (d.modell) {
          if (d.ziel && d.ziel !== ziel) setzeZiel(d.ziel, false);
          $("#motor").textContent = "Übersetzt von: " + d.modell + " …";
        }
        if (d.stueck !== undefined) {
          if (!angefangen) { ergebnis.textContent = ""; angefangen = true; }
          roh += d.stueck;
          ergebnis.textContent = roh;
          ergebnis.scrollTop = ergebnis.scrollHeight;
        }
        if (d.nachbessern) $("#motor").textContent = "Setze Glossar-Wörter ein: " + d.nachbessern.join(", ") + " …";
        if (d.fehler) fehler(d.fehler);
        if (d.fertig) {
          letzte = d.fertig;
          if (letzte.ziel !== ziel) setzeZiel(letzte.ziel, false);
          zeigeErgebnis();
          $("#ergebnis-kopieren").disabled = false;
          $("#motor").textContent = "Übersetzt von: " + letzte.motor;
          if (letzte.hinweis) toast(letzte.hinweis);
        }
      }
    }
    if (!letzte && !ergebnis.classList.contains("fehler")) fehler("Die Übersetzung wurde unterbrochen. Bitte nochmal versuchen.");
  } catch (e) {
    if (e.name === "AbortError") return;
    fehler("Der Übersetzer-Dienst antwortet nicht. Bitte den Computer neu starten.");
  } finally {
    if (laeuft === steuerung) { laeuft = null; knopfU.disabled = false; }
  }
  const z = await zitate;
  if (laeuft === null || laeuft === steuerung) { bibelZitate = z; zeigeHinweise(); }
  ladeStatus();
}
$("#uebersetzen").addEventListener("click", uebersetze);
$("#ergebnis-kopieren").addEventListener("click", () => letzte && kopiere(letzte.text));

// ---- Glossar-Begriffe in einem Text finden (auch gebeugt: „Duhului Sfânt“ passt zu „Duhul Sfânt“)

const ARTIKEL = /^(der|die|das|den|dem|des|ein|eine|a se|a|sich) /;
const stamm = (w) => (w.length <= 4 ? w : w.slice(0, Math.max(4, w.length - 2)));
function wortPasst(t, b) {
  if (b.length < 4) return t === b;
  if (b.length === 4) return t.startsWith(b) && t.length <= 6;
  return t.startsWith(stamm(b)) && t.length <= b.length + 5;
}
function muster(feld) {
  return feld.replace(/\([^)]*\)/g, " ").split(/\s*[,;/]\s*/)
    .map((v) => norm(v.trim()).replace(ARTIKEL, "").match(/[\p{L}\p{N}]+/gu) || [])
    .filter((w) => w.length);
}
function woerterMitPos(text) {
  const nm = normMitIndex(text);
  const woerter = [];
  for (const m of nm.n.matchAll(/[\p{L}\p{N}]+/gu)) {
    woerter.push({ w: m[0], von: nm.idx[m.index], bis: nm.idx[m.index + m[0].length - 1] + 1 });
  }
  return woerter;
}
function findeMuster(woerter, varianten) {
  const stellen = [];
  for (const v of varianten) {
    for (let i = 0; i + v.length <= woerter.length; i++) {
      if (v.every((bw, k) => wortPasst(woerter[i + k].w, bw))) {
        stellen.push({ von: woerter[i].von, bis: woerter[i + v.length - 1].bis });
      }
    }
  }
  return stellen;
}
function glossarImText(text, sprache) {
  const woerter = woerterMitPos(text);
  return glossar.filter((e) => findeMuster(woerter, e._muster[sprache]).length);
}

// Ergebnis mit markierten Glossar-Wörtern
function zeigeErgebnis() {
  const r = letzte;
  const woerter = woerterMitPos(r.text);
  const stellen = [];
  for (const b of r.begriffe) {
    for (const st of findeMuster(woerter, muster(b[r.ziel]))) stellen.push({ ...st, b });
  }
  stellen.sort((a, b) => a.von - b.von);
  ergebnis.textContent = "";
  let pos = 0;
  for (const st of stellen) {
    if (st.von < pos) continue;
    ergebnis.append(r.text.slice(pos, st.von));
    const m = el("mark", "glossar-wort", r.text.slice(st.von, st.bis));
    ergebnis.append(m);
    pos = st.bis;
  }
  ergebnis.append(r.text.slice(pos));
  zeigeHinweise();
}

// Unter dem Ergebnis: Glossar (Nachschlagen / verwendete Wörter) und erkannte Bibelverse
let bibelZitate = [];
function zeigeHinweise() {
  hinweise.textContent = "";
  const text = quelle.value.trim();
  const qs = letzte ? letzte.quelle : anderes(ziel);
  const zs = anderes(qs);
  const kurz = text && text.split(/\s+/).length <= 4 && text.length <= 60;

  if (kurz) {
    // Einzelnes Wort / kurzer Ausdruck: Glossar wie ein Wörterbuch zeigen
    const treffer = suche(text).slice(0, 4);
    if (treffer.length) {
      const box = el("div", "hinweis-block");
      box.append(el("div", "hinweis-titel", "📚 Im Glossar"));
      for (const t of treffer) box.append(glossarKarte(t.e, t.imDeutschen ? "ro" : "de"));
      hinweise.append(box);
    } else {
      const box = el("div", "hinweis-block leise");
      box.append(el("span", "", "„" + text + "“ steht nicht im Glossar. "),
        knopf("link", "＋ Anlegen", "Neuen Glossar-Begriff anlegen", () => oeffneGlossar({ [qs]: text, [zs]: letzte ? letzte.text : "" })),
        " · ");
      for (const [name, url] of [
        ["dict.cc", "https://dero.dict.cc/?s=" + encodeURIComponent(text)],
        ["Langenscheidt", "https://de.langenscheidt.com/" + (qs === "ro" ? "rumaenisch-deutsch/" : "deutsch-rumaenisch/") + encodeURIComponent(text)],
      ]) {
        const a = el("a", "link", name + " ↗");
        a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
        box.append(a, " ");
      }
      hinweise.append(box);
    }
  } else if (text) {
    // Längerer Text: welche Glossar-Wörter kommen vor (und wurden sie verwendet)?
    const begriffe = letzte ? letzte.begriffe : glossarImText(text, qs);
    if (begriffe.length) {
      const fehlend = new Set(letzte ? letzte.fehlend : []);
      const box = el("div", "hinweis-block chips");
      box.append(el("span", "hinweis-titel", "📚 Glossar"));
      for (const b of begriffe.slice(0, 30)) {
        const fehlt = fehlend.has(b.id);
        const chip = knopf("chip" + (fehlt ? " warnung" : ""), "", "", () => kopiere(b[zs]));
        if (b.art === "name" || b[qs] === b[zs]) chip.append("👤 ", el("b", "", b[zs]), fehlt ? " ⚠" : "");   // Name: bleibt
        else chip.append(el("span", "", b[qs]), " → ", el("b", "", b[zs]), fehlt ? " ⚠" : "");
        chip.title = (fehlt ? "Der Übersetzer hat hier ein anderes Wort benutzt – bitte prüfen. " : "") +
          "Klick kopiert „" + b[zs] + "“" + (b.notiz ? "\n" + b.notiz : "");
        box.append(chip);
      }
      hinweise.append(box);
    }
  }

  if (bibelZitate.length && text) {
    const box = el("div", "hinweis-block");
    box.append(el("div", "hinweis-titel", "📖 Bibelvers im Text erkannt"));
    for (const z of bibelZitate) {
      const stelle = zs === "de" ? z.stelle_de : z.stelle_ro;
      const zeile = el("div", "bibel-fund");
      const kopf = el("div", "bibel-fund-kopf");
      kopf.append(el("b", "", stelle + (z.sicherheit < 0.8 ? " (vermutlich)" : "")),
        knopf("mini", "⧉", "Bibeltext kopieren", () => kopiere(z[zs] + " (" + stelle + ")")),
        knopf("link", "ganzes Kapitel", "In der Bibel zeigen", () => { zeigeReiter("bibel"); zeigeStelle(z.stelle_ro); }));
      const t = el("div", "bibel-fund-text", z[zs]);
      t.lang = zs;
      t.title = "Erkannt in: „" + z.ausschnitt + "“";
      zeile.append(kopf, t);
      box.append(zeile);
    }
    hinweise.append(box);
  }
}

function glossarKarte(e, zs) {
  const qs = anderes(zs);
  const karte = el("div", "glossar-karte");
  const paar = el("div", "paar");
  paar.append(el("span", "", e[qs]), el("span", "pfeil", " → "), el("b", "", e[zs]));
  const knoepfe = el("span", "karte-knoepfe");
  knoepfe.append(knopf("mini", "⧉", "„" + e[zs] + "“ kopieren", () => kopiere(e[zs])),
    knopf("mini", "✎", "Bearbeiten", () => oeffneGlossar(null, e)));
  karte.append(paar, knoepfe);
  if (e.notiz || e.bibelstelle) {
    const extra = el("div", "klein");
    if (e.bibelstelle) extra.append(knopf("link", "📖 " + e.bibelstelle, "In der Bibel zeigen",
      () => { zeigeReiter("bibel"); zeigeStelle(e.bibelstelle); }), " ");
    if (e.notiz) extra.append(e.notiz);
    karte.append(extra);
  }
  return karte;
}

// ---- Wort unter der Maus: Bedeutung im Satz + Glossar (im Original und in der Übersetzung)

const tipp = el("div", "wort-tipp");
tipp.hidden = true;
tipp.setAttribute("role", "tooltip");
document.body.append(tipp);
const wortCache = new Map();
let tippTimer2 = null, tippWort = null, tippAbbruch = null;

// Textarea: unsichtbare Kopie mit gleichem Umbruch, damit man die Stelle unter der Maus findet
const spiegel = el("div", "spiegel");
document.body.append(spiegel);
function spiegleQuelle() {
  const st = getComputedStyle(quelle);
  const r = quelle.getBoundingClientRect();
  const bl = parseFloat(st.borderLeftWidth), bt = parseFloat(st.borderTopWidth);
  for (const k of ["fontFamily", "fontSize", "fontWeight", "lineHeight", "letterSpacing", "wordSpacing", "tabSize",
    "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "textIndent", "fontVariantLigatures"]) spiegel.style[k] = st[k];
  Object.assign(spiegel.style, {
    left: r.left + bl + scrollX + "px", top: r.top + bt + scrollY + "px",
    width: quelle.clientWidth + "px", height: quelle.clientHeight + "px",
  });
  spiegel.textContent = quelle.value + "​";
  spiegel.scrollTop = quelle.scrollTop;
}
function stelleImElement(box, x, y) {
  let knoten, offset;
  if (document.caretPositionFromPoint) {
    const c = document.caretPositionFromPoint(x, y);
    if (!c) return null;
    knoten = c.offsetNode; offset = c.offset;
  } else if (document.caretRangeFromPoint) {
    const c = document.caretRangeFromPoint(x, y);
    if (!c) return null;
    knoten = c.startContainer; offset = c.startOffset;
  } else return null;
  if (!box.contains(knoten) || knoten.nodeType !== Node.TEXT_NODE) return null;
  const rg = document.createRange();
  rg.setStart(box, 0);
  rg.setEnd(knoten, offset);
  return rg.toString().length;
}
const WORT_ZEICHEN = /[\p{L}\p{N}]/u;
function wortUndSatz(text, pos) {
  let a = pos, b = pos;
  while (a > 0 && WORT_ZEICHEN.test(text[a - 1])) a--;
  while (b < text.length && WORT_ZEICHEN.test(text[b])) b++;
  if (a === b) return null;
  let sa = a, sb = b;
  while (sa > 0 && !/[.!?\n]/.test(text[sa - 1]) && a - sa < 250) sa--;
  while (sb < text.length && !/[.!?\n]/.test(text[sb]) && sb - b < 250) sb++;
  if (sb < text.length && text[sb] !== "\n") sb++;
  while (sa < a && /\s/.test(text[sa])) sa++;
  while (sb > b && /\s/.test(text[sb - 1])) sb--;
  return { wort: text.slice(a, b), von: a, bis: b, satz: text.slice(sa, sb), satzVon: sa };
}
function wortUnterMaus(e) {
  if (e.currentTarget === quelle) {
    if (!quelle.value.trim()) return null;
    spiegleQuelle();
    spiegel.style.pointerEvents = "auto";   // nur für die Abfrage kurz „anfassbar“
    const pos = stelleImElement(spiegel, e.clientX, e.clientY);
    spiegel.style.pointerEvents = "none";
    if (pos === null) return null;
    const w = wortUndSatz(quelle.value, pos);
    return w && Object.assign(w, { sprache: anderes(ziel) });
  }
  if (!letzte) return null;
  const pos = stelleImElement(ergebnis, e.clientX, e.clientY);
  if (pos === null) return null;
  const w = wortUndSatz(letzte.text, pos);
  return w && Object.assign(w, { sprache: letzte.ziel });
}
// Glossar-Einträge, die genau dieses Wort abdecken (auch mehrwortige: „Cina Domnului“)
function glossarZumWort(w) {
  const woerter = woerterMitPos(w.satz);
  const von = w.von - w.satzVon, bis = w.bis - w.satzVon;
  const treffer = glossar.filter((e) =>
    findeMuster(woerter, e._muster[w.sprache]).some((st) => st.von < bis && st.bis > von));
  return treffer.sort((x, y) => y[w.sprache].length - x[w.sprache].length).slice(0, 3);
}

function zeigeTipp(w, x, y) {
  const zs = anderes(w.sprache);
  tipp.textContent = "";
  const kopf = el("div", "tipp-kopf");
  kopf.append(el("b", "", w.wort), el("span", "klein", " · " + SPRACHNAME[w.sprache]));
  const bed = el("div", "tipp-bedeutung");
  const grund = el("div", "klein");
  tipp.append(kopf, bed, grund);
  const eintraege = glossarZumWort(w);
  for (const e of eintraege) {
    const g = el("div", "tipp-glossar");
    g.append("📚 ", el("span", "", e[w.sprache]), " → ", el("b", "", e[zs]), " ",
      knopf("mini", "✎", "Diesen Glossar-Eintrag ändern", () => { versteckeTipp(); glossarAusTipp(null, e); }));
    if (e.notiz) g.append(el("div", "klein", e.notiz));
    tipp.append(g);
  }
  const fuss = el("div", "tipp-fuss");
  fuss.append(knopf("knopf leise klein-knopf", "✎ Falsch? → Ins Glossar",
    "Festlegen, wie dieses Wort übersetzt werden soll", () => { versteckeTipp(); glossarAusTipp(w); }));
  tipp.append(fuss);
  const schluessel = [w.sprache, w.wort, w.satz].join("\u0001");
  const fuelle = (d) => {
    bed.textContent = "";
    bed.classList.toggle("leise", !d.uebersetzung);
    if (d.uebersetzung) bed.append("→ ", el("b", "", d.uebersetzung));
    else bed.append(d.fehler || "Keine Übersetzung.");
    grund.textContent = d.grundform ? "Grundform: " + d.grundform : "";
  };
  if (wortCache.has(schluessel)) fuelle(wortCache.get(schluessel));
  else {
    bed.classList.add("leise");
    bed.textContent = "→ …";
    if (tippAbbruch) tippAbbruch.abort();
    const ab = (tippAbbruch = new AbortController());
    fetch("/api/wort", {
      method: "POST", headers: { "Content-Type": "application/json" }, signal: ab.signal,
      body: JSON.stringify({ wort: w.wort, satz: w.satz, sprache: w.sprache }),
    }).then((a) => a.json()).then((d) => {
      if (!d.fehler) wortCache.set(schluessel, d);
      if (tippWort === schluessel) fuelle(d);
    }).catch(() => {});
  }
  tippWort = schluessel;
  tipp.hidden = false;
  const breite = tipp.offsetWidth, hoehe = tipp.offsetHeight;
  let links = Math.min(x + 12, innerWidth - breite - 8);
  let oben = y + 22;
  if (oben + hoehe > innerHeight - 8) oben = y - hoehe - 12;
  tipp.style.left = Math.max(8, links) + scrollX + "px";
  tipp.style.top = Math.max(8, oben) + scrollY + "px";
}
function versteckeTipp() {
  clearTimeout(tippTimer2);
  clearTimeout(tippWeg);
  tipp.hidden = true;
  tippWort = null;
}
// Kurz warten, damit man mit der Maus ins Kärtchen fahren und dort klicken kann
let tippWeg = null;
function versteckeBald() {
  clearTimeout(tippTimer2);
  clearTimeout(tippWeg);
  tippWeg = setTimeout(versteckeTipp, 300);
}
tipp.addEventListener("mouseenter", () => clearTimeout(tippWeg));
tipp.addEventListener("mouseleave", versteckeBald);

// Aus dem Kärtchen ins Glossar: im Original → Wort genau so (dann wird es erzwungen);
// in der Übersetzung → das passende Original-Wort aus der Rückübersetzung vorschlagen.
let nachSpeichernNeu = false;
function glossarAusTipp(w, eintrag) {
  nachSpeichernNeu = !!(quelle.value.trim() && letzte);
  if (eintrag) return oeffneGlossar(null, eintrag);
  const d = wortCache.get([w.sprache, w.wort, w.satz].join("\u0001")) || {};
  const ausErgebnis = letzte && w.sprache === letzte.ziel && w.ausErgebnis;
  const qs = ausErgebnis ? letzte.quelle : w.sprache;
  const zs = anderes(qs);
  const vorgabe = ausErgebnis
    ? { [qs]: d.uebersetzung || "", [zs]: w.wort }
    : { [qs]: w.wort, [zs]: d.uebersetzung || "" };
  oeffneGlossar(vorgabe, null, zs);
}
for (const box of [quelle, ergebnis]) {
  box.addEventListener("mousemove", (e) => {
    if (e.buttons) return versteckeTipp();        // beim Markieren nicht stören
    clearTimeout(tippTimer2);
    clearTimeout(tippWeg);
    const x = e.clientX, y = e.clientY, ziel_ = e.currentTarget;
    tippTimer2 = setTimeout(() => {
      const w = wortUnterMaus({ currentTarget: ziel_, clientX: x, clientY: y });
      if (!w) return versteckeBald();
      w.ausErgebnis = ziel_ === ergebnis;
      const schluessel = [w.sprache, w.wort, w.satz].join("\u0001");
      if (schluessel === tippWort && !tipp.hidden) return;
      zeigeTipp(w, x, y);
    }, 350);
  });
  box.addEventListener("mouseleave", versteckeBald);
  box.addEventListener("scroll", versteckeTipp);
}
quelle.addEventListener("keydown", versteckeTipp);
// Enter übersetzt sofort, Umschalt+Enter macht eine neue Zeile (Strg+Enter geht weiterhin)
quelle.enterKeyHint = "go";
quelle.addEventListener("keydown", (ev) => {
  if (ev.key !== "Enter" || ev.shiftKey || ev.ctrlKey || ev.metaKey || ev.altKey || ev.isComposing) return;
  ev.preventDefault();
  uebersetze();
});

// ---- Markiertes Wort aus Original + Übersetzung ins Glossar

let auswahlQuelle = "", auswahlErgebnis = "";
document.addEventListener("selectionchange", () => {
  if (document.activeElement === quelle) {
    const t = quelle.value.slice(quelle.selectionStart, quelle.selectionEnd).trim();
    if (t) auswahlQuelle = t;
    return;
  }
  const sel = getSelection();
  if (sel && sel.rangeCount && ergebnis.contains(sel.anchorNode) && letzte) {
    const t = sel.toString().trim();
    if (t) auswahlErgebnis = t;
  }
});
$("#ins-glossar").addEventListener("click", () => {
  const qs = letzte ? letzte.quelle : anderes(ziel);
  const vorgabe = {};
  if (auswahlQuelle) vorgabe[qs] = auswahlQuelle.slice(0, 300);
  if (auswahlErgebnis) vorgabe[anderes(qs)] = auswahlErgebnis.slice(0, 300);
  if (!auswahlQuelle && !auswahlErgebnis && quelle.value.trim().split(/\s+/).length <= 4) {
    vorgabe[qs] = quelle.value.trim();
    if (letzte) vorgabe[anderes(qs)] = letzte.text;
  }
  oeffneGlossar(vorgabe);
});

// ================================================================== Lieder

// Übersetzung als Strom (gleiche Schnittstelle wie oben) → fertig-Objekt
async function uebersetzeStrom(text, zielSprache, signal, beiStueck, beiMeldung) {
  const antwort = await fetch("/api/translate", {
    method: "POST", headers: { "Content-Type": "application/json" }, signal,
    body: JSON.stringify({ text, ziel: zielSprache, von_hand: true }),
  });
  const leser = antwort.body.getReader();
  const dec = new TextDecoder();
  let puffer = "";
  for (;;) {
    const { value, done } = await leser.read();
    if (done) break;
    puffer += dec.decode(value, { stream: true });
    let i;
    while ((i = puffer.indexOf("\n")) >= 0) {
      const zeile = puffer.slice(0, i).trim();
      puffer = puffer.slice(i + 1);
      if (!zeile) continue;
      const d = JSON.parse(zeile);
      if (d.stueck !== undefined) beiStueck(d.stueck);
      if (d.modell) beiMeldung("Übersetzt von: " + d.modell + " …");
      if (d.nachbessern) beiMeldung("Setze Glossar-Wörter ein: " + d.nachbessern.join(", ") + " …");
      if (d.fehler) throw new Error(d.fehler);
      if (d.fertig) return d.fertig;
    }
  }
  throw new Error("Die Übersetzung wurde unterbrochen. Bitte nochmal versuchen.");
}

const liedListe = $("#lied-liste");
const liedRo = $("#lied-ro"), liedTitel = $("#lied-titel"), strophenBox = $("#lied-strophen");
let lied = null;            // aktuelles Lied {id?, rc_id?, quelle_id?, url?, titel, autor, ro, de, status}
let liedLaeuft = null;
let speicherTimer = null;
// Liederseiten: werden getrennt abgefragt, damit eine langsame Seite die andere nicht aufhält
const QUELLEN = { rc: "Resurse Creștine", vc: "Versuri Creștine" };
let online = {};             // {rc: {treffer, fehler, laeuft}, vc: …}
let suchNummer = 0;
const qidVon = (l) => l.rc_id || l.quelle_id || "";

const STROPHEN_TRENNER = /\n\s*\n/;
const strophen = (t) => (t || "").trim().split(STROPHEN_TRENNER).map((x) => x.trim()).filter(Boolean);

function liedEintrag(titel, unter, aktiv, aktion) {
  const b = el("button", "lied-eintrag");
  b.type = "button";
  b.append(el("span", "", titel));
  if (unter) b.append(el("span", "klein", unter));
  if (aktiv) b.setAttribute("aria-current", "true");
  b.addEventListener("click", aktion);
  return b;
}
const statusText = (l) => (!l.de ? "noch nicht übersetzt" : l.status === "geprueft" ? "✓ geprüft" : "✎ Entwurf – noch prüfen");

async function zeigeLiedListe() {
  const q = $("#lied-suche").value.trim();
  let meine = [];
  try { meine = await api("/api/lieder?q=" + encodeURIComponent(q)); } catch (e) { toast(e.message); }
  liedListe.textContent = "";
  liedListe.append(el("h3", "", "Meine Lieder (" + meine.length + ")"));
  if (!meine.length) liedListe.append(el("p", "leise klein", q ? "Nichts gefunden." : "Noch keine gespeichert."));
  for (const l of meine.slice(0, 200)) {
    liedListe.append(liedEintrag(l.titel, statusText(l) + (l.autor ? " · " + l.autor : ""),
      lied && lied.id === l.id, () => oeffneLied(l)));
  }
  const gespeichert = new Set(meine.map(qidVon).filter(Boolean));
  for (const [k, name] of Object.entries(QUELLEN)) {
    const o = online[k];
    if (!o) continue;
    liedListe.append(el("h3", "", name + (o.laeuft ? " …" : " (" + o.treffer.length + ")")));
    if (o.laeuft) liedListe.append(el("p", "leise klein", k === "vc" && $("#lied-art").value === "continut"
      ? "Sucht im Liedtext – das dauert dort bis zu einer Minute …" : "Sucht …"));
    if (o.fehler) liedListe.append(el("p", "hinweis fehler", o.fehler));
    for (const t of o.treffer) {
      liedListe.append(liedEintrag(t.titel, [t.autor, gespeichert.has(t.qid) && "in „Meine Lieder“"].filter(Boolean).join(" · "),
        lied && qidVon(lied) === t.qid, () => ladeOnlineLied(t.qid)));
    }
  }
  if (Object.keys(online).length && Object.values(online).every((o) => !o.laeuft)) {
    // Nirgends das Richtige? Weitere Wege – bevor man ein Lied abtippen muss
    const q2 = $("#lied-suche").value.trim();
    const weiter = el("div", "lied-weiter klein");
    const mel = el("a", "knopf leise", "melodia.ro ↗");
    mel.href = "https://melodia.ro/cantari?q=" + encodeURIComponent(q2);
    mel.target = "_blank"; mel.rel = "noopener noreferrer";
    mel.title = "Dort suchen (viele Lieder aus der Harfa). Den Link des Liedes dann oben ins Suchfeld einfügen.";
    weiter.append("Nicht dabei? Suchen bei ", mel, el("br"),
      "Link eines Liedes (melodia.ro, Resurse Creștine, Versuri Creștine) oben einfügen und Enter – es wird geholt.");
    liedListe.append(weiter);
  }
}
let liedSuchTimer;
$("#lied-suche").addEventListener("input", () => {
  clearTimeout(liedSuchTimer);
  if (/^https?:\/\//.test($("#lied-suche").value.trim())) return;   // Link: erst bei Enter holen
  online = {}; suchNummer++;
  liedSuchTimer = setTimeout(zeigeLiedListe, 200);
});
$("#lieder-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const q = $("#lied-suche").value.trim();
  if (/^https?:\/\//.test(q)) return ladeLiedVonLink(q);
  if (q.length < 2) return zeigeLiedListe();
  const nr = ++suchNummer;
  const art = $("#lied-art").value;
  online = {};
  for (const k of Object.keys(QUELLEN)) online[k] = { treffer: [], fehler: "", laeuft: true };
  zeigeLiedListe();
  await Promise.all(Object.keys(QUELLEN).map(async (k) => {
    const o = { treffer: [], fehler: "", laeuft: false };
    try {
      o.treffer = await api("/api/lieder/online?q=" + encodeURIComponent(q) + "&art=" + art + "&quelle=" + k);
      if (!o.treffer.length) o.fehler = "Dort nichts gefunden." + (art === "titlu" ? " Vielleicht „im Liedtext“ suchen?" : "");
    } catch (e) { o.fehler = e.message; }
    if (nr !== suchNummer) return;      // inzwischen neu gesucht
    online[k] = o;
    zeigeLiedListe();
  }));
});
async function ladeLiedVonLink(url) {
  liedListe.prepend(el("p", "leise klein", "Hole das Lied …"));
  try {
    const l = await api("/api/lieder/link?url=" + encodeURIComponent(url));
    $("#lied-suche").value = "";
    online = {};
    const da = (await api("/api/lieder")).find((x) => qidVon(x) === qidVon(l));
    oeffneLied(da || l, !da);
  } catch (e) { toast(e.message); zeigeLiedListe(); }
}

// ---- Anzeige: Strophe für Strophe, rechts direkt bearbeitbar
function wachse(t) { t.style.height = "auto"; t.style.height = t.scrollHeight + 2 + "px"; }
function zeigeStrophen() {
  const ro = strophen(lied.ro), de = strophen(lied.de);
  strophenBox.textContent = "";
  aktStrophe = -1;
  if (!lied.ro.trim()) return;
  strophenBox.append(el("div", "lied-spalte-titel titel-ro", NUR_LESEN ? "Rumänisch" : "Rumänisch – falls unsauber übernommen, hier korrigieren"),
    el("div", "lied-spalte-titel titel-de", NUR_LESEN ? "Deutsch" : "Deutsch – direkt hier korrigieren"));
  // Gleich viele Strophen → nebeneinander; sonst alles in einem Block
  const gepaart = de.length === ro.length || !de.length;
  const paare = gepaart ? ro.map((r, i) => [r, de[i] || ""]) : [[ro.join("\n\n"), de.join("\n\n")]];
  paare.forEach(([r, d], i) => {
    const zelle = el("div", "strophe-ro");
    zelle.dataset.i = i;
    if (NUR_LESEN) zelle.textContent = r;
    else {
      const rt = el("textarea", "strophe-ro-text kein-esc");
      rt.value = r;
      rt.lang = "ro";
      rt.spellcheck = false;
      rt.rows = 1;
      rt.setAttribute("aria-label", "Rumänisch, Strophe " + (i + 1));
      rt.addEventListener("input", () => { wachse(rt); liedGeaendert(); });
      zelle.append(rt);
      if (gepaart && ro.length > 1) {
        const weg = el("button", "strophe-weg", "🗑");
        weg.type = "button";
        weg.title = "Diese Strophe löschen (Rumänisch und Deutsch) – z. B. Werbung oder doppelt übernommener Text";
        weg.addEventListener("click", () => loescheStrophe(i));
        zelle.append(weg);
      }
      requestAnimationFrame(() => wachse(rt));
    }
    const t = el("textarea", "strophe-de kein-esc");
    t.dataset.i = i;
    t.value = d;
    t.lang = "de";
    t.spellcheck = false;
    t.rows = 1;
    t.readOnly = NUR_LESEN;
    t.setAttribute("aria-label", "Deutsch, Strophe " + (i + 1));
    t.addEventListener("input", () => { wachse(t); liedGeaendert(); });
    strophenBox.append(zelle, t);
    requestAnimationFrame(() => wachse(t));
  });
}
// Rumänisch aus den Strophen-Feldern (nur wenn sie bearbeitbar angezeigt werden)
const roFelder = () => [...strophenBox.querySelectorAll(".strophe-ro-text")];
function uebernimmRo() {
  if ($("#lied-roh").hidden && roFelder().length) lied.ro = roFelder().map((t) => t.value.trim()).filter(Boolean).join("\n\n");
}
function loescheStrophe(i) {
  uebernimmRo();
  if (strophenBox.querySelector(".strophe-de")) lied.de = deAusStrophen();
  const ro = strophen(lied.ro), de = strophen(lied.de);
  if (ro.length < 2) return;
  const dieses = lied, vorher = { ro: lied.ro, de: lied.de };
  const mitDeutsch = de.length === ro.length;
  ro.splice(i, 1);
  if (mitDeutsch) de.splice(i, 1);
  lied.ro = ro.join("\n\n");
  if (mitDeutsch) lied.de = de.join("\n\n");
  zeigeStrophen();
  liedSpeichern();
  toast("Strophe " + (i + 1) + " gelöscht.", "↩ Rückgängig", () => {
    if (lied !== dieses) return toast("Das Lied ist nicht mehr offen.");
    lied.ro = vorher.ro; lied.de = vorher.de;
    zeigeStrophen();
    liedSpeichern();
  });
}

// ---- Von Strophe zu Strophe: Strg+↑/↓ überall, ↑/↓ · Bild↑/↓ außerhalb der Felder (auch mit Präsentations-Fernbedienung),
// im Textfeld ↑ in der ersten / ↓ in der letzten Zeile
let aktStrophe = -1;
const strophenPaare = () => [...strophenBox.querySelectorAll(".strophe-de")]
  .map((de) => ({ de, ro: strophenBox.querySelector('.strophe-ro[data-i="' + de.dataset.i + '"]') }));
function markiereStrophe(i, scrollen) {
  const paare = strophenPaare();
  if (!paare.length) return null;
  aktStrophe = Math.max(0, Math.min(paare.length - 1, i));
  paare.forEach((p, j) => { p.de.classList.toggle("aktuell", j === aktStrophe); p.ro?.classList.toggle("aktuell", j === aktStrophe); });
  const p = paare[aktStrophe];
  if (scrollen) (roZu || liedAnsicht === "block" || !p.ro ? p.de : p.ro).scrollIntoView({ block: roZu ? "center" : "start", behavior: "smooth" });
  return p;
}
function springeStrophe(schritt) {
  if ($("#lied-ansicht").hidden || !strophenBox.querySelector(".strophe-de")) return false;
  const f = document.activeElement;
  const imFeld = strophenBox.contains(f) && f.tagName === "TEXTAREA";
  const von = imFeld ? Number((f.closest(".strophe-ro") || f).dataset.i) : aktStrophe;
  const p = markiereStrophe(von < 0 ? (schritt > 0 ? 0 : Infinity) : von + schritt, true);
  if (p && imFeld) (f.classList.contains("strophe-ro-text") && p.ro?.querySelector("textarea") || p.de).focus({ preventScroll: true });
  return true;
}
strophenBox.addEventListener("focusin", (ev) => {
  const z = ev.target.closest(".strophe-ro, .strophe-de");
  if (z) markiereStrophe(Number(z.dataset.i), false);
});
strophenBox.addEventListener("keydown", (ev) => {
  const t = ev.target;
  if (t.tagName !== "TEXTAREA" || ev.ctrlKey || ev.metaKey || ev.altKey || ev.shiftKey) return;
  if (ev.key !== "ArrowUp" && ev.key !== "ArrowDown") return;
  const hoch = ev.key === "ArrowUp";
  if (hoch ? t.value.slice(0, t.selectionStart).includes("\n") : t.value.slice(t.selectionEnd).includes("\n")) return;
  const felder = [...strophenBox.querySelectorAll(t.classList.contains("strophe-de") ? ".strophe-de" : ".strophe-ro-text")];
  const n = felder[felder.indexOf(t) + (hoch ? -1 : 1)];
  if (!n) return;
  ev.preventDefault();
  n.focus();
  const pos = hoch ? n.value.length : 0;
  n.setSelectionRange(pos, pos);
  n.scrollIntoView({ block: "nearest", behavior: "smooth" });
});
document.addEventListener("keydown", (ev) => {
  if (aktuellerReiter() !== "lieder" || ev.ctrlKey || ev.metaKey || ev.altKey || ev.shiftKey) return;
  if (document.querySelector("dialog[open]") || !mehrMenue.hidden) return;
  const f = document.activeElement;
  if (f && ["INPUT", "TEXTAREA", "SELECT"].includes(f.tagName)) return;
  const schritt = { ArrowUp: -1, ArrowLeft: -1, PageUp: -1, ArrowDown: 1, ArrowRight: 1, PageDown: 1 }[ev.key];
  if (schritt && springeStrophe(schritt)) ev.preventDefault();
});
// Anzeige-Art und Einklappen (bleibt auf diesem Gerät gespeichert)
let liedAnsicht = "neben", roZu = false;
try { liedAnsicht = localStorage.getItem("liedAnsicht") || (matchMedia("(max-width: 900px)").matches ? "versetzt" : "neben"); roZu = localStorage.getItem("roZu") === "1"; } catch (e) { /* egal */ }
function setzeLiedAnsicht(ansicht, zu) {
  liedAnsicht = ansicht; roZu = zu;
  try { localStorage.setItem("liedAnsicht", ansicht); localStorage.setItem("roZu", zu ? "1" : "0"); } catch (e) { /* egal */ }
  // Auf schmalen Bildschirmen gibt es kein „Nebeneinander“ – dann strophenweise
  const wirklich = ansicht === "neben" && matchMedia("(max-width: 900px)").matches ? "versetzt" : ansicht;
  strophenBox.classList.remove("ansicht-neben", "ansicht-versetzt", "ansicht-block");
  strophenBox.classList.add("ansicht-" + wirklich);
  strophenBox.classList.toggle("ro-zu", zu);
  for (const k of document.querySelectorAll("[data-ansicht]")) k.setAttribute("aria-pressed", String(k.dataset.ansicht === wirklich));
  $("#ro-klappen").setAttribute("aria-pressed", String(zu));
  $("#ro-klappen").textContent = zu ? "▸ Rumänisch einblenden" : "▾ Rumänisch ausblenden";
  requestAnimationFrame(() => strophenBox.querySelectorAll(".strophe-de, .strophe-ro-text").forEach(wachse));
}
for (const k of document.querySelectorAll("[data-ansicht]")) k.addEventListener("click", () => setzeLiedAnsicht(k.dataset.ansicht, roZu));
$("#ro-klappen").addEventListener("click", () => setzeLiedAnsicht(liedAnsicht, !roZu));
setzeLiedAnsicht(liedAnsicht, roZu);
$("#lied-zurueck").addEventListener("click", async () => { await liedSofortSpeichern(); $("#lieder-felder").classList.remove("lied-offen"); });

function deAusStrophen() {
  return [...strophenBox.querySelectorAll(".strophe-de")].map((t) => t.value.trim()).filter(Boolean).join("\n\n");
}
function zeigeStatus(text) {
  const st = $("#lied-status");
  st.className = "lied-status " + (lied.status === "geprueft" ? "geprueft" : "entwurf");
  st.textContent = !lied.de ? "" : lied.status === "geprueft" ? "✓ geprüft" : "✎ Entwurf";
  st.hidden = !lied.de;
  if (text !== undefined) $("#lied-motor").textContent = text;
}

// ---- Automatisch speichern (kurz nach jeder Änderung)
function liedGeaendert() {
  clearTimeout(speicherTimer);
  $("#lied-motor").textContent = "Änderungen werden gespeichert …";
  speicherTimer = setTimeout(liedSpeichern, 1200);
}
async function liedSpeichern(status) {
  clearTimeout(speicherTimer);
  if (!lied) return;
  if (NUR_LESEN) { speicherTimer = null; $("#lied-motor").textContent = "Nur ansehen – gespeichert wird am Übersetzer-Laptop."; return; }
  if (!$("#lied-roh").hidden) lied.ro = liedRo.value;
  else if (strophenBox.querySelector(".strophe-de")) { lied.de = deAusStrophen(); uebernimmRo(); }
  lied.titel = liedTitel.value;
  if (status) lied.status = status;
  if (!lied.ro.trim()) return;
  try {
    const neu = await api("/api/lieder", lied);
    lied.id = neu.id;
    lied.titel = neu.titel;
    if (document.activeElement !== liedTitel) liedTitel.value = neu.titel;
    $("#lied-loeschen").hidden = false;
    zeigeStatus("Automatisch gespeichert " + new Date().toLocaleTimeString("de", { hour: "2-digit", minute: "2-digit" }) + " ✓");
    zeigeLiedListe();
  } catch (e) {
    $("#lied-motor").textContent = "⚠ Nicht gespeichert: " + e.message;
  }
}
// Beim Wechseln oder Schließen nichts verlieren
async function liedSofortSpeichern() {
  if (speicherTimer) { clearTimeout(speicherTimer); speicherTimer = null; await liedSpeichern(); }
}
addEventListener("beforeunload", (ev) => { if (speicherTimer) { liedSpeichern(); ev.preventDefault(); } });

async function oeffneLied(l, uebersetzen) {
  await liedSofortSpeichern();
  if (liedLaeuft) liedLaeuft.abort();
  lied = { titel: "", autor: "", ro: "", de: "", status: "entwurf", ...l };
  $("#lied-loeschen-frage").hidden = true;
  liedTitel.value = lied.titel;
  liedTitel.readOnly = NUR_LESEN;
  $("#lied-autor").textContent = lied.autor ? "– " + lied.autor : "";
  const q = $("#lied-quelle");
  const url = lied.url || (lied.rc_id ? "https://www.resursecrestine.ro/cantece/" + lied.rc_id : "");
  q.hidden = !url;
  if (url) {
    q.href = url;
    q.textContent = (/versuricrestine/.test(url) ? "Versuri Creștine" : /melodia/.test(url) ? "melodia.ro" : "Resurse Creștine") + " ↗";
  }
  $("#lied-loeschen").hidden = !lied.id;
  const roh = !lied.ro.trim();
  $("#lied-roh").hidden = !roh;
  liedRo.value = lied.ro;
  zeigeStrophen();
  zeigeStatus(lied.id ? "Gespeichert in „Meine Lieder“" : "");
  $("#lied-ansicht").hidden = false;
  $("#lied-leer").hidden = true;
  $("#lieder-felder").classList.add("lied-offen");
  zeigeLiedListe();
  if (roh) liedRo.focus();
  if (uebersetzen && lied.ro.trim() && !lied.de.trim()) liedUebersetzen();
}
async function ladeOnlineLied(qid) {
  try {   // schon gespeichert? Dann die eigene (korrigierte) Fassung zeigen
    const meine = await api("/api/lieder");
    const da = meine.find((l) => qidVon(l) === qid);
    if (da) return oeffneLied(da);
  } catch (e) { /* weiter mit online */ }
  try {
    oeffneLied(await api("/api/lieder/online/" + encodeURIComponent(qid)), true);
  } catch (e) { toast(e.message); }
}
$("#lied-neu").addEventListener("click", () => oeffneLied({}));
// „⋯ Mehr“: selten gebrauchte Aktionen (Original bearbeiten, Löschen) – nicht dauernd im Blick
const mehrMenue = $("#lied-mehr-menue");
function mehrAuf(auf) {
  mehrMenue.hidden = !auf;
  $("#lied-mehr").setAttribute("aria-expanded", String(auf));
  if (auf) mehrMenue.querySelector("button").focus();
}
$("#lied-mehr").addEventListener("click", (ev) => { ev.stopPropagation(); mehrAuf(mehrMenue.hidden); });
document.addEventListener("click", (ev) => { if (!mehrMenue.contains(ev.target)) mehrMenue.hidden = true; });
mehrMenue.addEventListener("click", () => mehrAuf(false));
mehrMenue.addEventListener("keydown", (ev) => {
  const p = [...mehrMenue.querySelectorAll("button")], i = p.indexOf(document.activeElement);
  if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { ev.preventDefault(); p[(i + (ev.key === "ArrowDown" ? 1 : -1) + p.length) % p.length].focus(); }
  if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); mehrAuf(false); $("#lied-mehr").focus(); }
});
$("#lied-original").addEventListener("click", () => {
  if (!lied) return;
  const roh = $("#lied-roh");
  if (roh.hidden) {                    // Original bearbeiten
    if (strophenBox.querySelector(".strophe-de")) { lied.de = deAusStrophen(); uebernimmRo(); }
    roh.hidden = false;
    strophenBox.textContent = "";
    liedRo.value = lied.ro;
    liedRo.focus();
  } else {                             // zurück zur Strophen-Ansicht
    lied.ro = liedRo.value;
    roh.hidden = true;
    zeigeStrophen();
    liedSpeichern();
  }
});
liedRo.addEventListener("input", liedGeaendert);
liedTitel.addEventListener("input", liedGeaendert);

async function liedUebersetzen() {
  if (!lied) return;
  if (!$("#lied-roh").hidden) { lied.ro = liedRo.value; } else uebernimmRo();
  const text = lied.ro.trim();
  if (!text) return liedRo.focus();
  const bisher = strophenBox.querySelector(".strophe-de") ? deAusStrophen() : lied.de;
  if (bisher.trim() && !confirm(lied.status === "geprueft"
    ? "Dieses Lied ist schon geprüft. Wirklich neu übersetzen? Die jetzige Fassung bleibt in der Tagessicherung."
    : "Neu übersetzen? Deine Korrekturen an der deutschen Fassung werden ersetzt.")) return;
  await liedSofortSpeichern();
  if (liedLaeuft) liedLaeuft.abort();
  const steuerung = (liedLaeuft = new AbortController());
  const knopfL = $("#lied-uebersetzen");
  knopfL.disabled = true;
  $("#lied-roh").hidden = true;
  lied.de = "";
  lied.status = "entwurf";
  zeigeStrophen();
  zeigeStatus("Übersetze …");
  let roh = "";
  const felder = () => [...strophenBox.querySelectorAll(".strophe-de")];
  try {
    const fertig = await uebersetzeStrom(text, "de", steuerung.signal, (t) => {
      roh += t;                         // während des Entstehens Strophe für Strophe einfüllen
      const teile = roh.split(STROPHEN_TRENNER), f = felder();
      if (!f.length) return;
      f.forEach((z, i) => {
        const wert = i < f.length - 1 ? teile[i] || "" : teile.slice(i).join("\n\n");  // Überzähliges ins letzte Feld
        if (z.value !== wert.trim()) { z.value = wert.trim(); wachse(z); }
      });
    }, (m) => { $("#lied-motor").textContent = m; });
    lied.de = fertig.text;
    zeigeStrophen();
    await liedSpeichern();             // Übersetzung sofort sichern
    zeigeStatus("Übersetzt von: " + fertig.motor + (fertig.fehlend.length ? " · ⚠ Glossar-Wort fehlt" : "") +
      " · automatisch gespeichert – rechts korrigieren, dann „✓ Passt so“");
  } catch (e) {
    if (e.name !== "AbortError") $("#lied-motor").textContent = e.message;
  } finally {
    if (liedLaeuft === steuerung) liedLaeuft = null;
    knopfL.disabled = false;
  }
}
$("#lied-uebersetzen").addEventListener("click", liedUebersetzen);
$("#lied-kopieren").addEventListener("click", () => {
  const t = strophenBox.querySelector(".strophe-de") ? deAusStrophen() : lied && lied.de;
  if (t && t.trim()) kopiere(t);
});
$("#lied-geprueft").addEventListener("click", async () => {
  if (!lied || !(deAusStrophen() || lied.de).trim()) return toast("Erst übersetzen.");
  await liedSpeichern("geprueft");
  toast("„" + lied.titel + "“ ist geprüft ✓");
});
// Löschen (im „⋯ Mehr“-Menü): erst nachfragen, danach „Rückgängig“ – und alles landet im Papierkorb
$("#lied-loeschen").addEventListener("click", () => {
  if (!lied || !lied.id) return;
  $("#lied-loeschen-titel").textContent = lied.titel;
  $("#lied-loeschen-frage").hidden = false;
  $("#lied-loeschen-nein").focus();
});
$("#lied-loeschen-nein").addEventListener("click", () => { $("#lied-loeschen-frage").hidden = true; });
$("#lied-loeschen-ja").addEventListener("click", async () => {
  $("#lied-loeschen-frage").hidden = true;
  if (!lied || !lied.id) return;
  await liedSofortSpeichern();
  const weg = lied;
  try {
    await api("/api/lieder/" + weg.id, null, "DELETE");
    lied = null;
    $("#lied-ansicht").hidden = true;
    $("#lied-leer").hidden = false;
    $("#lieder-felder").classList.remove("lied-offen");
    zeigeLiedListe();
    toast("„" + weg.titel + "“ ist im Papierkorb (☰ Menü).", "↩ Rückgängig", async () => {
      try {
        const zurueck = await api("/api/lieder/" + weg.id + "/wiederherstellen", {});
        toast("„" + zurueck.titel + "“ ist wieder da ✓");
        oeffneLied(zurueck);
      } catch (e) { toast(e.message); }
    });
  } catch (e) { toast(e.message); }
});
zeigeLiedListe();

// ================================================================== Live (Zuhören → Text → Übersetzung)

const ZIEL_RATE = 16000;
const live = {
  an: false, strom: null, ctx: null, knoten: null, quelle: null,
  stueck: [], vorlauf: [], sprechend: false, stille: 0, sprache: 0, laenge: 0,
  rauschen: 0.004, schlange: [], arbeitet: false, abbruch: null,
};
const liveText = $("#live-text");

// Mikrofon-Samples (z. B. 48 kHz) → 16 kHz (Mittelwert über das Fenster, wirkt auch als Tiefpass)
function herunterrechnen(daten, rate) {
  const faktor = rate / ZIEL_RATE;
  const aus = new Float32Array(Math.floor(daten.length / faktor));
  for (let i = 0; i < aus.length; i++) {
    const von = Math.floor(i * faktor), bis = Math.min(daten.length, Math.floor((i + 1) * faktor));
    let summe = 0;
    for (let k = von; k < bis; k++) summe += daten[k];
    aus[i] = summe / Math.max(1, bis - von);
  }
  return aus;
}
function alsWav(teile) {
  const n = teile.reduce((a, t) => a + t.length, 0);
  const puffer = new ArrayBuffer(44 + n * 2), v = new DataView(puffer);
  const schreib = (o, t) => { for (let i = 0; i < t.length; i++) v.setUint8(o + i, t.charCodeAt(i)); };
  schreib(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); schreib(8, "WAVE"); schreib(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, ZIEL_RATE, true); v.setUint32(28, ZIEL_RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  schreib(36, "data"); v.setUint32(40, n * 2, true);
  let o = 44;
  for (const t of teile) for (let i = 0; i < t.length; i++, o += 2) v.setInt16(o, Math.max(-1, Math.min(1, t[i])) * 0x7fff, true);
  return new Blob([puffer], { type: "audio/wav" });
}

// Sprechpausen erkennen: Stück abschicken, wenn nach Sprache ~0,7 s Ruhe ist (oder nach 12 s)
function verarbeiteAudio(roh, rate) {
  const d = herunterrechnen(roh, rate);
  let summe = 0;
  for (let i = 0; i < d.length; i++) summe += d[i] * d[i];
  const rms = Math.sqrt(summe / Math.max(1, d.length));
  $("#live-pegel").style.width = Math.min(100, rms * 600) + "%";
  if (!live.sprechend) live.rauschen = live.rauschen * 0.95 + Math.min(rms, 0.05) * 0.05;   // Grundrauschen mitlernen
  const laut = rms > Math.max(0.012, live.rauschen * 3);
  const sek = d.length / ZIEL_RATE;
  if (laut) {
    if (!live.sprechend) { live.sprechend = true; live.stueck = [...live.vorlauf]; live.laenge = 0; live.sprache = 0; }
    live.stille = 0;
    live.sprache += sek;
  } else if (live.sprechend) live.stille += sek;
  if (live.sprechend) {
    live.stueck.push(d);
    live.laenge += sek;
    if ((live.stille > 0.7 && live.laenge > 1.2) || live.laenge > 12) {
      if (live.sprache > 0.4) schicke(live.stueck);
      live.sprechend = false;
      live.stueck = [];
    }
  }
  live.vorlauf.push(d);                                    // ~0,3 s vor dem ersten lauten Moment mitnehmen
  while (live.vorlauf.length > 4) live.vorlauf.shift();
}

function liveZeile() {
  liveText.querySelector(".leer")?.remove();
  const o = el("div", "live-orig"), u = el("div", "live-ueb wartet", "…");
  o.append(el("span", "live-zeit", new Date().toLocaleTimeString("de", { hour: "2-digit", minute: "2-digit", second: "2-digit" })), el("span", "", "…"));
  liveText.append(o, u);
  return { o: o.lastChild, u };
}
function nachUnten() {
  if (liveText.scrollHeight - liveText.scrollTop - liveText.clientHeight < 200) liveText.scrollTop = liveText.scrollHeight;
}
function schicke(teile) {
  const zeile = liveZeile();
  nachUnten();
  live.schlange.push({ wav: alsWav(teile), zeile });
  arbeite();
}
// Der Reihe nach: erkennen → übersetzen (Reihenfolge bleibt erhalten)
async function arbeite() {
  if (live.arbeitet) return;
  live.arbeitet = true;
  while (live.schlange.length) {
    const { wav, zeile } = live.schlange.shift();
    $("#live-status").textContent = live.an ? "Hört zu … (" + (live.schlange.length + 1) + " in Arbeit)" : "Arbeitet noch …";
    try {
      const sprache = $("#live-richtung").value;
      const antwort = await fetch("/api/hoeren?sprache=" + sprache, { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav });
      const d = await antwort.json();
      if (!antwort.ok) throw new Error(d.fehler || "Fehler " + antwort.status);
      if (!d.text) { zeile.o.parentElement.remove(); zeile.u.remove(); continue; }
      zeile.o.textContent = d.text;
      const von = d.sprache || (sprache === "auto" ? rateSprache(d.text) || "ro" : sprache);
      let roh = "";
      zeile.u.textContent = "";
      const fertig = await uebersetzeStrom(d.text, anderes(von), undefined,
        (t) => { roh += t; zeile.u.textContent = roh; zeile.u.classList.remove("wartet"); nachUnten(); }, () => {});
      zeile.u.textContent = fertig.text;
      zeile.u.classList.remove("wartet");
      nachUnten();
    } catch (e) {
      zeile.o.textContent = zeile.o.textContent === "…" ? "" : zeile.o.textContent;
      zeile.u.textContent = "⚠ " + e.message;
      zeile.u.classList.add("wartet");
      if (/nicht erreichbar|kein Spracherkennungs/.test(e.message)) { stoppeLive(); toast(e.message); }
    }
  }
  live.arbeitet = false;
  $("#live-status").textContent = live.an ? "Hört zu …" : "";
}

async function starteLive() {
  // Audio sofort beim Klick anlegen – sonst hält Firefox es an, wenn die Mikrofon-Frage etwas dauert
  const ctx = new AudioContext();
  try {
    const s = await api("/api/status");
    if (!s.hoeren) throw new Error("Erst unter ⚙ Einstellungen den Spracherkennungs-Server eintragen.");
    if (s.hoeren !== "bereit") throw new Error("Die Spracherkennung ist nicht erreichbar. Läuft „whisper-server“ auf dem Rechner?");
    const eingang = $("#live-eingang").value;
    live.strom = await navigator.mediaDevices.getUserMedia({
      audio: { deviceId: eingang ? { exact: eingang } : undefined,
               echoCancellation: false, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    });
    await ctx.resume();
    fuelleEingaenge();   // erst jetzt verrät der Browser die Namen der Geräte
  } catch (e) {
    ctx.close();
    return toast(e.name === "NotAllowedError" ? "Der Browser darf das Mikrofon nicht benutzen – oben links in der Adressleiste erlauben."
      : e.name === "NotFoundError" ? "Kein Mikrofon gefunden."
      : e.name === "OverconstrainedError" ? "Der gewählte Eingang ist nicht angeschlossen – unter „Eingang“ einen anderen wählen."
      : e.message);
  }
  live.ctx = ctx;
  live.quelle = live.ctx.createMediaStreamSource(live.strom);
  live.knoten = live.ctx.createScriptProcessor(4096, 1, 1);
  live.knoten.onaudioprocess = (ev) => verarbeiteAudio(ev.inputBuffer.getChannelData(0), live.ctx.sampleRate);
  live.quelle.connect(live.knoten);
  live.knoten.connect(live.ctx.destination);   // nötig, damit der Knoten läuft (gibt Stille aus)
  live.an = true;
  live.sprechend = false;
  live.vorlauf = [];
  $("#live-start").textContent = "■ Stopp";
  $("#live-start").classList.add("an");
  $("#live-status").textContent = "Hört zu …";
}
// Eingang (Mikrofon, USB-Soundkarte am Mischpult …) – wird pro Gerät im Browser gemerkt
function gemerkterEingang() { try { return localStorage.getItem("liveEingang") || ""; } catch (e) { return ""; } }
async function fuelleEingaenge() {
  const auswahl = $("#live-eingang");
  if (!navigator.mediaDevices?.enumerateDevices) { auswahl.hidden = true; return; }
  let geraete = [];
  try { geraete = (await navigator.mediaDevices.enumerateDevices()).filter((g) => g.kind === "audioinput"); } catch (e) { /* egal */ }
  const wahl = gemerkterEingang();
  auswahl.textContent = "";
  auswahl.append(new Option("Eingang: Standard", ""));
  geraete.filter((g) => g.deviceId && !["default", "communications"].includes(g.deviceId))
    .forEach((g, i) => auswahl.append(new Option("Eingang: " + (g.label || "Gerät " + (i + 1)), g.deviceId)));
  // Nicht angesteckt? Dann Standard zeigen, die Wahl aber behalten – kommt das Gerät wieder, ist sie zurück.
  auswahl.value = [...auswahl.options].some((o) => o.value === wahl) ? wahl : "";
}
$("#live-eingang").addEventListener("change", () => {
  try { localStorage.setItem("liveEingang", $("#live-eingang").value); } catch (e) { /* egal */ }
  if (live.an) { stoppeLive(); starteLive(); }   // gleich auf den neuen Eingang umschalten
});
navigator.mediaDevices?.addEventListener?.("devicechange", fuelleEingaenge);

function stoppeLive() {
  if (live.sprechend && live.sprache > 0.4) schicke(live.stueck);   // Angefangenes noch übersetzen
  live.sprechend = false;
  live.an = false;
  live.knoten?.disconnect();
  live.quelle?.disconnect();
  live.ctx?.close();
  live.strom?.getTracks().forEach((t) => t.stop());
  live.ctx = live.strom = live.knoten = live.quelle = null;
  $("#live-pegel").style.width = "0";
  $("#live-start").textContent = "● Zuhören";
  $("#live-start").classList.remove("an");
  if (!live.arbeitet) $("#live-status").textContent = "";
}
$("#live-start").addEventListener("click", () => (live.an ? stoppeLive() : starteLive()));
$("#live-kopieren").addEventListener("click", () => {
  const t = [...liveText.querySelectorAll(".live-ueb:not(.wartet)")].map((u) => u.textContent).join("\n");
  if (t) kopiere(t);
});
$("#live-leeren").addEventListener("click", () => {
  if (liveText.querySelector(".live-ueb") && !confirm("Die Mitschrift leeren?")) return;
  liveText.textContent = "";
  liveText.append(el("p", "leer", "Mitschrift geleert."));
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === " " && !$("#seite-live").hidden && !["INPUT", "TEXTAREA", "SELECT", "BUTTON"].includes(document.activeElement.tagName)) {
    ev.preventDefault();
    live.an ? stoppeLive() : starteLive();
  }
});

// ================================================================== Bibel

const bibelText = $("#bibel-text");
let aktuell = null;   // {buch, kapitel, anzahl_kapitel}

function zeigeBibel(d) {
  aktuell = d;
  $("#bibel-ueberschrift").innerHTML = "";
  for (const t of [d.titel_ro, d.titel_de]) $("#bibel-ueberschrift").append(el("span", "", t));
  $("#kap-zurueck").disabled = d.kapitel <= 1;
  $("#kap-vor").disabled = d.kapitel >= d.anzahl_kapitel;
  const hinweis = $("#bibel-hinweis");
  hinweis.hidden = !d.hinweis && !(d.alternativen || []).length;
  hinweis.className = "hinweis";
  hinweis.textContent = d.hinweis || "";
  if ((d.alternativen || []).length) {   // „cor 13“ → 1 Corinteni; die anderen zum Anklicken
    hinweis.append(d.hinweis ? " · " : "", "Oder meintest du: ");
    d.alternativen.forEach((a, i) => hinweis.append(i ? ", " : "", knopf("link", a, a + " zeigen", () => zeigeStelle(a))));
  }

  bibelText.innerHTML = "";
  let erster = null;
  for (const z of d.zeilen) {
    const zeile = el("div", "vers");
    const markiert = d.von && z.ro_nr && z.ro_nr >= d.von && z.ro_nr <= d.bis;
    if (markiert) { zeile.classList.add("markiert"); erster = erster || zeile; }
    zeile.append(el("div", "vers-nr", z.ro_nr || ""));
    zeile.append(verszelle(z.ro, "", d.titel_ro.replace(/ \d+$/, "") + " " + d.kapitel + ":" + z.ro_nr, "ro"));
    const deStelle = z.de_nr.includes(",")
      ? d.titel_de.replace(/ \d+$/, "") + " " + z.de_nr
      : d.titel_de + "," + z.de_nr;
    zeile.append(verszelle(z.de, z.de_nr !== String(z.ro_nr) ? z.de_nr : "", deStelle, "de"));
    bibelText.append(zeile);
  }
  if (erster) erster.scrollIntoView({ block: "start" });
  else bibelText.scrollTop = 0;
}

function verszelle(text, eigeneNummer, stelle, sprache) {
  const zelle = el("div", "vers-text");
  zelle.lang = sprache;
  if (!text) return zelle;
  if (eigeneNummer) {
    const sup = el("sup", "", eigeneNummer);
    sup.title = "Abweichende Verszählung";
    zelle.append(sup);
  }
  zelle.append(text);
  zelle.append(knopf("kopieren-mini", "⧉", "Vers kopieren", () => kopiere(text + " (" + stelle + ")")));
  return zelle;
}

function bibelFehler(meldung) {
  const hinweis = $("#bibel-hinweis");
  hinweis.hidden = false;
  hinweis.className = "hinweis fehler";
  hinweis.textContent = meldung;
}

async function ladeBibel(pfad) {
  try { zeigeBibel(await api(pfad)); } catch (e) { bibelFehler(e.message); }
}
function zeigeStelle(stelle) {
  $("#stelle").value = stelle;
  ladeBibel("/api/bibel?stelle=" + encodeURIComponent(stelle));
}

// Suchart: automatisch (Stelle, sonst Wortlaut) · nur Stelle · nur Wortlaut – gemerkt pro Gerät
const BIBEL_ARTEN = ["auto", "stelle", "text"];
const BIBEL_PLATZHALTER = {
  auto: "Joh 3,16 · Ioan 3:16 · oder Worte aus dem Vers",
  stelle: "Stelle: Joh 3,16 · cor 13 · Psalmen 23",
  text: "Worte aus dem Vers, auch ungenau: der Herr ist mein Hirte",
};
let bibelArt = BIBEL_ARTEN.includes(localStorage.getItem("bibelArt")) ? localStorage.getItem("bibelArt") : "auto";
function setzeBibelArt(art, ansagen) {
  bibelArt = art;
  localStorage.setItem("bibelArt", art);
  for (const k of document.querySelectorAll("[data-bibel-art]")) k.setAttribute("aria-pressed", String(k.dataset.bibelArt === art));
  $("#stelle").placeholder = BIBEL_PLATZHALTER[art];
  if (ansagen) toast("Suchen nach: " + { auto: "automatisch", stelle: "Bibelstelle", text: "Wortlaut" }[art]);
  if (ansagen && $("#stelle").value.trim()) $("#bibel-form").requestSubmit();
}
for (const k of document.querySelectorAll("[data-bibel-art]")) {
  k.addEventListener("click", () => { setzeBibelArt(k.dataset.bibelArt, false); if ($("#stelle").value.trim()) $("#bibel-form").requestSubmit(); $("#stelle").focus(); });
}
setzeBibelArt(bibelArt, false);

$("#bibel-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const eingabe = $("#stelle").value.trim();
  if (!eingabe) return;
  $("#bibel-hinweis").hidden = true;
  if (bibelArt === "text") return sucheWortlaut(eingabe);
  if (bibelArt === "stelle") {
    try { zeigeBibel(await api("/api/bibel?stelle=" + encodeURIComponent(eingabe))); } catch (e) {
      bibelFehler(e.message);
      $("#bibel-hinweis").append(" ", knopf("link", "Stattdessen im Wortlaut suchen", "Wortlaut suchen", () => setzeBibelArt("text", true)));
    }
    return;
  }
  const sichtlichText = eingabe.split(/\s+/).length >= 3 && !/\d/.test(eingabe);
  let fehler = null;
  if (!sichtlichText) {
    try {
      zeigeBibel(await api("/api/bibel?stelle=" + encodeURIComponent(eingabe)));
      if (!/\d/.test(eingabe)) {
        const h = $("#bibel-hinweis");
        h.hidden = false;
        h.className = "hinweis";
        h.textContent = "Als Buchname verstanden. ";
        h.append(knopf("link", "Stattdessen nach „" + eingabe + "“ im Text suchen", "Wortlaut suchen", () => sucheWortlaut(eingabe)));
      }
      return;
    } catch (e) {
      fehler = e.message;
    }
  }
  await sucheWortlaut(eingabe, fehler);
});

async function sucheWortlaut(eingabe, stellenFehler) {
  let treffer;
  try {
    treffer = await api("/api/bibel/suche?q=" + encodeURIComponent(eingabe));
  } catch (e) {
    return bibelFehler(e.message);
  }
  if (!treffer.length) return bibelFehler(stellenFehler || "Keinen passenden Vers gefunden.");
  aktuell = null;
  $("#kap-zurueck").disabled = $("#kap-vor").disabled = true;
  $("#bibel-ueberschrift").innerHTML = "";
  $("#bibel-ueberschrift").append(el("span", "", "Verse mit „" + eingabe + "“"));
  const hinweis = $("#bibel-hinweis");
  hinweis.hidden = false;
  hinweis.className = "hinweis";
  hinweis.textContent = "Bester Treffer zuerst. Auf die Stelle klicken, um das ganze Kapitel zu sehen.";
  bibelText.innerHTML = "";
  for (const t of treffer) {
    const zeile = el("div", "vers such-treffer");
    zeile.append(el("div", "vers-nr"));
    const ro = verszelle(t.ro, "", t.stelle_ro, "ro");
    const de = verszelle(t.de, "", t.stelle_de, "de");
    ro.prepend(knopf("stelle-link", t.stelle_ro, "Ganzes Kapitel zeigen", () => zeigeStelle(t.stelle_ro)), " ");
    de.prepend(knopf("stelle-link", t.stelle_de, "Ganzes Kapitel zeigen", () => zeigeStelle(t.stelle_ro)), " ");
    zeile.append(ro, de);
    bibelText.append(zeile);
  }
  bibelText.scrollTop = 0;
}

$("#kap-zurueck").addEventListener("click", () =>
  aktuell && ladeBibel(`/api/bibel?buch=${aktuell.buch}&kapitel=${aktuell.kapitel - 1}`));
$("#kap-vor").addEventListener("click", () =>
  aktuell && ladeBibel(`/api/bibel?buch=${aktuell.buch}&kapitel=${aktuell.kapitel + 1}`));

// ================================================================== Glossar (Daten + Dialog)

const glossarDialog = $("#glossar-dialog");
const glossarListe = $("#glossar-liste");
const glossarSuche = $("#glossar-suche");
const glossarForm = $("#glossar-form");
let glossar = [];
let bearbeiteId = null;

function bereite(e) {
  e._ro = normMitIndex(e.ro);
  e._de = normMitIndex(e.de);
  e._extra = norm((e.notiz || "") + " " + (e.bibelstelle || ""));
  e._muster = { ro: muster(e.ro), de: muster(e.de) };
  return e;
}

// Wie gut passt q zu einem Feld? 100 = genau, 80 = Anfang, 60 = Wortanfang, 40 = irgendwo
function wertung(n, q) {
  const ohne = n.replace(ARTIKEL, "");
  if (n === q || ohne === q) return 100;
  if (n.startsWith(q) || ohne.startsWith(q)) return 80;
  let i = n.indexOf(q), best = 0;
  while (i >= 0) {
    best = Math.max(best, /[^\p{L}\p{N}]/u.test(n[i - 1]) ? 60 : 40);
    i = n.indexOf(q, i + 1);
  }
  return best;
}

function suche(text) {
  const q = norm(text.trim());
  if (!q) return glossar.slice().sort((a, b) => a._ro.n.localeCompare(b._ro.n, "ro")).map((e) => ({ e }));
  const treffer = [];
  for (const e of glossar) {
    let ro = wertung(e._ro.n, q), de = wertung(e._de.n, q);
    // Gebeugte Formen beim Nachschlagen: „Domnului“ findet „Domnul“
    if (!ro && findeMuster(woerterMitPos(text), e._muster.ro).length) ro = 70;
    if (!de && findeMuster(woerterMitPos(text), e._muster.de).length) de = 70;
    const extra = e._extra.includes(q) ? 15 : 0;
    const punkte = Math.max(ro ? ro + 3 : 0, de, extra);
    if (punkte) treffer.push({ e, punkte, imDeutschen: de > ro, laenge: Math.min(e.ro.length, e.de.length) });
  }
  return treffer.sort((a, b) => b.punkte - a.punkte || a.laenge - b.laenge || a.e._ro.n.localeCompare(b.e._ro.n, "ro"));
}

function hervorheben(original, nm, q) {
  const span = document.createElement("span");
  const i = q ? nm.n.indexOf(q) : -1;
  if (i < 0) { span.textContent = original; return span; }
  const von = nm.idx[i], bis = nm.idx[i + q.length - 1] + 1;
  span.append(original.slice(0, von), el("mark", "", original.slice(von, bis)), original.slice(bis));
  return span;
}

function zeigeGlossarListe() {
  const roh = glossarSuche.value;
  const q = norm(roh.trim());
  const treffer = suche(roh);
  glossarListe.textContent = "";
  $("#glossar-anzahl").textContent = q ? treffer.length + " Treffer" : glossar.length + " Begriffe";
  if (q && !treffer.length) {
    glossarListe.append(el("p", "leer", "Kein Eintrag für „" + roh.trim() + "“. Mit „＋ Neu“ anlegen."));
    return;
  }
  for (const t of treffer.slice(0, 400)) {
    const e = t.e;
    const zeile = el("div", "eintrag");
    const paar = el("div", "paar");
    const roWort = hervorheben(e.ro, e._ro, q);
    roWort.className = "ro-wort"; roWort.lang = "ro";
    const deWort = hervorheben(e.de, e._de, q);
    deWort.lang = "de";
    if (e.art === "name") {
      paar.append(el("span", "name-schild", "👤 Name"), roWort);
      if (e.de !== e.ro) paar.append(el("span", "pfeil", "→"), deWort);
    } else paar.append(roWort, el("span", "pfeil", "→"), deWort);
    const knoepfe = el("div", "eintrag-knoepfe");
    knoepfe.append(
      knopf("mini", "✎", "Bearbeiten", () => oeffneForm(e)),
    );
    zeile.append(paar, knoepfe);
    if (e.notiz || e.bibelstelle) {
      zeile.append(el("div", "eintrag-extra", [e.bibelstelle && "📖 " + e.bibelstelle, e.notiz].filter(Boolean).join(" · ")));
    }
    glossarListe.append(zeile);
  }
}

function oeffneForm(e, vorgabe, fokus) {
  bearbeiteId = e ? e.id : null;
  glossarForm.reset();
  $("#glossar-meldung").textContent = "";
  const quelleDaten = e || vorgabe || {};
  for (const f of ["ro", "de", "notiz", "bibelstelle"]) glossarForm.elements[f].value = quelleDaten[f] || "";
  glossarForm.elements.art.checked = quelleDaten.art === "name";
  nameFuehrend = quelleDaten.art === "name" && quelleDaten.ro === quelleDaten.de ? "ro" : null;
  nameModus();
  $("#form-loeschen").hidden = !e;
  glossarForm.hidden = false;
  const leer = [...glossarForm.querySelectorAll("input")].find((i) => !i.value);
  const feld = fokus ? glossarForm.elements[fokus] : leer || glossarForm.elements.de;
  feld.focus();
  if (fokus) feld.select();
}

// Name: Deutsch darf leer bleiben (dann genau wie Rumänisch)
// Name: wird nicht übersetzt → das leere Feld bekommt automatisch denselben Text,
// und solange beide gleich sind, schreibt man in einem Feld und das andere zieht mit.
function nameModus() {
  const { ro, de, art } = glossarForm.elements;
  if (art.checked) {
    if (!de.value.trim() && ro.value.trim()) { de.value = ro.value; nameFuehrend = "ro"; }
    else if (!ro.value.trim() && de.value.trim()) { ro.value = de.value; nameFuehrend = "de"; }
    else if (!ro.value && !de.value) nameFuehrend = null;
  }
  $("#de-feld").firstChild.textContent = art.checked ? "Deutsch (falls anders) " : "Deutsch ";
}
glossarForm.elements.art.addEventListener("change", nameModus);
// Gespiegelt wird nur aus dem Feld, in das man zuerst schreibt – ändert man das andere bewusst
// (andere deutsche Schreibweise), ist die Verbindung gelöst.
let nameFuehrend = null;
for (const [feld, anderes] of [["ro", "de"], ["de", "ro"]]) {
  let warGleich = false;
  glossarForm.elements[feld].addEventListener("beforeinput", () => {
    const a = glossarForm.elements[feld].value, b = glossarForm.elements[anderes].value;
    warGleich = a === b;
    if (!a && !b) nameFuehrend = feld;
  });
  glossarForm.elements[feld].addEventListener("input", () => {
    if (glossarForm.elements.art.checked && warGleich && nameFuehrend === feld) {
      glossarForm.elements[anderes].value = glossarForm.elements[feld].value;
    }
  });
}

// Dialog öffnen – leer, mit Vorschlag (aus dem Übersetzer) oder zum Bearbeiten
function oeffneGlossar(vorgabe, bearbeiten, fokus) {
  if (!glossarDialog.open) glossarDialog.showModal();
  glossarForm.hidden = true;
  if (bearbeiten) {
    glossarSuche.value = bearbeiten.ro;
    zeigeGlossarListe();
    oeffneForm(bearbeiten);
  } else if (vorgabe) {
    glossarSuche.value = vorgabe.ro || vorgabe.de || "";
    zeigeGlossarListe();
    oeffneForm(null, vorgabe, fokus);
  } else {
    zeigeGlossarListe();
    glossarSuche.focus();
    glossarSuche.select();
  }
}

glossarForm.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const daten = Object.fromEntries(new FormData(glossarForm));
  if (daten.art === "name" && !daten.de.trim()) daten.de = daten.ro;
  try {
    if (bearbeiteId) await api("/api/glossary/" + bearbeiteId, daten, "PUT");
    else await api("/api/glossary", daten);
    glossarForm.hidden = true;
    bearbeiteId = null;
    glossarSuche.value = daten.ro;
    await ladeGlossar();
    if (nachSpeichernNeu) {
      nachSpeichernNeu = false;
      glossarDialog.close();
      toast("Gespeichert ✓ – übersetze neu …");
      uebersetze();
    } else {
      toast("Gespeichert ✓ – wird ab jetzt beim Übersetzen verwendet");
      glossarSuche.focus();
    }
  } catch (err) {
    $("#glossar-meldung").textContent = err.message;
  }
});
// Löschen steckt im Bearbeiten-Formular (nicht als Mülleimer an jeder Zeile) – mit Rückfrage und „Rückgängig“
$("#form-loeschen").addEventListener("click", async () => {
  const e = glossar.find((x) => x.id === bearbeiteId);
  if (!e || !confirm("„" + e.ro + " → " + e.de + "“ löschen? (Kommt in den Papierkorb.)")) return;
  try {
    await api("/api/glossary/" + e.id, null, "DELETE");
    glossarForm.hidden = true; bearbeiteId = null;
    await ladeGlossar();
    toast("„" + e.ro + "“ ist im Papierkorb.", "↩ Rückgängig", async () => {
      try { await api("/api/glossary/" + e.id + "/wiederherstellen", {}); await ladeGlossar(); toast("„" + e.ro + "“ ist wieder da ✓"); }
      catch (err) { toast(err.message); }
    });
  } catch (err) { toast(err.message); }
});
$("#form-abbrechen").addEventListener("click", () => { glossarForm.hidden = true; bearbeiteId = null; nachSpeichernNeu = false; glossarSuche.focus(); });
$("#neu").addEventListener("click", () => oeffneForm(null, { [rateSprache(glossarSuche.value) === "de" ? "de" : "ro"]: glossarSuche.value.trim() }));
$("#neu-name").addEventListener("click", () => oeffneForm(null, { ro: glossarSuche.value.trim(), art: "name" }, "ro"));
$("#glossar-schliessen").addEventListener("click", () => glossarDialog.close());
glossarDialog.addEventListener("close", () => { glossarForm.hidden = true; nachSpeichernNeu = false; quelle.focus(); });
glossarSuche.addEventListener("input", zeigeGlossarListe);

async function ladeGlossar() {
  try {
    glossar = (await api("/api/glossary")).map(bereite);
  } catch (e) {
    glossar = [];
    toast(e.message);
  }
  if (glossarDialog.open) zeigeGlossarListe();
  if (letzte) zeigeErgebnis(); else zeigeHinweise();
}

// ================================================================== Einstellungen

const dialog = $("#einstellungen");
let pinVorhanden = false;
let entsperrtMit = null;   // PIN nur im Speicher, solange der Dialog offen ist
const FELDER = ["#pin", "#pin2", "#deepl-key", "#deepl-limit", "#pin-neu", "#llm-server", "#whisper-server"];

function einstellungenMeldung(text, ok) {
  const m = $("#einstellungen-meldung");
  m.className = "meldung" + (ok ? " ok" : "");
  m.textContent = text || "";
}

let llmServerGespeichert = "", whisperGespeichert = "", deeplLimitGespeichert = "", rechnerNamenGespeichert = {};

// Anzeigenamen: für jeden Rechner, der in den beiden Server-Feldern vorkommt, ein Eingabefeld
const LOKALE_RECHNER = ["127.0.0.1", "localhost", "[::1]"];
function rechnerAusFeldern() {
  const rechner = new Map();   // Rechner → was dort läuft
  for (const [feld, dienst] of [["#llm-server", "Übersetzung"], ["#whisper-server", "Spracherkennung"]]) {
    for (const z of $(feld).value.split("\n")) {
      const w = z.trim().split(/\s+/)[0];
      if (!/^https?:\/\//.test(w)) continue;
      try {
        const h = new URL(w).hostname.toLowerCase();
        if (!h) continue;
        if (!rechner.has(h)) rechner.set(h, []);
        if (!rechner.get(h).includes(dienst)) rechner.get(h).push(dienst);
      } catch (e) { /* unfertig */ }
    }
  }
  return rechner;
}
function zeigeRechnerNamen() {
  const box = $("#rechner-namen");
  const bisher = {};
  for (const i of box.querySelectorAll("input")) bisher[i.dataset.rechner] = i.value;
  box.textContent = "";
  const rechner = rechnerAusFeldern();
  $("#rechner-namen-feld").hidden = !rechner.size;
  for (const [h, dienste] of rechner) {
    const zeile = el("label", "rechner-name");
    const eingabe = el("input");
    eingabe.type = "text";
    eingabe.maxLength = 30;
    eingabe.dataset.rechner = h;
    eingabe.placeholder = LOKALE_RECHNER.includes(h) ? "dieser Laptop" : "KI-PC";
    eingabe.value = h in bisher ? bisher[h] : (rechnerNamenGespeichert[h] || "");
    const wer = el("span", "klein", LOKALE_RECHNER.includes(h) ? "dieser Laptop (" + h + ")" : "PC " + h);
    wer.append(el("br"), el("span", "dienste", dienste.join(" + ")));
    zeile.append(wer, eingabe);
    box.append(zeile);
  }
}
function rechnerNamenAusFeld() {
  const n = {};
  for (const i of $("#rechner-namen").querySelectorAll("input")) if (i.value.trim()) n[i.dataset.rechner] = i.value.trim();
  return n;
}
const gleicheNamen = (a, b) => JSON.stringify(Object.entries(a).sort()) === JSON.stringify(Object.entries(b).sort());
$("#llm-server").addEventListener("input", zeigeRechnerNamen);
$("#whisper-server").addEventListener("input", zeigeRechnerNamen);
async function oeffneEinstellungen() {
  entsperrtMit = null;
  for (const id of FELDER) $(id).value = "";
  einstellungenMeldung("");
  $("#schritt-pin").hidden = false;
  $("#schritt-key").hidden = true;
  $("#einstellungen-weiter").textContent = "Weiter";
  try {
    const e = await api("/api/einstellungen");
    pinVorhanden = e.pin_gesetzt;
    llmServerGespeichert = e.llm_server || "";
    whisperGespeichert = e.whisper_server || "";
    rechnerNamenGespeichert = e.rechner_namen || {};
    const status = $("#key-status");
    const v = e.deepl;
    status.textContent = e.schluessel_gesetzt
      ? "✔ DeepL-Schlüssel gespeichert (" + v.tarif + "). Diesen Monat " + v.zeichen.toLocaleString("de") +
        " von höchstens " + v.limit.toLocaleString("de") + " Zeichen." +
        (v.tarif === "Pro" ? " Achtung: Pro wird pro Zeichen abgerechnet." : "")
      : "Kein DeepL-Schlüssel gespeichert.";
    status.className = "key-status " + (e.schluessel_gesetzt ? "ok" : "fehlt");
    deeplLimitGespeichert = String(v.limit);
    $("#deepl-entfernen").checked = false;
    $("#deepl-entfernen").parentElement.hidden = !e.schluessel_gesetzt;
  } catch (e) {
    einstellungenMeldung(e.message);
  }
  $("#pin-label").textContent = pinVorhanden ? "Admin-PIN" : "Neuen Admin-PIN festlegen (mind. 4 Zeichen)";
  $("#pin-wiederholen").hidden = pinVorhanden;
  dialog.showModal();
  $("#pin").focus();
}

$("#einstellungen-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const k = $("#einstellungen-weiter");
  k.disabled = true;
  try {
    if (entsperrtMit === null) {
      const pin = $("#pin").value;
      if (!pinVorhanden) {
        if (pin.length < 4) throw new Error("Der PIN muss mindestens 4 Zeichen haben.");
        if (pin !== $("#pin2").value) throw new Error("Die beiden PINs stimmen nicht überein.");
        await api("/api/einstellungen", { neuer_pin: pin });
        pinVorhanden = true;
      } else {
        einstellungenMeldung("Prüfe …", true);
        await api("/api/einstellungen/entsperren", { pin });
      }
      entsperrtMit = pin;
      einstellungenMeldung("");
      $("#schritt-pin").hidden = true;
      $("#schritt-key").hidden = false;
      $("#llm-server").value = llmServerGespeichert;
      $("#whisper-server").value = whisperGespeichert;
      $("#rechner-namen").textContent = "";
      zeigeRechnerNamen();
      $("#deepl-limit").value = deeplLimitGespeichert;
      k.textContent = "Speichern";
      $("#llm-server").focus();
      return;
    }
    const schluessel = $("#deepl-key").value.trim();
    const limit = $("#deepl-limit").value.replace(/[.\s]/g, "");
    const entfernen = $("#deepl-entfernen").checked;
    const neuerPin = $("#pin-neu").value;
    const daten = { pin: entsperrtMit, deepl_key: schluessel, neuer_pin: neuerPin };
    if (limit && limit !== deeplLimitGespeichert) daten.deepl_limit = limit;
    if (entfernen && !schluessel) daten.deepl_entfernen = true;
    if ($("#llm-server").value.trim() !== llmServerGespeichert.trim()) daten.llm_server = $("#llm-server").value;
    if ($("#whisper-server").value.trim() !== whisperGespeichert.trim()) daten.whisper_server = $("#whisper-server").value;
    const namen = rechnerNamenAusFeld();
    if (!gleicheNamen(namen, rechnerNamenGespeichert)) daten.rechner_namen = namen;
    if (!schluessel && !neuerPin && !("deepl_limit" in daten) && !daten.deepl_entfernen &&
        !("llm_server" in daten) && !("whisper_server" in daten) && !("rechner_namen" in daten)) { dialog.close(); return; }
    if (schluessel.endsWith(":fx") === false && schluessel &&
        !confirm("Das ist ein DeepL-Pro-Schlüssel – der kostet pro Zeichen. Das Programm hört trotzdem beim " +
                 "Monatslimit auf. Speichern?")) { einstellungenMeldung(""); return; }
    einstellungenMeldung(schluessel ? "Prüfe Schlüssel bei DeepL …" : "Speichere …", true);
    await api("/api/einstellungen", daten);
    if ("llm_server" in daten) llmServerGespeichert = daten.llm_server;
    if ("whisper_server" in daten) whisperGespeichert = daten.whisper_server;
    if ("rechner_namen" in daten) rechnerNamenGespeichert = daten.rechner_namen;
    einstellungenMeldung("Gespeichert ✓", true);
    ladeStatus();
    setTimeout(() => dialog.close(), 900);
  } catch (e) {
    einstellungenMeldung(e.message);
  } finally {
    k.disabled = false;
  }
});
$("#einstellungen-schliessen").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => { entsperrtMit = null; for (const id of FELDER) $(id).value = ""; });

// ================================================================== Glossar importieren (mit Vorschau)

const imDialog = $("#import-dialog");
let importDaten = null, importFilter = "neu";
const STATUS_TEXT = { neu: "neu", vorhanden: "schon im Glossar", doppelt: "doppelt in der Datei", fehlerhaft: "unvollständig" };

function importSchritt(n) {
  $("#import-schritt1").hidden = n !== 1;
  $("#import-schritt2").hidden = n !== 2;
  $("#import-meldung").textContent = "";
}
$("#glossar-import").addEventListener("click", () => {
  importDaten = null;
  $("#import-text").value = "";
  importSchritt(1);
  imDialog.showModal();
});
$("#import-schliessen").addEventListener("click", () => imDialog.close());
$("#import-zurueck").addEventListener("click", () => importSchritt(1));
$("#import-datei-knopf").addEventListener("click", () => $("#import-datei").click());
async function ladeVorschau(daten) {
  $("#import-meldung").className = "meldung ok";
  $("#import-meldung").textContent = "Lese …";
  try {
    importDaten = await api("/api/glossary/vorschau", daten);
    importDaten.eintraege.forEach((e, i) => { e._nr = i; e._an = e.status === "neu"; });
    importFilter = importDaten.zaehler.neu ? "neu" : "alle";
    $("#import-suche").value = "";
    $("#import-format").textContent = "Erkannt: " + importDaten.format + " · " + importDaten.eintraege.length + " Zeilen";
    importSchritt(2);
    zeigeImport();
  } catch (e) { $("#import-meldung").className = "meldung"; $("#import-meldung").textContent = e.message; }
}
$("#import-datei").addEventListener("change", async (ev) => {
  const datei = ev.target.files[0];
  ev.target.value = "";
  if (!datei) return;
  const bytes = new Uint8Array(await datei.arrayBuffer());
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  ladeVorschau({ name: datei.name, base64: btoa(bin) });
});
$("#import-text-knopf").addEventListener("click", () => {
  if (!$("#import-text").value.trim()) return $("#import-text").focus();
  ladeVorschau({ name: "eingefuegt.txt", text: $("#import-text").value });
});
function importSichtbar() {
  const q = norm($("#import-suche").value.trim());
  return importDaten.eintraege.filter((e) => (importFilter === "alle" || e.status === importFilter) &&
    (!q || norm(e.ro + " " + e.de + " " + e.notiz).includes(q)));
}
function zeigeImport() {
  const z = $("#import-zaehler");
  z.textContent = "";
  const filter = [["alle", "Alle", importDaten.eintraege.length], ...Object.entries(importDaten.zaehler)
    .filter(([, n]) => n).map(([k, n]) => [k, STATUS_TEXT[k][0].toUpperCase() + STATUS_TEXT[k].slice(1), n])];
  for (const [k, text, n] of filter) {
    const b = knopf("knopf leise", text + " (" + n + ")", "Nur diese zeigen", () => { importFilter = k; zeigeImport(); });
    b.setAttribute("aria-pressed", String(importFilter === k));
    z.append(b);
  }
  const liste = $("#import-liste");
  liste.textContent = "";
  const sichtbar = importSichtbar();
  for (const e of sichtbar.slice(0, 1000)) {
    const zeile = el("label", "import-zeile");
    const haken = el("input");
    haken.type = "checkbox"; haken.checked = e._an; haken.disabled = e.status === "fehlerhaft";
    haken.addEventListener("change", () => { e._an = haken.checked; zaehleAuswahl(); });
    const text = el("span", "paar");
    if (e.art === "name") text.append(el("span", "name-schild", "👤 Name"), el("b", "", e.ro));
    else text.append(el("b", "", e.ro || "–"), el("span", "pfeil", " → "), e.de || "–");
    if (e.notiz) text.append(el("span", "klein", "  · " + e.notiz));
    const st = el("span", "import-status " + e.status, STATUS_TEXT[e.status]);
    if (e.grund) st.title = e.grund;
    zeile.append(haken, text, st);
    liste.append(zeile);
  }
  if (!sichtbar.length) liste.append(el("p", "leer", "Nichts zu zeigen."));
  $("#import-alle").checked = sichtbar.length > 0 && sichtbar.every((e) => e._an || e.status === "fehlerhaft");
  zaehleAuswahl();
}
function zaehleAuswahl() {
  const n = importDaten.eintraege.filter((e) => e._an && e.status !== "fehlerhaft").length;
  $("#import-uebernehmen").textContent = n ? n + " übernehmen" : "Nichts ausgewählt";
  $("#import-uebernehmen").disabled = !n;
}
$("#import-suche").addEventListener("input", zeigeImport);
$("#import-alle").addEventListener("change", (ev) => {
  for (const e of importSichtbar()) if (e.status !== "fehlerhaft") e._an = ev.target.checked;
  zeigeImport();
});
$("#import-uebernehmen").addEventListener("click", async () => {
  const auswahl = importDaten.eintraege.filter((e) => e._an && e.status !== "fehlerhaft")
    .map(({ ro, de, notiz, bibelstelle, art }) => ({ ro, de, notiz, bibelstelle, art }));
  try {
    const r = await api("/api/glossary/import", { eintraege: auswahl });
    imDialog.close();
    await ladeGlossar();
    toast(r.neu + " Begriffe übernommen" + (r.doppelt ? ", " + r.doppelt + " gab es schon" : "") + " ✓");
  } catch (e) { $("#import-meldung").className = "meldung"; $("#import-meldung").textContent = e.message; }
});

// ================================================================== Papierkorb

const pkDialog = $("#papierkorb-dialog");
async function oeffnePapierkorb() {
  if (!pkDialog.open) pkDialog.showModal();
  const box = $("#papierkorb-liste");
  box.textContent = "";
  let pk;
  try { pk = await api("/api/papierkorb"); } catch (e) { box.append(el("p", "hinweis fehler", e.message)); return; }
  if (!pk.lieder.length && !pk.glossar.length) {
    box.append(el("p", "leer", "Der Papierkorb ist leer."));
    return;
  }
  const zeile = (titel, unter, wieder, weg) => {
    const z = el("div", "eintrag");
    const links = el("div");
    links.append(el("div", "paar", titel), el("div", "eintrag-extra", unter));
    const k = el("div", "eintrag-knoepfe");
    k.append(knopf("knopf", "↩ Wiederherstellen", "Wiederherstellen", wieder),
      knopf("link klein gefahr-text", "endgültig löschen", "Endgültig löschen", weg));
    z.append(links, k);
    box.append(z);
  };
  const wann = (t) => "gelöscht " + zeitText(t);
  if (pk.lieder.length) box.append(el("h3", "", "Lieder (" + pk.lieder.length + ")"));
  for (const l of pk.lieder) {
    zeile(l.titel, wann(l.geloescht), async () => {
      try { await api("/api/lieder/" + l.id + "/wiederherstellen", {}); toast("„" + l.titel + "“ ist wieder da ✓"); zeigeLiedListe(); oeffnePapierkorb(); }
      catch (e) { toast(e.message); }
    }, async () => {
      if (!confirm("„" + l.titel + "“ endgültig löschen? Das lässt sich nicht rückgängig machen.")) return;
      try { await api("/api/papierkorb/lieder/" + l.id, null, "DELETE"); oeffnePapierkorb(); } catch (e) { toast(e.message); }
    });
  }
  if (pk.glossar.length) box.append(el("h3", "", "Glossar (" + pk.glossar.length + ")"));
  for (const e of pk.glossar) {
    zeile(e.ro + (e.de !== e.ro ? " → " + e.de : ""), wann(e.geloescht), async () => {
      try { await api("/api/glossary/" + e.id + "/wiederherstellen", {}); toast("„" + e.ro + "“ ist wieder da ✓"); ladeGlossar(); oeffnePapierkorb(); }
      catch (err) { toast(err.message); }
    }, async () => {
      if (!confirm("„" + e.ro + "“ endgültig löschen? Das lässt sich nicht rückgängig machen.")) return;
      try { await api("/api/papierkorb/glossar/" + e.id, null, "DELETE"); oeffnePapierkorb(); } catch (err) { toast(err.message); }
    });
  }
}
$("#papierkorb-schliessen").addEventListener("click", () => pkDialog.close());

// ================================================================== Sicherung (USB-Stick)

const siDialog = $("#sicherung-dialog");
const SICHERUNG_FAELLIG = 30 * 86400;   // nach 30 Tagen ohne USB-Sicherung erinnern
async function pruefeSicherung() {
  if (FERN) return null;
  try {
    const s = await api("/api/sicherung");
    const faellig = (s.glossar || s.lieder) && Date.now() / 1000 - s.letzte > SICHERUNG_FAELLIG;
    $("#menue-knopf").classList.toggle("erinnerung", !!faellig);
    $("#menue-sicherung-info").textContent = faellig ? "⚠ fällig" : "USB-Stick";
    return s;
  } catch (e) { return null; }
}
async function oeffneSicherung() {
  $("#sicherung-meldung").textContent = "";
  if (!siDialog.open) siDialog.showModal();
  const s = await pruefeSicherung();
  if (!s) return;
  const letzte = $("#sicherung-letzte");
  letzte.textContent = s.letzte ? "Letzte Sicherung außerhalb des Laptops: " + zeitText(s.letzte) : "Noch nie außerhalb des Laptops gesichert.";
  letzte.className = "key-status " + (Date.now() / 1000 - s.letzte > SICHERUNG_FAELLIG ? "warnung-text" : "ok");
  const box = $("#sicherung-usb");
  box.textContent = "";
  if (!s.usb.length) {
    box.append(el("p", "", "Kein USB-Stick erkannt – einstecken, kurz warten, dann "),
      knopf("knopf", "↻ Nochmal suchen", "Nochmal nach USB-Sticks suchen", oeffneSicherung));
  }
  for (const name of s.usb) {
    box.append(knopf("knopf haupt", "💾 Auf „" + name + "“ sichern", "Glossar und alle Lieder auf den USB-Stick schreiben", async () => {
      $("#sicherung-meldung").className = "meldung ok";
      $("#sicherung-meldung").textContent = "Schreibe …";
      try {
        const r = await api("/api/sicherung/usb", { stick: name });
        $("#sicherung-meldung").textContent = "Gesichert ✓ – Datei im Ordner „Gemeinde-Uebersetzer-Sicherung“ auf dem Stick. Stick kann abgezogen werden.";
        pruefeSicherung().then(() => oeffneSicherung().then(() => {
          $("#sicherung-meldung").className = "meldung ok";
          $("#sicherung-meldung").textContent = "Gesichert ✓ – " + r.datei.split("/").pop() + ". Der Stick kann abgezogen werden.";
        }));
      } catch (e) { $("#sicherung-meldung").className = "meldung"; $("#sicherung-meldung").textContent = e.message; }
    }));
  }
}
$("#sicherung-schliessen").addEventListener("click", () => siDialog.close());
$("#sicherung-einspielen").addEventListener("click", () => $("#sicherung-datei").click());
$("#sicherung-download").addEventListener("click", () => setTimeout(pruefeSicherung, 1500));

// ================================================================== Benutzer & Handys (QR-Code)

const bDialog = $("#benutzer-dialog");
let bPin = null;   // Admin-PIN nur im Speicher, solange der Dialog offen ist

function oeffneBenutzer() {
  bPin = null;
  $("#benutzer-pin").value = "";
  $("#benutzer-pin-meldung").textContent = "";
  $("#benutzer-pin-form").hidden = false;
  $("#benutzer-inhalt").hidden = true;
  $("#benutzer-qr").hidden = true;
  bDialog.showModal();
  $("#benutzer-pin").focus();
}
async function benutzerAktion(daten) {
  $("#benutzer-meldung").textContent = "";
  const r = await api("/api/benutzer", { pin: bPin, ...daten });
  zeigeBenutzer(r.benutzer, r.adresse);
  return r;
}
$("#benutzer-pin-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  bPin = $("#benutzer-pin").value;
  try {
    await benutzerAktion({ aktion: "liste" });
    $("#benutzer-pin-form").hidden = true;
    $("#benutzer-inhalt").hidden = false;
    $("#benutzer-name").focus();
  } catch (e) {
    bPin = null;
    $("#benutzer-pin-meldung").textContent = e.message;
  }
});
function zeitText(t) {
  if (!t) return "noch nie";
  const d = new Date(t * 1000);
  return d.toLocaleDateString("de", { day: "numeric", month: "numeric" }) + " " +
    d.toLocaleTimeString("de", { hour: "2-digit", minute: "2-digit" });
}
function geraetName(info) {
  return /iPhone/.test(info) ? "iPhone" : /iPad/.test(info) ? "iPad" : /Android/.test(info) ? "Android"
    : /Mac/.test(info) ? "Mac" : /Windows/.test(info) ? "Windows" : /Linux/.test(info) ? "Linux" : "Gerät";
}
function zeigeBenutzer(liste, adresse) {
  const box = $("#benutzer-liste");
  box.textContent = "";
  // Laptop hat jetzt eine andere Adresse (anderes WLAN)? Dann sind diese Handys nicht mehr angemeldet.
  const veraltet = (g) => adresse && g.adresse && g.adresse !== adresse;
  const alt = liste.flatMap((b) => b.geraete.filter(veraltet));
  if (alt.length) {
    box.append(el("p", "hinweis", "⚠ " + alt.length + " Gerät(e) wurden über eine alte Adresse angemeldet (anderes WLAN " +
      "oder der Laptop hat eine neue IP). Sie müssen einmal einen neuen QR-Code scannen. Aktuelle Adresse: " + adresse));
  }
  if (!liste.length) box.append(el("p", "leer", "Noch niemand. Oben einen Namen eintragen und „Anlegen & QR-Code“ drücken."));
  for (const b of liste) {
    const z = el("div", "benutzer-zeile");
    const links = el("div");
    links.append(el("div", "name", b.name),
      el("div", "klein", (b.darf_bearbeiten ? "✎ darf Glossar & Lieder bearbeiten" : "nachschlagen & übersetzen") +
        " · zuletzt: " + zeitText(b.zuletzt)));
    const recht = el("label", "haken klein");
    const haken = el("input"); haken.type = "checkbox"; haken.checked = b.darf_bearbeiten;
    haken.addEventListener("change", () => benutzerAktion({ aktion: "aendern", id: b.id, darf_bearbeiten: haken.checked })
      .catch((e) => { $("#benutzer-meldung").textContent = e.message; }));
    recht.append(haken, el("span", "", "bearbeiten"));
    const knoepfe = el("div", "knoepfe");
    knoepfe.append(recht,
      knopf("knopf", "▦ QR-Code", "Neues Gerät anmelden", () => zeigeQr(b.id)),
      knopf("knopf leise", "Abmelden", "Alle Geräte dieser Person abmelden", () => {
        if (confirm("Alle Geräte von „" + b.name + "“ abmelden?")) benutzerAktion({ aktion: "abmelden", id: b.id });
      }),
      knopf("mini gefahr", "🗑", "Benutzer löschen", () => {
        if (confirm("„" + b.name + "“ löschen? Ihre Geräte sind dann sofort abgemeldet.")) benutzerAktion({ aktion: "loeschen", id: b.id });
      }));
    z.append(links, knoepfe);
    if (b.geraete.length) {
      const g = el("div", "geraete");
      g.append("Angemeldet: ");
      b.geraete.forEach((x, i) => {
        if (i) g.append(" · ");
        g.append(geraetName(x.info) + " (seit " + zeitText(x.erstellt) + (veraltet(x) ? ", ⚠ alte Adresse – neu scannen" : "") + ") ",
          knopf("link klein", "abmelden", "Nur dieses Gerät abmelden", () => benutzerAktion({ aktion: "abmelden", id: b.id, geraet: x.id })));
      });
      z.append(g);
    }
    box.append(z);
  }
}
function zeigeQrDaten(r, name) {
  $("#benutzer-qr-bild").innerHTML = r.svg;   // vom eigenen Server erzeugtes SVG (nur Rechtecke)
  $("#benutzer-qr-name").textContent = name;
  $("#benutzer-qr-min").textContent = r.minuten;
  $("#benutzer-qr-url").textContent = r.url;
  $("#benutzer-qr").hidden = false;
}
async function zeigeQr(id) {
  try {
    const r = await benutzerAktion({ aktion: "einladen", id });
    zeigeQrDaten(r, r.benutzer.find((b) => b.id === id)?.name || "");
  } catch (e) { $("#benutzer-meldung").textContent = e.message; }
}
$("#benutzer-neu").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const name = $("#benutzer-name").value.trim();
  if (!name) return $("#benutzer-name").focus();
  try {
    const r = await benutzerAktion({ aktion: "anlegen", name, darf_bearbeiten: $("#benutzer-bearbeiten").checked });
    zeigeQrDaten(r, name);
    $("#benutzer-name").value = "";
    $("#benutzer-bearbeiten").checked = false;
  } catch (e) { $("#benutzer-meldung").textContent = e.message; }
});
$("#benutzer-qr-zu").addEventListener("click", () => { $("#benutzer-qr").hidden = true; benutzerAktion({ aktion: "liste" }); });
$("#benutzer-schliessen").addEventListener("click", () => bDialog.close());
bDialog.addEventListener("close", () => { bPin = null; $("#benutzer-qr-bild").textContent = ""; });

// ================================================================== Tastenkürzel

// Strg gedrückt halten → an allem, was ein Kürzel hat, ein Schild zeigen
let kuerzelTimer = null;
const kuerzelSchilder = [];
function zeigeKuerzel() {
  for (const e of document.querySelectorAll("[data-kuerzel]")) {
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height) continue;                  // unsichtbar (anderer Reiter, Menü zu)
    if (e.closest("dialog") && !e.closest("dialog").open) continue;
    const unten = r.top < 28;                             // ganz oben: Schild unter das Element
    const s = el("span", "kuerzel-schild" + (unten ? " unten" : ""), e.dataset.kuerzel);
    s.style.left = Math.min(r.left, innerWidth - 160) + scrollX + "px";
    s.style.top = (unten ? r.bottom - 6 : r.top - 4) + scrollY + "px";
    (e.closest("dialog[open]") || document.body).append(s);
    kuerzelSchilder.push(s);
  }
}
function versteckeKuerzel() {
  clearTimeout(kuerzelTimer);
  kuerzelTimer = null;
  while (kuerzelSchilder.length) kuerzelSchilder.pop().remove();
}
document.addEventListener("keydown", (ev) => {
  if (ev.key === MOD_TASTE && !ev.repeat) {
    versteckeKuerzel();
    kuerzelTimer = setTimeout(zeigeKuerzel, 450);   // nur bei längerem Halten, nicht bei Strg+C
  } else if (ev.key !== MOD_TASTE) versteckeKuerzel();
}, true);
document.addEventListener("keyup", (ev) => { if (ev.key === MOD_TASTE) versteckeKuerzel(); }, true);
addEventListener("blur", versteckeKuerzel);
document.addEventListener("mousedown", versteckeKuerzel, true);

document.addEventListener("keydown", (ev) => {
  if (dialog.open || bDialog.open || pkDialog.open || siDialog.open || imDialog.open || $("#kuerzel-dialog").open && ev.key !== "F1" && !(mod(ev) && taste(ev) === "h")) return;
  if (weitereKuerzel(ev)) return;
  const t = taste(ev);
  if (mod(ev) && !ev.shiftKey && (t === "ArrowLeft" || t === "ArrowRight")) {
    ev.preventDefault();
    if (glossarDialog.open) glossarDialog.close();
    return wechsleReiter(t === "ArrowRight" ? 1 : -1);
  }
  if (mod(ev) && ["1", "2", "3", "4", "5"].includes(t)) {
    ev.preventDefault();
    if (t === "3") return glossarDialog.open ? glossarDialog.close() : oeffneGlossar();
    if (t === "5" && !liveAn()) return toast("Der Live-Reiter ist ausgeblendet – einschalten im ☰ Menü.");
    if (glossarDialog.open) glossarDialog.close();
    menueAuf(false);
    zeigeReiter({ 1: "uebersetzen", 2: "bibel", 4: "lieder", 5: "live" }[t]);
    document.activeElement.select?.();
    return;
  }
  if (glossarDialog.open) return;
  if (mod(ev) && t === "Enter") {
    ev.preventDefault();
    if (!$("#seite-bibel").hidden) $("#bibel-form").requestSubmit();
    else if (!$("#seite-lieder").hidden) liedUebersetzen();
    else uebersetze();
    return;
  }
  if (ev.key === "Escape") {
    const feld = document.activeElement;
    if (feld && (feld.tagName === "TEXTAREA" || feld.tagName === "INPUT") && !feld.classList.contains("kein-esc")) {
      ev.preventDefault();
      feld.value = "";
      feld.dispatchEvent(new Event("input"));
    }
  }
});

// ================================================================== Weitere Tastenkürzel

const KUERZEL = [
  ["Überall", [
    ["Strg + ← / →", "Reiter wechseln; rechts außen das ☰ Menü (Enter öffnet, ↑/↓ wählt)"],
    ["Strg + 1 / 2 / 4 / 5", "Übersetzen / Bibel / Lieder / Live"],
    ["Strg + 3", "Glossar öffnen/schließen"],
    ["Strg + F", "ins Such- bzw. Eingabefeld des Reiters"],
    ["Strg + Enter", "übersetzen (Lieder: das offene Lied) · Bibel: suchen"],
    ["Strg + K", "Kopieren: Übersetzung, deutsches Lied oder Live-Mitschrift"],
    ["Strg + G", "markiertes Wort ins Glossar"],
    ["Strg + D", "Hell / Dunkel"],
    ["Strg + ,", "Einstellungen"],
    ["Strg + H · F1", "diese Übersicht"],
    ["Esc", "Feld leeren · Dialog/Menü schließen"],
    ["Strg halten", "Kürzel an den Knöpfen zeigen"],
    ["Alt + F4 · Alt + Tab", "Programm schließen · zu anderen Fenstern"],
  ]],
  ["Übersetzen", [["Enter", "übersetzen"], ["Umschalt + Enter", "neue Zeile im Text"],
    ["Strg + U", "Richtung umdrehen (Rumänisch ⇄ Deutsch)"]]],
  ["Bibel", [["Strg + ↑ / ↓", "voriges / nächstes Kapitel"], ["Strg + U", "Suchart: automatisch → Stelle → Wortlaut"]]],
  ["Lieder", [["Strg + ↑ / ↓", "vorige / nächste Strophe (auch beim Schreiben)"],
    ["↑ / ↓ · ← / → · Bild ↑ / ↓", "vorige / nächste Strophe, wenn kein Textfeld aktiv ist (auch mit Präsentations-Fernbedienung)"],
    ["Strg + S", "✓ Passt so (als geprüft speichern)"], ["Link einfügen + Enter", "Lied von melodia.ro & Co. holen"]]],
  ["Live (wenn eingeblendet)", [["Strg + L · Leertaste", "Zuhören an/aus"], ["Strg + U", "Sprache des Sprechers wechseln"]]],
];
function zeigeKuerzelHilfe() {
  const t = $("#kuerzel-tabelle");
  t.textContent = "";
  for (const [bereich, liste] of KUERZEL) {
    const kopf = t.insertRow(); const th = el("th", "", bereich); th.colSpan = 2; kopf.append(th);
    for (const [taste, was] of liste) {
      const r = t.insertRow(); r.insertCell().textContent = fuerMac(taste); r.insertCell().textContent = fuerMac(was);
    }
  }
  if (!$("#kuerzel-dialog").open) $("#kuerzel-dialog").showModal();
}
$("#kuerzel-schliessen").addEventListener("click", () => $("#kuerzel-dialog").close());

function weitereKuerzel(ev) {
  const reiter = aktuellerReiter();
  const klick = (sel) => { const k = $(sel); if (k && !k.disabled && !k.closest("[hidden]")) k.click(); };
  const strg = mod(ev) && !ev.shiftKey;
  const t = taste(ev);
  let erledigt = true;
  if (ev.key === "F1" || (strg && t === "h")) $("#kuerzel-dialog").open ? $("#kuerzel-dialog").close() : zeigeKuerzelHilfe();
  else if (!strg) erledigt = false;
  else if (t === ",") { glossarDialog.open && glossarDialog.close(); oeffneEinstellungen(); }
  else if (t === "d") {
    themaGewaehlt = true;
    setzeThema(document.documentElement.dataset.thema === "dunkel" ? "hell" : "dunkel", true);
  } else if (glossarDialog.open) {
    if (t === "f") { glossarSuche.focus(); glossarSuche.select(); } else erledigt = false;
  } else if (t === "f") {
    const feld = { bibel: $("#stelle"), lieder: $("#lied-suche"), live: $("#live-start") }[reiter] || quelle;
    feld.focus(); feld.select?.();
  } else if (t === "k") {
    klick({ uebersetzen: "#ergebnis-kopieren", lieder: "#lied-kopieren", live: "#live-kopieren" }[reiter] || "#ergebnis-kopieren");
  } else if (t === "g") {
    if (reiter === "uebersetzen") klick("#ins-glossar");
    else { const w = String(getSelection()).trim(); w ? oeffneGlossar({ ro: w }, null, "de") : oeffneGlossar(); }
  } else if (t === "u") {
    if (reiter === "uebersetzen") klick("#richtung");
    else if (reiter === "bibel") setzeBibelArt(BIBEL_ARTEN[(BIBEL_ARTEN.indexOf(bibelArt) + 1) % 3], true);
    else if (reiter === "live") {
      const s = $("#live-richtung");
      s.selectedIndex = (s.selectedIndex + 1) % s.options.length;
      s.dispatchEvent(new Event("change"));
      toast(s.options[s.selectedIndex].text);
    } else erledigt = false;
  } else if (t === "s") {
    if (reiter === "lieder") klick("#lied-geprueft");
    else toast("Wird alles automatisch gespeichert ✓");
  } else if (t === "l") {
    if (!liveAn()) toast("Der Live-Reiter ist ausgeblendet – einschalten im ☰ Menü.");
    else { if (reiter !== "live") zeigeReiter("live"); $("#live-start").click(); }
  } else if ((t === "ArrowUp" || t === "ArrowDown") && reiter === "bibel") {
    klick(t === "ArrowUp" ? "#kap-zurueck" : "#kap-vor");
  } else if ((t === "ArrowUp" || t === "ArrowDown") && reiter === "lieder") {
    erledigt = springeStrophe(t === "ArrowUp" ? -1 : 1);
  } else erledigt = false;
  if (erledigt) { ev.preventDefault(); ev.stopPropagation(); }
  return erledigt;
}

// ================================================================== Als App (starten.sh: Vollbild ohne Browserleiste)
// Dort gibt es keine Tabs zum Zurückwechseln – fremde Seiten deshalb im normalen Browser öffnen.

const ALS_APP = new URLSearchParams(location.search).has("app");
if (ALS_APP) {
  $("#menue-app-hinweis").hidden = false;
  document.addEventListener("click", (ev) => {
    const a = ev.target.closest("a[href]");
    if (!a || a.hasAttribute("download") || !/^https?:/.test(a.href) || new URL(a.href).origin === location.origin) return;
    ev.preventDefault();
    menueAuf(false);
    api("/api/oeffnen", { url: a.href })
      .then(() => toast("Öffnet im Browser … zurück hierher mit Alt+Tab"))
      .catch((e) => toast(e.message));
  }, true);
}

// ================================================================== Start

setzeZiel("de", false);
setzeLive(liveAn());
$("#nur-lesen-hinweis").hidden = !FERN;
ladeStatus();
pruefeSicherung();
setInterval(ladeStatus, 60000);
ladeGlossar();
// Direktaufruf mit Bibelstelle, z. B. http://127.0.0.1:8765/#Joh 3,16
if (location.hash.length > 1) {
  zeigeReiter("bibel");
  zeigeStelle(decodeURIComponent(location.hash.slice(1)));
} else {
  zeigeReiter("uebersetzen");
}
