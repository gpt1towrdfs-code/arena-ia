/* Ponte do Assistente de Voz — background.js
 *
 * Mantém o assistente informado de que a ponte está viva (batimento) e
 * acorda o service worker de tempos em tempos.
 */
const API = "http://127.0.0.1:8765";

async function ping() {
  try {
    const resp = await fetch(API + "/ping", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ canais: ["whatsapp", "instagram", "tiktok"] }),
    });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    return true;
  } catch (e) {
    return false;
  }
}

function agendar() {
  chrome.alarms.create("ping-assistente", { periodInMinutes: 1 });
}

chrome.runtime.onInstalled.addListener(() => {
  agendar();
  ping();
});

chrome.runtime.onStartup.addListener(() => {
  agendar();
  ping();
});

chrome.alarms.onAlarm.addListener((alarme) => {
  if (alarme.name === "ping-assistente") ping();
});

// O service worker do Chrome dorme: acorda de tempos em tempos para manter
// o batimento e o app saber que a ponte esta viva.
setInterval(ping, 30000);
ping();
