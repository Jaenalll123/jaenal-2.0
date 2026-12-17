/* Pemilih bahasa ID / EN / 中文 — menerjemahkan teks UI tanpa mengubah data. */
(function () {
  const D = window.I18N_DICT || {};
  const TPL = window.I18N_TPL || {};
  const SCOPE = window.I18N_SCOPE || {};
  const kunciSkop = Object.keys(SCOPE).find((k) => location.pathname.indexOf(k) === 0);
  const DS = kunciSkop ? (SCOPE[kunciSkop] || {}) : {};
  const ANGKA = /\d+(?:[.,]\d+)*/g;
  const TEKS_TPL = Object.keys(D).filter((k) => k.includes("{n}")).map((k) => ({
    re: new RegExp("^" + k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
      .replace(/\\\{n\\\}/g, "(.+?)") + "$"),
    map: D[k],
  }));
  const LANGS = [
    { k: "id", label: "ID" },
    { k: "en", label: "EN" },
    { k: "zh", label: "中文" },
  ];
  const urlLang = new URLSearchParams(location.search).get("lang");
  let lang = urlLang || localStorage.getItem("asisten_lang") || "id";
  if (!["id", "en", "zh"].includes(lang)) lang = "id";
  if (urlLang && ["id", "en", "zh"].includes(urlLang)) localStorage.setItem("asisten_lang", urlLang);

  function viaTemplate(key) {
    if (!ANGKA.test(key)) return null;
    ANGKA.lastIndex = 0;
    const angka = key.match(ANGKA) || [];
    const tpl = key.replace(ANGKA, "{n}");
    const map = TPL[tpl] || DS[tpl] || D[tpl];
    if (!map || !map[lang]) return null;
    let i = 0;
    return map[lang].replace(/\{n\}/g, () => (i < angka.length ? angka[i++] : ""));
  }

  function viaText(key) {
    for (const p of TEKS_TPL) {
      if (!p.map[lang]) continue;
      const m = key.match(p.re);
      if (!m) continue;
      let i = 1;
      return p.map[lang].replace(/\{n\}/g, () => (i < m.length ? m[i++] : ""));
    }
    return null;
  }

  function trKey(key) {
    if (lang === "id") return key;
    if (DS[key] && DS[key][lang]) return DS[key][lang];
    if (D[key] && D[key][lang]) return D[key][lang];
    return viaTemplate(key) || viaText(key) || key;
  }

  const t = (s) => trKey(s);

  function terjemah(root) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(node) {
        if (!node.nodeValue || !node.nodeValue.trim()) return NodeFilter.FILTER_REJECT;
        const p = node.parentElement;
        if (!p) return NodeFilter.FILTER_REJECT;
        if (/^(SCRIPT|STYLE|TEXTAREA|CODE|PRE)$/.test(p.tagName)) return NodeFilter.FILTER_REJECT;
        if (p.closest("#i18n-switch, .no-i18n")) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((n) => {
      if (n.__asli === undefined) n.__asli = n.nodeValue;
      const asli = n.__asli;
      const asliTrim = asli.trim();
      const key = asliTrim.replace(/\s+/g, " ");
      const hasil = trKey(key);
      n.nodeValue = hasil === key ? asli : asli.replace(asliTrim, hasil);
    });

    root.querySelectorAll("[placeholder]").forEach((el) => {
      if (el.closest("#i18n-switch, .no-i18n")) return;
      if (el.dataset.asliPh === undefined) el.dataset.asliPh = el.placeholder;
      el.placeholder = trKey(el.dataset.asliPh.trim());
    });
    root.querySelectorAll("[title]").forEach((el) => {
      if (el.closest("#i18n-switch, .no-i18n")) return;
      if (el.dataset.asliTitle === undefined) el.dataset.asliTitle = el.title;
      el.title = trKey(el.dataset.asliTitle.trim());
    });
    root.querySelectorAll("[aria-label]").forEach((el) => {
      if (el.closest("#i18n-switch, .no-i18n")) return;
      if (el.dataset.asliAria === undefined) el.dataset.asliAria = el.getAttribute("aria-label");
      el.setAttribute("aria-label", trKey(String(el.dataset.asliAria).trim()));
    });
    root.querySelectorAll('input[type="button"], input[type="submit"]').forEach((el) => {
      if (el.dataset.asliVal === undefined) el.dataset.asliVal = el.value;
      el.value = trKey(String(el.dataset.asliVal).trim());
    });
    root.querySelectorAll("img[alt]").forEach((el) => {
      if (el.dataset.asliAlt === undefined) el.dataset.asliAlt = el.alt;
      el.alt = trKey(String(el.dataset.asliAlt).trim());
    });
  }

  function tombol() {
    let box = document.getElementById("i18n-switch");
    if (!box) {
      box = document.createElement("div");
      box.id = "i18n-switch";
      box.className = "no-i18n";
      box.innerHTML = LANGS.map((l) =>
        `<button type="button" data-lang="${l.k}">${l.label}</button>`).join("");
      document.body.appendChild(box);
      box.addEventListener("click", (e) => {
        const b = e.target.closest("button[data-lang]");
        if (!b) return;
        setLang(b.dataset.lang);
      });
    }
    box.querySelectorAll("button").forEach((b) => {
      b.classList.toggle("on", b.dataset.lang === lang);
    });
  }

  function setLang(k) {
    lang = k;
    localStorage.setItem("asisten_lang", k);
    tombol();
    terjemah(document.body);
    document.dispatchEvent(new CustomEvent("i18n:change", { detail: { lang: k } }));
  }

  function pasangGaya() {
    const st = document.createElement("style");
    st.textContent = `
      #i18n-switch{position:fixed;right:14px;bottom:14px;z-index:9999;display:flex;gap:2px;
        background:#14161f;border:1px solid #2b3040;border-radius:999px;padding:3px;
        box-shadow:0 6px 18px rgba(0,0,0,.25);font-family:inherit}
      #i18n-switch button{background:transparent;border:0;color:#c7d2e4;font-size:11px;
        padding:5px 9px;border-radius:999px;cursor:pointer;font-weight:600}
      #i18n-switch button.on{background:#f4b400;color:#332700}
      #i18n-switch button:hover{color:#fff}
      @media print{#i18n-switch{display:none}}`;
    document.head.appendChild(st);
  }

  function mulai() {
    pasangGaya();
    tombol();
    terjemah(document.body);
    document.documentElement.lang = lang === "zh" ? "zh-CN" : lang;

    const obs = new MutationObserver((mut) => {
      clearTimeout(obs._t);
      obs._t = setTimeout(() => mut.forEach((m) => m.addedNodes.forEach((n) => {
        if (n.nodeType === 1) terjemah(n);
        else if (n.nodeType === 3 && n.parentElement) terjemah(n.parentElement);
      })), 60);
    });
    obs.observe(document.body, { childList: true, subtree: true });

    document.addEventListener("i18n:change", (e) => {
      document.documentElement.lang = e.detail.lang === "zh" ? "zh-CN" : e.detail.lang;
    });
  }

  window.t = t;
  window.setLang = setLang;
  window.getLang = () => lang;

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mulai);
  } else {
    mulai();
  }
})();
