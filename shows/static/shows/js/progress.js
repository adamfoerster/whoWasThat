// Progresso, aviso de spoilers e modais.
// localStorage "wwt_progress" = { "<slug>": <episódio atual> }
// Progresso = episódio em que o usuário está. Voltar diminui; avançar além dele pede confirmação.
(function () {
  "use strict";
  const KEY = "wwt_progress";
  const body = document.body;
  const loggedIn = body.dataset.loggedIn === "true";

  const serverEl = document.getElementById("server-progress");
  const parsed = serverEl ? JSON.parse(serverEl.textContent) : null;
  const server = parsed && typeof parsed === "object" ? parsed : {};

  // ---------- 0) Indicador de carregamento ----------
  // Ao sair para outra página do site (link ou formulário), mostra barra + spinner se a próxima
  // página demorar mais que LOADING_DELAY_MS. Não bloqueia nada; some no pagehide/pageshow
  // (inclusive ao voltar pelo cache do navegador). Sem timeout: no Render free a partida a frio
  // pode demorar mais que qualquer limite razoável. Para excluir um link/form: data-no-loading.
  const LOADING_DELAY_MS = 150;
  const loader = document.querySelector("[data-page-loading]");
  let loadingTimer = null;
  function showLoading() {
    if (!loader || loadingTimer) return;
    loadingTimer = setTimeout(() => {
      document.documentElement.classList.add("is-page-loading");
      const main = document.querySelector("main");
      if (main) main.setAttribute("aria-busy", "true");
      const text = loader.querySelector("[data-page-loading-text]");
      if (text) text.textContent = loader.dataset.label || "";
    }, LOADING_DELAY_MS);
  }
  function hideLoading() {
    clearTimeout(loadingTimer);
    loadingTimer = null;
    document.documentElement.classList.remove("is-page-loading");
    const main = document.querySelector("main");
    if (main) main.removeAttribute("aria-busy");
    const text = loader && loader.querySelector("[data-page-loading-text]");
    if (text) text.textContent = "";
  }
  // Só navegações reais para o mesmo site (não âncora na mesma página, mailto:, outro domínio...).
  function navigatesAway(url) {
    if (url.protocol !== "http:" && url.protocol !== "https:") return false;
    if (url.origin !== location.origin) return false;
    const samePage = url.pathname === location.pathname && url.search === location.search;
    return !(samePage && (url.hash || url.href.endsWith("#")));
  }
  // Fase de bolha: roda depois dos tratadores dos links (§2), então vê o preventDefault deles.
  document.addEventListener("click", (ev) => {
    if (ev.defaultPrevented || ev.button !== 0) return;
    if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    const a = ev.target instanceof Element ? ev.target.closest("a[href]") : null;
    if (!a || a.closest("[data-no-loading]")) return;
    const target = a.getAttribute("target");
    if ((target && target !== "_self") || a.hasAttribute("download")) return;
    let url;
    try { url = new URL(a.href, location.href); } catch (e) { return; }
    if (!navigatesAway(url)) return;
    // Link dentro de um modal aberto (ex.: "Sugerir foto" no #person-dialog): fecha o modal,
    // senão o indicador fica escondido atrás dele e do fundo escurecido.
    const dlg = a.closest("dialog[open]");
    if (dlg) dlg.close();
    showLoading();
  });
  // Formulário inválido (required) nem dispara "submit"; method="dialog" só fecha o modal.
  document.addEventListener("submit", (ev) => {
    const form = ev.target;
    if (ev.defaultPrevented || !(form instanceof HTMLFormElement) || form.closest("[data-no-loading]")) return;
    const sub = ev.submitter;
    const method = ((sub && sub.getAttribute("formmethod")) || form.getAttribute("method") || "").toLowerCase();
    if (method === "dialog") return;
    const target = (sub && sub.getAttribute("formtarget")) || form.getAttribute("target");
    if (target && target !== "_self") return;
    // getAttribute, não form.action: um campo chamado "action" sombrearia a propriedade.
    const action = (sub && sub.getAttribute("formaction")) || form.getAttribute("action") || location.href;
    let url;
    try { url = new URL(action, location.href); } catch (e) { return; }
    if (navigatesAway(url)) showLoading();
  });
  window.addEventListener("pageshow", hideLoading);
  window.addEventListener("pagehide", hideLoading);

  // ---------- armazenamento ----------
  function readLocal() {
    try {
      const v = JSON.parse(localStorage.getItem(KEY));
      return v && typeof v === "object" ? v : {};
    } catch (e) {
      return {};
    }
  }
  function writeLocal(data) {
    try {
      localStorage.setItem(KEY, JSON.stringify(data));
    } catch (e) {}
  }
  // Logado, a conta manda; anônimo, o navegador.
  function progressMap() {
    return loggedIn ? Object.assign(readLocal(), server) : readLocal();
  }
  function csrfToken() {
    const m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  function post(url, payload) {
    return fetch(url, {
      method: "POST",
      keepalive: true, // continua mesmo se a página navegar em seguida
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
      body: JSON.stringify(payload),
    }).then((r) => (r.ok ? r.json() : null));
  }
  function save(slug, number) {
    const local = readLocal();
    local[slug] = number;
    writeLocal(local);
    if (loggedIn && server[slug] !== number) {
      server[slug] = number;
      post(body.dataset.setUrl, { show: slug, episode: number });
    }
  }

  // ---------- 1) Logado: copia para a conta o que foi visto neste navegador ----------
  if (loggedIn) {
    const local = readLocal();
    const pending = Object.fromEntries(Object.entries(local).filter(([slug]) => !(slug in server)));
    if (Object.keys(pending).length) {
      post(body.dataset.syncUrl, pending).then((data) => {
        if (data) Object.assign(server, data.progress);
        writeLocal(Object.assign(readLocal(), server));
      });
    } else {
      writeLocal(Object.assign(local, server));
    }
  }

  // ---------- 2) Página de episódio ----------
  const slug = body.dataset.showSlug;
  const current = parseInt(body.dataset.episodeNumber || "0", 10);
  const spoilerDialog = document.getElementById("spoiler-dialog");

  function askSpoiler(target, known) {
    // Resolve true se o usuário confirmar. Sem <dialog>, cai no confirm() nativo.
    const [title, text] = spoilerDialog.querySelectorAll("[data-template]");
    const fill = (el) => el.dataset.template.replace("__N__", target).replace("__C__", known);
    title.textContent = fill(title);
    text.textContent = fill(text);
    if (typeof spoilerDialog.showModal !== "function") {
      return Promise.resolve(window.confirm(title.textContent + "\n\n" + text.textContent));
    }
    return new Promise((resolve) => {
      spoilerDialog.returnValue = "";
      spoilerDialog.addEventListener("close", () => resolve(spoilerDialog.returnValue === "confirm"), { once: true });
      spoilerDialog.showModal();
    });
  }
  function episodeUrl(n) {
    const a = document.querySelector(`.ep-link[data-ep-number="${n}"]`);
    return a ? a.href : null;
  }

  if (slug && current) {
    const known = progressMap()[slug] || 1;
    if (current > known) {
      // Chegou por URL direta num episódio à frente do progresso.
      askSpoiler(current, known).then((ok) => {
        if (ok) {
          save(slug, current);
          document.documentElement.classList.remove("spoiler-guard");
        } else {
          showLoading();
          window.location.replace(episodeUrl(known) || "/");
        }
      });
    } else {
      save(slug, current);
    }

    // Links para outros episódios: avançar pergunta, voltar não.
    document.querySelectorAll("a[data-ep-number]").forEach((a) => {
      a.addEventListener("click", (ev) => {
        const target = parseInt(a.dataset.epNumber, 10);
        if (target <= current) return;
        ev.preventDefault();
        askSpoiler(target, current).then((ok) => {
          if (!ok) return;
          save(slug, target); // grava antes para a próxima página não perguntar de novo
          showLoading();
          window.location.href = a.href;
        });
      });
    });

    // Modal de participante (o link funciona como página sem JS).
    const personDialog = document.getElementById("person-dialog");
    if (personDialog && typeof personDialog.showModal === "function") {
      document.querySelectorAll("a[data-person]").forEach((a) => {
        a.addEventListener("click", (ev) => {
          const tpl = document.getElementById("person-" + a.dataset.person);
          if (!tpl) return;
          ev.preventDefault();
          personDialog.querySelector("form").replaceChildren(tpl.content.cloneNode(true));
          personDialog.showModal();
        });
      });
      // Clicar fora do conteúdo fecha.
      personDialog.addEventListener("click", (ev) => {
        if (ev.target === personDialog) personDialog.close();
      });
    }
  }

  // ---------- 3) Home e seletor de temporadas: links, tags e "Acompanhando" ----------
  // Os cards (a[data-show-link]) recebem link e tag; o "Acompanhando" vem do índice #show-index,
  // que inclui temporadas sem card na home (séries com 2+ temporadas).
  const cards = document.querySelectorAll("a[data-show-link]");
  const indexEl = document.getElementById("show-index");
  if (cards.length || indexEl) {
    const progress = progressMap();

    cards.forEach((card) => {
      const n = progress[card.dataset.showLink];
      if (!n) return;
      card.href = `${card.dataset.showUrl}ep/${n}/`;
      const tag = card.querySelector("[data-follow-tag]");
      tag.querySelector("[data-follow-ep]").textContent = n;
      tag.hidden = false;
    });

    const followingSection = document.getElementById("following");
    const grid = document.getElementById("following-grid");
    const tpl = document.getElementById("follow-card-template");
    if (indexEl && grid && tpl && followingSection) {
      let index = {};
      try {
        index = JSON.parse(indexEl.textContent) || {};
      } catch (e) {
        index = {};
      }
      const rendered = new Set([...grid.querySelectorAll("a")].map((a) => a.getAttribute("href")));
      Object.keys(index).forEach((slug) => {
        const n = progress[slug];
        const show = index[slug];
        if (!n || rendered.has(show.url)) return;
        const total = parseInt(show.total, 10) || 1;
        const node = tpl.content.firstElementChild.cloneNode(true);
        node.href = `${show.url}ep/${n}/`;
        node.querySelector(".follow-card__name").textContent = show.name;
        node.querySelector(".mono").textContent = `EP ${n} / ${total}`;
        node.querySelector(".progress > span").style.width = Math.round((100 * n) / total) + "%";
        grid.appendChild(node);
        followingSection.hidden = false;
      });
    }
  }

  // ---------- 4) Seletor de idioma envia ao trocar ----------
  document.querySelectorAll("select[data-autosubmit]").forEach((s) => {
    s.addEventListener("change", () => {
      showLoading();
      s.form.submit();
    });
  });
  // Em telas estreitas (mesmo breakpoint do app.css) o seletor mostra só a sigla.
  const narrow = window.matchMedia("(max-width: 600px)");
  const langOptions = document.querySelectorAll("#lang-select option[data-short]");
  const applyLangLabels = () => langOptions.forEach((o) => {
    if (!o.dataset.full) o.dataset.full = o.textContent;
    o.textContent = narrow.matches ? o.dataset.short : o.dataset.full;
  });
  applyLangLabels();
  narrow.addEventListener("change", applyLangLabels);

  // ---------- 5) Busca nas listas (filtra no navegador) ----------
  // O texto pesquisado vem pronto do servidor em data-search; ignora maiúsculas e acentos.
  const fold = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  document.querySelectorAll("input[data-search-input]").forEach((input) => {
    const list = document.getElementById(input.getAttribute("aria-controls"));
    if (!list) return;
    const items = [...list.querySelectorAll(":scope > [data-search]")].map((el) => [el, fold(el.dataset.search)]);
    const empty = list.parentElement.querySelector("[data-search-empty]");
    const apply = () => {
      const q = fold(input.value.trim());
      let shown = 0;
      items.forEach(([el, text]) => { const ok = !q || text.includes(q); el.hidden = !ok; if (ok) shown++; });
      if (empty) empty.hidden = shown > 0;
    };
    input.hidden = false;
    input.addEventListener("input", apply);
    apply(); // o navegador pode restaurar o texto ao voltar
  });

  // ---------- 6) Pré-visualização da foto sugerida ----------
  // Só o navegador do usuário carrega a URL (o servidor nunca a busca). A <img> de prévia não tem
  // data-img-fallback: o tratador global a removeria e ela não serviria para a próxima URL.
  const compare = document.querySelector("[data-photo-preview]");
  const previewInput = document.querySelector("input[data-preview-input]");
  if (compare && previewInput) {
    const figure = compare.querySelector("[data-preview-figure]");
    const img = compare.querySelector("img[data-preview-img]");
    const err = compare.querySelector("[data-preview-error]");
    const update = () => {
      const url = previewInput.value.trim();
      if (/^https:\/\/\S+$/.test(url)) {
        if (img.getAttribute("src") !== url) { img.hidden = true; err.hidden = true; img.src = url; }
      } else {
        img.removeAttribute("src"); img.hidden = true; err.hidden = true;
      }
    };
    img.addEventListener("load", () => { img.hidden = false; err.hidden = true; });
    img.addEventListener("error", () => {
      if (img.getAttribute("src") !== previewInput.value.trim()) return;
      img.hidden = true; err.hidden = false;
    });
    let timer;
    previewInput.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(update, 300); });
    previewInput.addEventListener("change", () => { clearTimeout(timer); update(); });
    figure.hidden = false;
    update(); // re-render 400: o campo já vem preenchido
  }

  // ---------- imagens externas quebradas ----------
  // Foto quebrada: some a <img> e ficam as iniciais. Capa quebrada: some o elemento inteiro.
  document.addEventListener("error", (ev) => {
    const t = ev.target;
    if (t instanceof HTMLImageElement && t.matches("img[data-img-fallback]")) t.remove();
  }, true);
  // Imagens que falharam antes deste script carregar.
  document.querySelectorAll("img[data-img-fallback]").forEach((img) => {
    if (img.complete && img.naturalWidth === 0 && img.getAttribute("src")) img.remove();
  });
})();
