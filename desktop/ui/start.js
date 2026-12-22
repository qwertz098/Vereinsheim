// The page shown until Vereinsheim answers, and when it does not start. The app puts what it has to say into the
// address: #lang=de&state=starting | in_use | failed | stopped & detail=…
const TEXTS = {
  en: {
    starting: "Vereinsheim is starting …",
    closing: "Vereinsheim is closing. If something changed, it makes a backup first. This may take a moment …",
    in_use: "Vereinsheim is already running with this data. Close the other window first, or restart the computer.",
    failed: "Vereinsheim could not start.",
    stopped: "Vereinsheim has stopped unexpectedly. Your data is stored. Please close the window and open it again.",
  },
  de: {
    starting: "Vereinsheim wird gestartet …",
    closing: "Vereinsheim wird beendet. Wenn sich etwas geändert hat, macht es vorher eine Sicherung. Das kann kurz dauern …",
    in_use: "Vereinsheim läuft mit diesen Daten schon. Schließe zuerst das andere Fenster oder starte den Rechner neu.",
    failed: "Vereinsheim konnte nicht starten.",
    stopped: "Vereinsheim wurde unerwartet beendet. Deine Daten sind gespeichert. Bitte schließe das Fenster und öffne es neu.",
  },
};

function show() {
  const said = new URLSearchParams(location.hash.slice(1));
  const lang = said.get("lang") === "de" ? "de" : "en";
  document.documentElement.lang = lang;
  document.getElementById("text").textContent = TEXTS[lang][said.get("state")] ?? TEXTS[lang].starting;
  const detail = document.getElementById("detail");
  detail.textContent = said.get("detail") ?? "";
  detail.hidden = !detail.textContent;
}

addEventListener("hashchange", show);
show();
