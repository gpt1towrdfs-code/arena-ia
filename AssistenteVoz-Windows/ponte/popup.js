/* Ponte do Assistente de Voz — popup.js */
const API = "http://127.0.0.1:8765";

async function consultar() {
  const status = document.getElementById("status");
  const canais = document.getElementById("canais");
  const tarefas = document.getElementById("tarefas");
  status.textContent = "verificando…";
  status.className = "valor neutro";
  try {
    const resp = await fetch(API + "/status");
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    const dados = await resp.json();
    status.textContent = dados.conectado ? "conectado" : "sem resposta";
    status.className = "valor " + (dados.conectado ? "ok" : "erro");
    canais.textContent = (dados.canais || []).join(", ") || "—";
    tarefas.textContent = dados.tarefas_pendentes ?? 0;
  } catch (e) {
    status.textContent = "assistente desligado";
    status.className = "valor erro";
    canais.textContent = "—";
    tarefas.textContent = "—";
  }
}

document.getElementById("atualizar").addEventListener("click", consultar);
consultar();
setInterval(consultar, 5000);
