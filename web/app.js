/* Asisten Data - front-end tanpa framework */
const $ = (s) => document.querySelector(s);
const messagesEl = $("#messages");
const inputEl = $("#input");
const sendBtn = $("#sendBtn");
const chatEl = $("#chat");

let meta = null;
let history = [];
let busy = false;
let attachments = [];

/* ---------------- utilitas ---------------- */
const esc = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function inlineMd(t) {
  return t
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[\s(])\*([^*\n]+)\*(?=[\s.,;:)]|$)/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
}

function tableHtml(rows) {
  const cells = (l) => l.replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
  const head = cells(rows[0]);
  const body = rows.slice(2).map(cells);
  let h = '<div class="table-wrap"><table><thead><tr>';
  h += head.map((c) => `<th>${inlineMd(c)}</th>`).join("");
  h += "</tr></thead><tbody>";
  for (const r of body) {
    h += "<tr>" + head.map((_, i) => `<td>${inlineMd(r[i] ?? "")}</td>`).join("") + "</tr>";
  }
  return h + "</tbody></table></div>";
}

function mermaidHtml(teks) {
  const baris = teks.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  const pie = baris.find((b) => /^pie\b/i.test(b));
  if (pie) {
    let judul = pie.replace(/^pie\s*/i, "").replace(/^title\s*/i, "").trim();
    const labels = [], data = [];
    for (const b of baris) {
      const m = b.match(/^["']?(.+?)["']?\s*:\s*([\d.,]+)\s*$/);
      if (m && !/^pie\b/i.test(b) && !b.toLowerCase().startsWith("title")) {
        labels.push(m[1].trim());
        data.push(Number(m[2].replace(/\./g, "").replace(",", ".")) || 0);
      }
    }
    if (labels.length >= 2) {
      let pasangan = labels.map((l, i) => ({ l, v: data[i] })).sort((a, b) => b.v - a.v);
      if (pasangan.length > 8) {
        const lain = pasangan.slice(7).reduce((a, b) => a + b.v, 0);
        pasangan = pasangan.slice(0, 7).concat([{ l: "Lainnya", v: lain }]);
      }
      return renderChart({
        type: "doughnut", title: judul,
        labels: pasangan.map((p) => p.l),
        series: [{ name: "Total", data: pasangan.map((p) => p.v) }],
      });
    }
  }
  return `<div class="chart-map-fallback">Grafik tidak dapat ditampilkan. Tanyakan ulang dengan kata
    “grafik” agar sistem membuatkan chart otomatis.</div>`;
}

function mdToHtml(src) {
  const lines = esc(src).split(/\r?\n/);
  const out = [];
  let i = 0;
  const isBlockStart = (l) =>
    /^\s*$/.test(l) || /^\|/.test(l) || /^###?\s/.test(l) || /^&gt;/.test(l) ||
    /^[-*]\s/.test(l) || /^\d+\.\s/.test(l) || /^```/.test(l);

  while (i < lines.length) {
    const line = lines[i];
    if (/^\s*$/.test(line)) { i++; continue; }

    if (/^```/.test(line)) {
      const bahasa = line.replace(/^```/, "").trim().toLowerCase();
      const buf = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      if (bahasa.startsWith("mermaid")) {
        out.push(mermaidHtml(buf.join("\n")));
      } else {
        out.push(`<pre class="code"><code>${buf.join("\n")}</code></pre>`);
      }
      continue;
    }

    if (/^\|/.test(line) && i + 1 < lines.length && /^\|[\s:|-]+\|?\s*$/.test(lines[i + 1])) {
      const rows = [];
      while (i < lines.length && /^\|/.test(lines[i])) rows.push(lines[i++]);
      out.push(tableHtml(rows));
      continue;
    }
    if (/^###\s/.test(line)) { out.push(`<h3>${inlineMd(line.replace(/^###\s/, ""))}</h3>`); i++; continue; }
    if (/^##\s/.test(line)) { out.push(`<h3>${inlineMd(line.replace(/^##\s/, ""))}</h3>`); i++; continue; }
    if (/^&gt;\s?/.test(line)) {
      const buf = [];
      while (i < lines.length && /^&gt;\s?/.test(lines[i])) buf.push(lines[i++].replace(/^&gt;\s?/, ""));
      out.push(`<blockquote>${inlineMd(buf.join(" "))}</blockquote>`);
      continue;
    }
    if (/^[-*]\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^[-*]\s/.test(lines[i])) items.push(lines[i++].replace(/^[-*]\s/, ""));
      out.push("<ul>" + items.map((x) => `<li>${inlineMd(x)}</li>`).join("") + "</ul>");
      continue;
    }
    if (/^\d+\.\s/.test(line)) {
      const items = [];
      while (i < lines.length && /^\d+\.\s/.test(lines[i])) items.push(lines[i++].replace(/^\d+\.\s/, ""));
      out.push("<ol>" + items.map((x) => `<li>${inlineMd(x)}</li>`).join("") + "</ol>");
      continue;
    }
    const buf = [];
    while (i < lines.length && !isBlockStart(lines[i])) buf.push(lines[i++]);
    if (!buf.length) { buf.push(lines[i++]); }
    out.push(`<p>${inlineMd(buf.join("<br>"))}</p>`);
  }
  return out.join("");
}

function scrollBottom() {
  requestAnimationFrame(() => { chatEl.scrollTop = chatEl.scrollHeight; });
}

/* ---------------- render pesan ---------------- */
function clearEmpty() {
  const e = messagesEl.querySelector(".empty");
  if (e) e.remove();
}

function emptyState() {
  const ex = (meta?.examples || []).slice(0, 4);
  const suggestions = ex.length
    ? ex
    : ["Berapa jumlah baris di tiap tabel?", "Tampilkan 10 data terbaru", "Apa saja isi database ini?"];
  messagesEl.innerHTML = `
    <div class="empty">
      <div class="empty-icon">
        <svg viewBox="0 0 24 24" width="28" height="28">
          <path d="M4 6c0-1.1 3.6-2 8-2s8 .9 8 2-3.6 2-8 2-8-.9-8-2Z" fill="none" stroke="currentColor" stroke-width="1.7"/>
          <path d="M4 6v6c0 1.1 3.6 2 8 2s8-.9 8-2V6M4 12v6c0 1.1 3.6 2 8 2s8-.9 8-2v-6" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>
        </svg>
      </div>
      <h2>Halo, ada yang bisa saya cari?</h2>
      <p>Tanyakan apa saja tentang database Anda dengan bahasa sehari-hari.
         Saya akan menyusun query, mengambil datanya, lalu menjelaskan hasilnya.</p>
      <div class="chips">
        ${suggestions.map((s) => `<button class="chip" data-q="${esc(s)}">${esc(s)}</button>`).join("")}
      </div>
    </div>`;
}

function addUser(text) {
  const el = document.createElement("div");
  el.className = "msg user";
  el.innerHTML = `<div class="bubble"></div>`;
  el.querySelector(".bubble").textContent = text;
  messagesEl.appendChild(el);
  scrollBottom();
}

function addAssistant() {
  const el = document.createElement("div");
  el.className = "msg assistant";
  el.innerHTML = `<div class="avatar">A</div><div class="bubble"></div>`;
  messagesEl.appendChild(el);
  scrollBottom();
  return el.querySelector(".bubble");
}

function showThinking(bubble) {
  bubble.innerHTML = `<div class="typing"><i></i><i></i><i></i></div>`;
}

function rowsTable(result) {
  if (!result.columns?.length || !result.rows?.length) return "";
  const rows = result.rows.slice(0, 50);
  let h = '<div class="table-wrap"><table><thead><tr>';
  h += result.columns.map((c) => `<th>${esc(c)}</th>`).join("");
  h += "</tr></thead><tbody>";
  for (const r of rows) {
    h += "<tr>" + r.map((v) => `<td>${v === null ? "<span class='muted'>null</span>" : esc(v)}</td>`).join("") + "</tr>";
  }
  h += "</tbody></table></div>";
  return h;
}

const WARNA_CHART = ["#4f46e5", "#f4b400", "#12a150", "#e5484d", "#0ea5e9"];

function angkaRingkas(n) {
  const a = Math.abs(n);
  if (a >= 1e9) return (n / 1e9).toFixed(1).replace(".", ",") + " M";
  if (a >= 1e6) return (n / 1e6).toFixed(1).replace(".", ",") + " jt";
  if (a >= 1e3) return (n / 1e3).toFixed(0) + " rb";
  return String(Math.round(n));
}

function renderChart(spec) {
  if (!spec || !spec.labels?.length || !spec.series?.length) return "";
  const lapis = spec.series.slice(0, 3);
  if (spec.type === "doughnut") return chartDoughnut(spec, lapis);
  if (spec.type === "line") return chartLine(spec, lapis);
  return chartBar(spec, lapis);
}

function legenda(lapis) {
  if (lapis.length < 2) return "";
  return `<div class="chart-legend">${lapis
    .map((s, i) => `<span><i style="background:${WARNA_CHART[i % WARNA_CHART.length]}"></i>${esc(s.name)}</span>`)
    .join("")}</div>`;
}

function chartBar(spec, lapis) {
  const W = 680, H = 300, padL = 52, padR = 12, padT = 14, padB = 64;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const n = spec.labels.length;
  const max = Math.max(...lapis.flatMap((s) => s.data), 1);
  const y = (v) => padT + innerH - (v / max) * innerH;
  const groupW = innerW / n;
  const barW = Math.max(3, (groupW * 0.68) / lapis.length);

  const grid = [0, 0.25, 0.5, 0.75, 1]
    .map((f) => {
      const v = max * f;
      return `<line x1="${padL}" y1="${y(v)}" x2="${W - padR}" y2="${y(v)}" stroke="#eef0f6"/>
        <text x="${padL - 6}" y="${y(v) + 3}" text-anchor="end" font-size="9" fill="#9aa1b1">${angkaRingkas(v)}</text>`;
    })
    .join("");

  let bars = "";
  spec.labels.forEach((label, i) => {
    lapis.forEach((s, k) => {
      const x = padL + i * groupW + groupW * 0.16 + k * barW;
      const h = Math.max(1, padT + innerH - y(s.data[i]));
      bars += `<rect x="${x.toFixed(1)}" y="${y(s.data[i]).toFixed(1)}" width="${barW.toFixed(1)}"
        height="${h.toFixed(1)}" rx="2" fill="${WARNA_CHART[k % WARNA_CHART.length]}"><title>${esc(label)} · ${esc(s.name)}: ${s.data[i]}</title></rect>`;
    });
  });

  const rotate = n > 7;
  const labels = spec.labels
    .map((label, i) => {
      const x = padL + i * groupW + groupW / 2;
      const text = label.length > 16 ? label.slice(0, 15) + "…" : label;
      return rotate
        ? `<text x="${x}" y="${H - padB + 12}" font-size="8.5" fill="#6b7280" text-anchor="end" transform="rotate(-32 ${x} ${H - padB + 12})">${esc(text)}</text>`
        : `<text x="${x}" y="${H - padB + 16}" font-size="8.5" fill="#6b7280" text-anchor="middle">${esc(text)}</text>`;
    })
    .join("");

  return `<div class="chart-box-chat"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
      ${grid}${bars}${labels}</svg>${legenda(lapis)}</div>`;
}

function chartLine(spec, lapis) {
  const W = 680, H = 300, padL = 52, padR = 14, padT = 14, padB = 50;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const n = spec.labels.length;
  const max = Math.max(...lapis.flatMap((s) => s.data), 1);
  const x = (i) => padL + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW);
  const y = (v) => padT + innerH - (v / max) * innerH;

  const grid = [0, 0.25, 0.5, 0.75, 1]
    .map((f) => {
      const v = max * f;
      return `<line x1="${padL}" y1="${y(v)}" x2="${W - padR}" y2="${y(v)}" stroke="#eef0f6"/>
        <text x="${padL - 6}" y="${y(v) + 3}" text-anchor="end" font-size="9" fill="#9aa1b1">${angkaRingkas(v)}</text>`;
    })
    .join("");

  const lines = lapis
    .map((s, k) => {
      const pts = s.data.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
      const dots = s.data
        .map((v, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(v).toFixed(1)}" r="3" fill="${WARNA_CHART[k % WARNA_CHART.length]}"><title>${esc(spec.labels[i])}: ${v}</title></circle>`)
        .join("");
      return `<polyline points="${pts}" fill="none" stroke="${WARNA_CHART[k % WARNA_CHART.length]}"
        stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>${dots}`;
    })
    .join("");

  const step = Math.ceil(n / 8);
  const labels = spec.labels
    .map((label, i) =>
      i % step === 0
        ? `<text x="${x(i)}" y="${H - 14}" font-size="8.5" fill="#6b7280" text-anchor="middle">${esc(label.slice(0, 12))}</text>`
        : "")
    .join("");

  return `<div class="chart-box-chat"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
      ${grid}${lines}${labels}</svg>${legenda(lapis)}</div>`;
}

function chartDoughnut(spec, lapis) {
  const size = 240, r = 88, c = 2 * Math.PI * r;
  const data = lapis[0].data;
  const total = data.reduce((a, b) => a + b, 0) || 1;
  let offset = 0;
  const slices = data
    .map((v, i) => {
      const len = (v / total) * c;
      const html = `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none"
        stroke="${WARNA_CHART[i % WARNA_CHART.length]}" stroke-width="34"
        stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-offset}"><title>${esc(spec.labels[i])}: ${v}</title></circle>`;
      offset += len;
      return html;
    })
    .join("");

  const legend = spec.labels
    .map((label, i) => `<li><i style="background:${WARNA_CHART[i % WARNA_CHART.length]}"></i>
        <span>${esc(label)}</span><b>${angkaRingkas(data[i])}</b></li>`)
    .join("");

  return `<div class="chart-donut-wrap">
      <svg viewBox="0 0 ${size} ${size}" width="${size}" height="${size}" style="transform:rotate(-90deg)">${slices}</svg>
      <ul class="chart-donut-legend">${legend}</ul>
    </div>`;
}

let leafletSiap = null;

function muatLeaflet() {
  if (leafletSiap) return leafletSiap;
  leafletSiap = new Promise((resolve, reject) => {
    if (window.L) { resolve(); return; }
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
    document.head.appendChild(css);
    const js = document.createElement("script");
    js.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
    js.onload = () => resolve();
    js.onerror = () => reject(new Error("gagal memuat peta"));
    document.head.appendChild(js);
  });
  return leafletSiap;
}

async function gambarChatMap(elId, spec) {
  const el = document.getElementById(elId);
  if (!el) return;
  try {
    await muatLeaflet();
  } catch {
    el.innerHTML = '<div class="chart-map-fallback">Peta butuh koneksi internet.</div>';
    return;
  }
  const peta = L.map(el, { zoomControl: true, scrollWheelZoom: false });
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18, attribution: "© OpenStreetMap",
  }).addTo(peta);

  const asal = spec.center;
  const bgWarna = (t, i) =>
    i === 0 ? "#e5484d" : i === 1 ? "#f59e0b"
      : (t.jenis || "").toLowerCase().includes("gudang") ? "#1d4ed8" : "#12a150";
  const ikon = (label, bg) => L.divIcon({
    className: "",
    html: `<div style="background:${bg};color:#fff;width:${label === "B" ? 30 : 26}px;height:${label === "B" ? 30 : 26}px;
      border-radius:50%;display:flex;align-items:center;justify-content:center;
      font:700 ${label === "B" ? 13 : 12}px Inter,sans-serif;border:2px solid #fff;
      box-shadow:0 2px 6px rgba(0,0,0,.3)">${label}</div>`,
    iconSize: [30, 30], iconAnchor: [15, 15],
  });

  const garis = [];
  let markerTerdekat = null;

  spec.titik.forEach((t, i) => {
    const m = L.marker([t.lat, t.lon], { icon: ikon(t.label, bgWarna(t, i)) })
      .bindPopup(`<b>${t.label}. ${t.nama}</b><br>${t.kode || ""}<br>
        Jarak lurus: <b>${t.jarak_km} km</b>${t.jenis ? "<br>" + t.jenis : ""}`)
      .addTo(peta);
    if (i === 1) markerTerdekat = m;
    garis.push([t.lat, t.lon]);
    if (i > 1) {
      L.polyline([[asal[0], asal[1]], [t.lat, t.lon]], {
        color: "#9aa1b1", weight: 1.4, dashArray: "5 6", opacity: 0.8,
      }).bindTooltip(`${t.jarak_km} km (lurus)`).addTo(peta);
    }
  });

  // rute kendaraan ke gudang terdekat (OSRM)
  const terdekat = spec.titik[1];
  if (terdekat) {
    const gambarLurus = () => L.polyline([[asal[0], asal[1]], [terdekat.lat, terdekat.lon]], {
      color: "#1d4ed8", weight: 3, opacity: 0.9,
    }).bindTooltip(`${terdekat.jarak_km} km`).addTo(peta);

    fetch(`/api/rute?dari=${asal[0]},${asal[1]}&ke=${terdekat.lat},${terdekat.lon}`)
      .then((r) => r.json())
      .then((d) => {
        if (!d.ok || !d.geometri?.length) { gambarLurus(); return; }
        L.polyline(d.geometri, { color: "#1d4ed8", weight: 5, opacity: 0.9 })
          .bindTooltip(`${d.jarak_km} km · ${d.menit} mnt`).addTo(peta);

        const info = L.control({ position: "bottomleft" });
        info.onAdd = () => {
          const div = L.DomUtil.create("div", "rute-info");
          div.innerHTML = `<div class="rute-info-title">★ Rekomendasi: ${terdekat.label} · ${terdekat.nama}</div>
            <div class="rute-info-sub">${d.jarak_km} km · ${d.menit} menit (rute kendaraan)</div>`;
          L.DomEvent.disableClickPropagation(div);
          return div;
        };
        info.addTo(peta);
        if (markerTerdekat) {
          markerTerdekat.setPopupContent(
            `<b>B. ${terdekat.nama}</b><br>${terdekat.kode || ""}<br>
             Rute jalan: <b>${d.jarak_km} km · ${d.menit} menit</b><br>
             <span style="color:#0f8a45">★ Gudang terdekat</span>`);
        }
      })
      .catch(gambarLurus);
  }

  peta.fitBounds(garis, { padding: [28, 28] });
}

function renderAnswer(bubble, result) {
  const mapId = "cmap" + Math.random().toString(36).slice(2, 9);
  const mapHtml = result.map ? `<div class="chat-map" id="${mapId}"></div>` : "";
  const chart = result.chart ? renderChart(result.chart) : "";
  let html = mapHtml + chart + mdToHtml(result.answer || "_(tidak ada jawaban)_");

  if (result.columns?.length) {
    const n = result.rows?.length ?? 0;
    const extra = result.truncated ? " · dipotong" : "";
    html += `<details class="tool"><summary>Lihat data (${n} baris${extra})</summary>${rowsTable(result)}</details>`;
  }
  if (result.sql) {
    html += `<details class="tool"><summary>Query SQL</summary>
      <div class="sqlbox">${esc(result.sql)}<button class="copy-btn" data-copy="${esc(result.sql)}">salin</button></div>
    </details>`;
  }
  bubble.innerHTML = html;
  if (result.map) gambarChatMap(mapId, result.map);
  bubble.querySelectorAll(".copy-btn").forEach((b) => {
    b.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(b.dataset.copy);
        b.textContent = "tersalin ✓";
        setTimeout(() => (b.textContent = "salin"), 1400);
      } catch { b.textContent = "gagal"; }
    });
  });
  scrollBottom();
}

function renderFailure(bubble, message) {
  bubble.innerHTML = `<p>⚠️ ${esc(message)}</p>`;
}

/* ---------------- audit foto ---------------- */
const TIPE_LABEL = {
  realme_store: "Realme Store", sis_35: "SIS 3.5", sis_30: "SIS 3.0",
  erafone: "Erafone", no_counter: "No Counter",
};
const ICON = { sesuai: "✓", tidak: "✗", ragu: "?", na: "–" };

function downscale(dataUrl, maxSide = 1600, quality = 0.85) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      resolve(canvas.toDataURL("image/jpeg", quality));
    };
    img.onerror = () => reject(new Error("FORMAT"));
    img.src = dataUrl;
  });
}

function showBanner(message) {
  let el = document.getElementById("errBanner");
  if (!el) {
    el = document.createElement("div");
    el.id = "errBanner";
    el.className = "err-banner";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.hidden = false;
  clearTimeout(showBanner._t);
  showBanner._t = setTimeout(() => { el.hidden = true; }, 12000);
}

window.addEventListener("error", (e) => {
  showBanner("Kesalahan halaman: " + (e.message || "tidak diketahui"));
});

function readFileAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("read"));
    reader.readAsDataURL(file);
  });
}

function renderAttachBar() {
  const bar = $("#attachBar");
  const strip = $("#attachThumbs");
  if (!bar || !strip) return;
  bar.hidden = attachments.length === 0;
  strip.innerHTML = attachments
    .map((a, i) => `<div class="thumb"><img src="${a.dataUrl}" alt="Foto ${i + 1}">
        <button type="button" data-i="${i}" title="Hapus foto ini">×</button></div>`)
    .join("");
  strip.querySelectorAll("button").forEach((btn) => {
    btn.addEventListener("click", () => {
      attachments.splice(Number(btn.dataset.i), 1);
      renderAttachBar();
    });
  });
}

async function addFiles(fileList) {
  const files = Array.from(fileList || []);
  for (const file of files) {
    if (attachments.length >= 8) {
      showBanner("Maksimal 8 foto per audit.");
      break;
    }
    const name = (file.name || "").toLowerCase();
    if (name.endsWith(".heic") || name.endsWith(".heif") || /heic|heif/.test(file.type || "")) {
      showBanner("Format HEIC/HEIF tidak didukung. Ubah ke JPG/PNG, atau screenshot lalu tempel.");
      continue;
    }
    if (!file.type.startsWith("image/")) {
      showBanner(`"${file.name}" bukan file gambar.`);
      continue;
    }
    if (file.size > 12 * 1024 * 1024) {
      showBanner(`"${file.name}" lebih dari 12 MB.`);
      continue;
    }
    try {
      const raw = await readFileAsDataUrl(file);
      attachments.push({ dataUrl: await downscale(raw), name: file.name });
    } catch {
      showBanner(`"${file.name}" tidak bisa dibaca browser.`);
    }
  }
  renderAttachBar();
  if (attachments.length) inputEl.focus();
}

function clearAttachment() {
  attachments = [];
  renderAttachBar();
  const input = document.getElementById("fileInput");
  if (input) input.value = "";
}

function addUserImages(list, caption) {
  const el = document.createElement("div");
  el.className = "msg user";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  const grid = document.createElement("div");
  grid.className = "user-imgs";
  list.forEach((item) => {
    const img = document.createElement("img");
    img.src = item.dataUrl;
    img.alt = item.name || "Foto display";
    grid.appendChild(img);
  });
  bubble.appendChild(grid);
  if (caption) {
    const p = document.createElement("div");
    p.textContent = caption;
    bubble.appendChild(p);
  }
  el.appendChild(bubble);
  messagesEl.appendChild(el);
  scrollBottom();
}

function renderAudit(bubble, data) {
  const skor = Number(data.skor ?? 0);
  const warna = skor >= 85 ? "#067647" : skor >= 60 ? "#b54708" : "#b42318";
  const temuan = Array.isArray(data.temuan) ? data.temuan : [];
  const rank = { tidak: 0, ragu: 1, sesuai: 2, na: 3 };
  const sorted = [...temuan].sort((a, b) => (rank[a.status] ?? 9) - (rank[b.status] ?? 9));
  const penting = sorted.filter((t) => t.status === "tidak" || t.status === "ragu");

  const li = (t) => `<li class="stag-${esc(t.status)}"><span class="stag">${ICON[t.status] || "-"}</span>
      <b>${esc(t.id)}</b> ${esc(t.bukti || "")}</li>`;

  const label = TIPE_LABEL[data.tipe] || data.tipe;
  bubble.innerHTML = `
    <div class="audit-card">
      <div class="audit-head">
        <div class="score-ring" style="--score:${skor};--ring:${warna}"><span>${skor}</span></div>
        <div>
          <strong style="color:${warna}">${esc(data.status)}</strong>
          <div class="muted small">${esc(label)} · ${data.jumlah_foto || 1} foto · ${esc(data.model || "")}</div>
        </div>
      </div>
      ${data.ringkasan ? `<p>${mdToHtml(data.ringkasan)}</p>` : ""}
      ${penting.length
        ? `<div class="findings-title">Perlu perhatian (${penting.length})</div><ul class="findings">${penting.map(li).join("")}</ul>`
        : `<p class="small" style="color:#067647">Tidak ada pelanggaran terdeteksi pada foto ini.</p>`}
      ${temuan.length
        ? `<details class="tool"><summary>Semua ${temuan.length} kriteria</summary><ul class="findings">${sorted.map(li).join("")}</ul></details>`
        : ""}
      <div class="audit-foot">Hasil tersimpan di tabel <code>audit_foto</code>.</div>
    </div>`;
  scrollBottom();
}

async function sendAudit(caption) {
  const current = attachments.slice();
  clearEmpty();
  addUserImages(current, caption);
  const bubble = addAssistant();
  showThinking(bubble);
  busy = true;
  sendBtn.disabled = true;

  try {
    const res = await fetch("/api/audit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        images: current.map((a) => a.dataUrl),
        tipe: $("#tipeSelect").value,
        store_code: ($("#storeCode")?.value || "").trim().toUpperCase(),
        message: caption || "",
      }),
    });
    const text = await res.text();
    let data;
    try {
      data = JSON.parse(text);
    } catch {
      throw new Error(`Server membalas ${res.status}: ${text.slice(0, 140)}`);
    }
    if (!data.ok) throw new Error(data.error || `Audit gagal (HTTP ${res.status}).`);
    renderAudit(bubble, data);
    history.push({ role: "user", content: caption || "[foto display]" });
    history.push({ role: "assistant", content: data.answer || "" });
  } catch (err) {
    renderFailure(bubble, err.message);
  } finally {
    busy = false;
    sendBtn.disabled = false;
    clearAttachment();
    inputEl.focus();
  }
}

/* ---------------- kirim ---------------- */
async function send(text) {
  text = (text ?? inputEl.value).trim();
  if (busy) return;
  if (attachments.length) { await sendAudit(text); return; }
  if (!text) return;
  clearEmpty();
  inputEl.value = "";
  autosize();
  busy = true;
  sendBtn.disabled = true;

  addUser(text);
  const bubble = addAssistant();
  showThinking(bubble);

  const bahasa = (window.getLang && window.getLang()) || localStorage.getItem("asisten_lang") || "id";
  const payload = { message: text, history: history.slice(-6), lang: bahasa };
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    renderAnswer(bubble, data);
    history.push({ role: "user", content: text });
    history.push({ role: "assistant", content: data.answer || "" });
  } catch (err) {
    renderFailure(bubble, "Tidak dapat menghubungi server lokal. Pastikan jendela server masih berjalan.");
  } finally {
    busy = false;
    sendBtn.disabled = false;
    inputEl.focus();
  }
}

/* ---------------- meta / sidebar ---------------- */
function renderMeta() {
  $("#dbName").textContent = meta.db_name || "database";
  $("#topSub").textContent = meta.db_error
    ? meta.db_error
    : `${meta.tables.length} tabel · ${meta.model || "mode offline"}`;

  const badge = $("#modeBadge");
  if (meta.mode === "llm") {
    badge.className = "badge online";
    badge.textContent = `AI aktif · ${meta.model || meta.provider}`;
  } else {
    badge.className = "badge offline";
    badge.textContent = "Offline · belum ada API key";
  }

  const list = $("#tableList");
  if (!meta.tables.length) {
    list.innerHTML = `<div class="muted small" style="padding:6px 8px">${esc(meta.db_error || "Belum ada tabel. Impor data dulu.")}</div>`;
  } else {
    list.innerHTML = meta.tables
      .map((t) => {
        const cols = t.columns.map((c) => c.name).join(", ");
        return `<button class="tbl-item" data-table="${esc(t.name)}" title="${esc(cols)}">
          <span class="ficon">▤</span>
          <span class="tname">${esc(t.name)}</span>
          <span class="trows">${t.rows}</span>
        </button>`;
      })
      .join("");
    list.querySelectorAll(".tbl-item").forEach((b) => {
      b.addEventListener("click", () => {
        inputEl.value = `Tampilkan 10 contoh data dari tabel ${b.dataset.table}`;
        autosize();
        inputEl.focus();
        closeSidebar();
      });
    });
  }

  const ex = $("#exampleList");
  ex.innerHTML = (meta.examples || [])
    .map((s) => `<button class="example-btn" data-q="${esc(s)}">${esc(s)}</button>`)
    .join("");
}

async function loadMeta() {
  try {
    const res = await fetch("/api/meta");
    meta = await res.json();
    renderMeta();
    if (!history.length) emptyState();
    return meta;
  } catch {
    $("#topSub").textContent = "Server lokal tidak merespons.";
  }
}

/* ---------------- pengaturan ---------------- */
function openSettings() {
  const m = meta || {};
  $("#provider").value = m.provider || "deepseek";
  $("#model").value = m.model || "";
  $("#baseUrl").value = m.base_url || "";
  $("#apiKey").value = "";
  $("#apiKey").placeholder = m.mode === "llm" ? "•••••• (tersimpan)" : "sk-…";
  $("#settingsStatus").textContent = "";
  $("#settingsModal").hidden = false;
}

function closeSettings() { $("#settingsModal").hidden = true; }

const PRESETS = {
  deepseek: { base: "https://api.deepseek.com", model: "deepseek-chat" },
  gemini: { base: "https://generativelanguage.googleapis.com/v1beta/openai", model: "gemini-3.6-flash" },
  groq: { base: "https://api.groq.com/openai/v1", model: "llama-3.3-70b-versatile" },
  openrouter: { base: "https://openrouter.ai/api/v1", model: "deepseek/deepseek-chat-v3-0324:free" },
  openai: { base: "https://api.openai.com/v1", model: "gpt-4o-mini" },
};

async function runTest(autoClose = false) {
  $("#settingsStatus").textContent = "Menghubungi penyedia AI…";
  try {
    const res = await fetch("/api/test", { method: "POST" });
    const t = await res.json();
    if (t.ok) {
      $("#settingsStatus").textContent =
        `✓ Terhubung (${t.seconds} dtk). Balasan model: ${t.message}`;
      if (autoClose) setTimeout(closeSettings, 1500);
    } else {
      $("#settingsStatus").textContent = `✗ ${t.message}`;
    }
  } catch {
    $("#settingsStatus").textContent = "✗ Tidak dapat menghubungi server lokal.";
  }
}

async function saveSettings(apiKeyValue) {
  const body = {
    provider: $("#provider").value,
    model: $("#model").value.trim(),
    base_url: $("#baseUrl").value.trim(),
  };
  if (apiKeyValue !== undefined) body.api_key = apiKeyValue;
  else if ($("#apiKey").value.trim()) body.api_key = $("#apiKey").value.trim();

  $("#settingsStatus").textContent = "Menyimpan…";
  try {
    const res = await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "gagal menyimpan");
    meta = data.meta;
    renderMeta();
    if (meta.mode !== "llm") {
      $("#settingsStatus").textContent = "Tersimpan. API key masih kosong, jadi tetap mode offline.";
      return;
    }
    await runTest(true);
  } catch (err) {
    $("#settingsStatus").textContent = "Gagal: " + err.message;
  }
}

/* ---------------- interaksi ---------------- */
function autosize() {
  inputEl.style.height = "auto";
  inputEl.style.height = Math.min(inputEl.scrollHeight, 180) + "px";
}

function closeSidebar() {
  $("#sidebar").classList.remove("open");
  $("#scrim").classList.remove("show");
}

document.addEventListener("click", (e) => {
  const chip = e.target.closest("[data-q]");
  if (chip) { send(chip.dataset.q); return; }
});

inputEl.addEventListener("input", autosize);
inputEl.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    send();
  }
});
sendBtn.addEventListener("click", () => send());
$("#newChatBtn").addEventListener("click", () => {
  history = [];
  messagesEl.innerHTML = "";
  emptyState();
  inputEl.focus();
});
$("#settingsBtn").addEventListener("click", openSettings);
$("#modeBadge").addEventListener("click", openSettings);
$("#closeSettings").addEventListener("click", closeSettings);
$("#cancelSettings").addEventListener("click", closeSettings);
$("#saveSettings").addEventListener("click", () => saveSettings());
$("#clearKeyBtn").addEventListener("click", () => saveSettings(""));
$("#testBtn").addEventListener("click", () => runTest(false));
$("#provider").addEventListener("change", () => {
  const preset = PRESETS[$("#provider").value];
  if (preset) {
    $("#baseUrl").value = preset.base;
    $("#model").value = preset.model;
  }
});
$("#settingsModal").addEventListener("click", (e) => {
  if (e.target.id === "settingsModal") closeSettings();
});
$("#reloadBtn").addEventListener("click", async () => {
  await fetch("/api/reload", { method: "POST" });
  await loadMeta();
});
$("#menuBtn").addEventListener("click", () => {
  $("#sidebar").classList.add("open");
  $("#scrim").classList.add("show");
});
$("#scrim").addEventListener("click", closeSidebar);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { closeSettings(); closeSidebar(); }
  if ((e.ctrlKey || e.metaKey) && e.key === "k") { e.preventDefault(); inputEl.focus(); }
});

const fileInputEl = document.getElementById("fileInput");
const attachBtnEl = document.getElementById("attachBtn");
if (attachBtnEl && fileInputEl) {
  attachBtnEl.addEventListener("click", () => fileInputEl.click());
  fileInputEl.addEventListener("change", (e) => addFiles(e.target.files));
} else {
  showBanner("Elemen unggah tidak ditemukan — muat ulang halaman dengan Ctrl+F5.");
}
const removeAttachEl = document.getElementById("removeAttach");
if (removeAttachEl) removeAttachEl.addEventListener("click", clearAttachment);
["dragover", "dragenter"].forEach((ev) =>
  chatEl.addEventListener(ev, (e) => e.preventDefault())
);
chatEl.addEventListener("drop", (e) => {
  e.preventDefault();
  if (e.dataTransfer?.files?.length) addFiles(e.dataTransfer.files);
});
inputEl.addEventListener("paste", (e) => {
  const items = e.clipboardData?.items || [];
  const files = [];
  for (const item of items) {
    if (item.type && item.type.startsWith("image/")) {
      const file = item.getAsFile();
      if (file) files.push(file);
    }
  }
  if (files.length) {
    addFiles(files);
    e.preventDefault();
  }
});

fetch("/api/tipe")
  .then((r) => r.json())
  .then((data) => {
    const list = data.tipe || [];
    if (!list.length) return;
    const select = $("#tipeSelect");
    select.innerHTML = list
      .map((t) => `<option value="${esc(t.id)}">${esc(t.label)}</option>`)
      .join("");
    if (list.some((t) => t.id === "sis_35")) select.value = "sis_35";
  })
  .catch(() => {});

/* ---------------- start ---------------- */
loadMeta().then(() => {
  if (meta?.mode === "offline") {
    const el = document.createElement("div");
    el.className = "msg assistant";
    el.innerHTML = `<div class="avatar">A</div><div class="bubble"><p><strong>Mode offline aktif.</strong>
      Aplikasi sudah bisa dipakai dengan pencarian kata kunci, tetapi belum punya analisis AI penuh.
      Klik <em>Pengaturan</em> (ikon ⚙️) di kiri bawah, tempel API key DeepSeek/OpenAI, lalu simpan.</p></div>`;
    messagesEl.appendChild(el);
  }
});
autosize();
inputEl.focus();
