/* Ponte do Assistente de Voz — content.js
 *
 * Fica dentro da página do WhatsApp / Instagram / TikTok e:
 *   1) descobre as conversas não lidas;
 *   2) manda o recado para o assistente local (http://127.0.0.1:8765/notificar);
 *   3) recebe a resposta que o Jarvis ditou e envia na conversa.
 *
 * Sem depender de servidor externo: tudo no seu PC.
 */
(function () {
  "use strict";

  const API = "http://127.0.0.1:8765";
  const JA_VISTOS = new Set();

  // ---------------------------------------------------------------- serviço
  function servicoAtual() {
    const h = location.hostname;
    if (h.includes("whatsapp")) return "whatsapp";
    if (h.includes("instagram")) return "instagram";
    if (h.includes("tiktok")) return "tiktok";
    return "outro";
  }

  // --------------------------------------------------------------- busca DOM
  // Cada site tem uma estrutura diferente; tentamos varias strategies e
  // usamos a primeira que devolver algo.
  function conversasNaoLidas() {
    const servico = servicoAtual();
    if (servico === "whatsapp") return whatsappNaoLidas();
    if (servico === "instagram") return instagramNaoLidas();
    if (servico === "tiktok") return tiktokNaoLidas();
    return [];
  }

  function textoDe(el) {
    return (el.innerText || el.textContent || "").trim();
  }

  function whatsappNaoLidas() {
    const achados = [];
    // WhatsApp Web: cada conversa da lista tem [data-testid="cell-frame"] ou
    // uma div com aria-label terminando em "unread".
    const celulas = document.querySelectorAll(
      '[data-testid="cell-frame"], [data-testid="list-item"], div[role="gridcell"]'
    );
    celulas.forEach((celula) => {
      const badge = celula.querySelector(
        '[data-testid="unread-badge"], span[aria-label*="unread"], span[aria-label*="não lida"]'
      );
      if (!badge) return;
      const numero = parseInt((badge.getAttribute("aria-label") || "").match(/\d+/)?.[0] || "0", 10);
      if (!numero && !/unread|não lida/i.test(badge.getAttribute("aria-label") || "")) return;
      const nome =
        celula.querySelector('[data-testid="cell-frame-title"], span[title]')?.getAttribute("title") ||
        textoDe(celula).split("\n")[0] ||
        "Contato";
      const previa = textoDe(celula).split("\n").slice(1).join(" ").slice(0, 200);
      achados.push({ remetente: nome.trim(), texto: previa, quantidade: numero || 1 });
    });
    return achados;
  }

  function instagramNaoLidas() {
    const achados = [];
    const linhas = document.querySelectorAll('div[role="listitem"], a[href*="/direct/t/"]');
    const vistos = new Set();
    linhas.forEach((linha) => {
      const texto = textoDe(linha);
      if (!texto) return;
      const temBadge = linha.querySelector(
        '[data-testid="unread-indicator"], span[aria-label*="não lida"], span[aria-label*="unread"]'
      );
      if (!temBadge) return;
      const nome = texto.split("\n")[0].trim();
      if (!nome || vistos.has(nome)) return;
      vistos.add(nome);
      const previa = texto.split("\n").slice(1).join(" ").slice(0, 200);
      achados.push({ remetente: nome, texto: previa, quantidade: 1 });
    });
    return achados;
  }

  function tiktokNaoLidas() {
    const achados = [];
    const itens = document.querySelectorAll('[data-e2e="message-list-item"], div[data-e2e*="inbox"]');
    const vistos = new Set();
    itens.forEach((item) => {
      const badge = item.querySelector('[data-e2e="unread-count"], span[aria-label*="unread"]');
      if (!badge) return;
      const texto = textoDe(item);
      const nome = texto.split("\n")[0].trim();
      if (!nome || vistos.has(nome)) return;
      vistos.add(nome);
      achados.push({ remetente: nome, texto: texto.split("\n").slice(1).join(" ").slice(0, 200), quantidade: 1 });
    });
    return achados;
  }

  // -------------------------------------------------------------- envio HTTP
  function post(caminho, dados) {
    return fetch(API + caminho, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(dados || {}),
    }).catch(() => null);
  }

  async function avisar(achado) {
    const servico = servicoAtual();
    const chave = servico + "|" + achado.remetente + "|" + (achado.texto || "").slice(0, 80);
    if (JA_VISTOS.has(chave)) return;
    JA_VISTOS.add(chave);
    // guarda para nao reavisar a mesma mensagem depois
    try {
      const guardadas = (await chrome.storage.local.get("vistos"))["vistos"] || [];
      guardadas.push(chave);
      while (guardadas.length > 300) guardadas.shift();
      await chrome.storage.local.set({ vistos: guardadas });
    } catch (e) {
      /* ignora */
    }
    await post("/notificar", {
      servico: servico,
      remetente: achado.remetente,
      texto: achado.texto || "",
      identificador: achado.remetente,
      origem: "Ponte do navegador (" + servico + ")",
    });
  }

  // ------------------------------------------------- envio da resposta ( Jarvis )
  function campoDeMensagem() {
    const seletores = [
      'div[contenteditable="true"][data-tab="10"]',
      'div[contenteditable="true"][role="textbox"]',
      'div[contenteditable="true"][aria-label*="mensagem" i]',
      'div[contenteditable="true"][aria-label*="message" i]',
      "textarea[aria-label*='mensagem' i]",
      "textarea[aria-label*='message' i]",
      'textarea[placeholder*="mensagem" i]',
      'textarea[placeholder*="message" i]',
      "textarea",
    ];
    for (const sel of seletores) {
      const el = document.querySelector(sel);
      if (el) return el;
    }
    return null;
  }

  function digitar(campo, texto) {
    campo.focus();
    if (campo.tagName === "TEXTAREA" || campo.tagName === "INPUT") {
      campo.value = texto;
      campo.dispatchEvent(new Event("input", { bubbles: true }));
    } else {
      campo.textContent = texto;
      campo.dispatchEvent(new InputEvent("input", { bubbles: true, data: texto }));
    }
  }

  function apertarEnter() {
    const campo = campoDeMensagem();
    if (!campo) return;
    const evento = new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true });
    campo.dispatchEvent(evento);
    if (campo.tagName === "TEXTAREA") {
      campo.dispatchEvent(new KeyboardEvent("keypress", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }));
    }
  }

  function botaoEnviar() {
    const seletores = [
      '[data-testid="send"]',
      'button[aria-label*="Enviar" i]',
      'button[aria-label*="Send" i]',
      'button[type="submit"]',
    ];
    for (const sel of seletores) {
      const el = document.querySelector(sel);
      if (el) return el;
    }
    return null;
  }

  async function enviarResposta(tarefa) {
    const campo = campoDeMensagem();
    if (!campo) return false;
    digitar(campo, tarefa.texto || "");
    await new Promise((r) => setTimeout(r, 350));
    const botao = botaoEnviar();
    if (botao && !botao.disabled) {
      botao.click();
    } else {
      apertarEnter();
    }
    return true;
  }

  // ----------------------------------------------------- tarefas do assistente
  async function buscarTarefas() {
    try {
      const resp = await fetch(API + "/tarefas");
      if (!resp.ok) return [];
      const dados = await resp.json();
      return dados.tarefas || [];
    } catch (e) {
      return [];
    }
  }

  async function aplicarTarefas() {
    const tarefas = await buscarTarefas();
    for (const tarefa of tarefas) {
      if (!tarefa || !tarefa.texto) continue;
      if (tarefa.servico && tarefa.servico !== servicoAtual()) continue;
      try {
        await enviarResposta(tarefa);
        await post("/ping", { canais: [servicoAtual()] });
      } catch (e) {
        /* tenta de novo no proximo ciclo */
      }
    }
  }

  // ----------------------------------------------------------------- ciclo
  async function ciclo() {
    try {
      const achados = conversasNaoLidas();
      for (const achado of achados) {
        await avisar(achado);
      }
      await aplicarTarefas();
    } catch (e) {
      /* ignora: a pagina pode estar mudando */
    }
  }

  function iniciar() {
    setInterval(ciclo, 4000);
    setTimeout(ciclo, 2000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else {
    iniciar();
  }
})();
