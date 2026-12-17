/* Dashboard audit — chart digambar manual (SVG), tanpa library */
const $ = (s) => document.querySelector(s);

const WARNA_STATUS = {
  "Sesuai": "#12a150",
  "Perlu perbaikan": "#f4b400",
  "Tidak sesuai": "#e5484d",
  "Tidak terverifikasi": "#9aa1b1",
};

function fmt(n) {
  return Number(n || 0).toLocaleString("id-ID");
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function emptyBox(target, pesan) {
  target.innerHTML = "";
  const p = el("p", "muted small", pesan);
  p.style.textAlign = "center";
  p.style.padding = "24px 0";
  target.appendChild(p);
}

/* ---------------- KPI ---------------- */
function renderKPI(d) {
  const k = d.kpi;
  $("#kpiSkor").textContent = k.jumlah_audit ? k.rata_skor : "–";
  $("#kpiSkorSub").textContent = k.jumlah_audit
    ? `${k.sesuai} audit ≥ 85`
    : "belum ada audit";
  $("#kpiAudit").textContent = fmt(k.jumlah_audit);
  $("#kpiAuditSub").textContent = k.toko_diaudit
    ? `${k.toko_diaudit} toko terhubung`
    : "foto dianalisis";
  $("#kpiIsu").textContent = fmt(k.total_isu);
  $("#kpiSesuai").textContent = fmt(k.sesuai);
  $("#kpiSesuaiSub").textContent = k.jumlah_audit
    ? `${Math.round((k.sesuai / k.jumlah_audit) * 100)}% dari audit`
    : "skor ≥ 85";
}

/* ---------------- Tren ---------------- */
function renderTrend(tren) {
  const box = $("#trendChart");
  if (!tren.length) return emptyBox(box, "Belum ada data audit.");

  const W = 520, H = 190, padL = 30, padB = 22, padT = 12, padR = 8;
  const maxY = 100;
  const innerW = W - padL - padR;
  const innerH = H - padT - padB;
  const n = tren.length;
  const x = (i) => padL + (n === 1 ? innerW / 2 : (i / (n - 1)) * innerW);
  const y = (v) => padT + innerH - (v / maxY) * innerH;

  const grid = [0, 25, 50, 75, 100]
    .map((v) => `<line x1="${padL}" y1="${y(v)}" x2="${W - padR}" y2="${y(v)}"
        stroke="#eef0f6" stroke-width="1"/>
      <text x="${padL - 6}" y="${y(v) + 3}" text-anchor="end" font-size="9" fill="#9aa1b1">${v}</text>`)
    .join("");

  const line = tren.map((t, i) => `${x(i)},${y(t.skor)}`).join(" ");
  const dots = tren.map((t, i) => `<circle cx="${x(i)}" cy="${y(t.skor)}" r="3.4" fill="#f4b400"/>
      <title>${t.tanggal}: ${t.skor}</title>`).join("");
  const labels = n <= 6
    ? tren.map((t, i) => `<text x="${x(i)}" y="${H - 6}" text-anchor="middle" font-size="9" fill="#9aa1b1">${t.tanggal.slice(5)}</text>`).join("")
    : `<text x="${x(0)}" y="${H - 6}" text-anchor="start" font-size="9" fill="#9aa1b1">${tren[0].tanggal.slice(5)}</text>
       <text x="${x(n - 1)}" y="${H - 6}" text-anchor="end" font-size="9" fill="#9aa1b1">${tren[n - 1].tanggal.slice(5)}</text>`;

  box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
    ${grid}
    <polyline points="${line}" fill="none" stroke="#f4b400" stroke-width="2.4"
      stroke-linejoin="round" stroke-linecap="round"/>
    <polyline points="${padL},${y(0)} ${line} ${W - padR},${y(0)}" fill="#f4b400" fill-opacity="0.07" stroke="none"/>
    ${dots}${labels}
  </svg>`;
}

/* ---------------- Donut status ---------------- */
function donutHtml(segments, centerValue, centerLabel, size = 120) {
  const total = segments.reduce((s, x) => s + x.value, 0) || 1;
  const r = size / 2 - 8;
  const c = 2 * Math.PI * r;
  let offset = 0;
  const circles = segments
    .filter((s) => s.value > 0)
    .map((s) => {
      const len = (s.value / total) * c;
      const dash = `${len} ${c - len}`;
      const html = `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none"
        stroke="${s.color}" stroke-width="12" stroke-dasharray="${dash}"
        stroke-dashoffset="${-offset}" stroke-linecap="butt"/>`;
      offset += len;
      return html;
    })
    .join("");
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
      <circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="none" stroke="#f0f2f7" stroke-width="12"/>
      ${circles}
    </svg>
    <div class="donut-center"><div><strong>${centerValue}</strong><span>${centerLabel}</span></div></div>`;
}

function renderStatus(status) {
  const entries = Object.entries(status);
  if (!entries.length) return emptyBox($("#statusDonut").parentElement, "Belum ada audit.");
  const segments = entries.map(([nama, jumlah]) => ({
    nama, value: jumlah, color: WARNA_STATUS[nama] || "#9aa1b1",
  }));
  const total = segments.reduce((s, x) => s + x.value, 0);
  $("#statusDonut").innerHTML = donutHtml(segments, total, "audit");

  const legend = $("#statusLegend");
  legend.innerHTML = "";
  segments.forEach((s) => {
    const li = el("li");
    const dot = el("i");
    dot.style.background = s.color;
    li.appendChild(dot);
    li.appendChild(el("span", null, s.nama));
    li.appendChild(el("b", null, fmt(s.value)));
    legend.appendChild(li);
  });
}

/* ---------------- Rank ---------------- */
function renderRank(target, rows, kosong) {
  target.innerHTML = "";
  if (!rows.length) {
    const li = el("li", "muted small", kosong);
    target.appendChild(li);
    return;
  }
  rows.forEach((r, i) => {
    const li = el("li");
    li.appendChild(el("span", "no", i + 1));
    li.appendChild(el("span", "nm", r.nama));
    const sc = el("span", "sc " + (r.skor >= 85 ? "good" : r.skor >= 60 ? "warn" : "bad"), r.skor);
    li.appendChild(sc);
    target.appendChild(li);
  });
}

/* ---------------- Tabel audit terbaru ---------------- */
function renderRecent(rows) {
  const tbody = $("#recentTable tbody");
  tbody.innerHTML = "";
  if (!rows.length) {
    const tr = el("tr");
    const td = el("td", "muted small", "Belum ada audit. Unggah foto lewat halaman chat.");
    td.colSpan = 5;
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }
  rows.forEach((r) => {
    const tr = el("tr");
    tr.appendChild(el("td", null, r.label));
    tr.appendChild(el("td", "muted", r.tanggal));
    const skor = el("td", null, r.skor);
    skor.style.fontWeight = "700";
    tr.appendChild(skor);
    const pill = el("span", "pill " + (r.skor >= 85 ? "good" : r.skor >= 60 ? "warn" : "bad"), r.status);
    const tdStatus = el("td");
    tdStatus.appendChild(pill);
    tr.appendChild(tdStatus);
    tr.appendChild(el("td", "muted", r.isu.length ? r.isu.join(", ") : "—"));
    tbody.appendChild(tr);
  });
}

/* ---------------- Bars temuan ---------------- */
function renderIssues(rows) {
  const box = $("#issueBars");
  if (!rows.length) return emptyBox(box, "Tidak ada temuan tercatat.");
  const max = Math.max(...rows.map((r) => r.jumlah));
  box.innerHTML = "";
  const warna = ["#f4b400", "#3b82f6", "#8b5cf6", "#12a150", "#e5484d"];
  rows.forEach((r, i) => {
    const wrap = el("div", "bar");
    wrap.appendChild(el("span", null, r.label));
    wrap.appendChild(el("span", null, fmt(r.jumlah)));
    const track = el("div", "track");
    const fill = el("div", "fill");
    fill.style.width = `${(r.jumlah / max) * 100}%`;
    fill.style.background = warna[i % warna.length];
    track.appendChild(fill);
    wrap.appendChild(track);
    box.appendChild(wrap);
  });
}

/* ---------------- Coverage ---------------- */
function renderCoverage(k) {
  const pct = k.coverage;
  const segments = [
    { value: pct, color: "#12a150" },
    { value: Math.max(0, 100 - pct), color: "#eef0f6" },
  ];
  $("#coverageDonut").innerHTML = donutHtml(segments, `${Math.round(pct)}%`, "coverage", 104);
  $("#covValue").textContent = `${Math.round(pct)}%`;
  $("#covNote").textContent = `${fmt(k.toko_diaudit)} dari ${fmt(k.target_toko || k.total_toko)} toko target`;
}

/* ---------------- Start ---------------- */
const NAMA_BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];

function labelPeriode(kode) {
  const [tahun, bulan] = kode.split("-");
  return `${NAMA_BULAN[Number(bulan) - 1] || bulan} ${tahun}`;
}

async function load(periode = "") {
  try {
    const url = "/api/dashboard" + (periode ? "?periode=" + encodeURIComponent(periode) : "");
    const res = await fetch(url);
    const data = await res.json();
    if (data.error) throw new Error(data.error);

    const select = $("#fPeriode");
    if (select.options.length <= 1) {
      (data.periode_tersedia || []).forEach((p) => {
        const opt = document.createElement("option");
        opt.value = p;
        opt.textContent = labelPeriode(p);
        select.appendChild(opt);
      });
      select.value = data.periode_aktif || "";
      select.addEventListener("change", () => load(select.value));
    }

    renderKPI(data);
    renderTrend(data.tren);
    renderStatus(data.status);
    renderRank($("#topList"), data.top, "Belum ada data.");
    renderRank($("#bottomList"), data.bottom, "Belum ada data.");
    renderRecent(data.terbaru);
    renderIssues(data.kriteria);
    renderCoverage(data.kpi);
    $("#updated").textContent = "Diperbarui " + data.diperbarui.replace("T", " ");
  } catch (err) {
    $("#updated").textContent = "Gagal memuat dashboard: " + err.message;
  }
}

load();
