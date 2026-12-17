/* Portal tim area */
const $ = (s) => document.querySelector(s);
const rp = (n) => "Rp " + Number(n || 0).toLocaleString("id-ID");
const angka = (n) => Number(n || 0).toLocaleString("id-ID");

let toko = null;
let fotos = [];

const TIPE_MAP = [
  ["REALME", "realme_store"],
  ["ERAFONE", "erafone"],
  ["ERA BLUE", "sis_35"],
  ["ERABLUE", "sis_35"],
];

function inform(pesan, target) {
  const box = $(target);
  box.innerHTML = `<div class="p-step" style="margin:10px 0 0;border-color:#ffd7d7;background:#fff7f7;color:#a3282c;font-size:12.5px">${pesan}</div>`;
}

/* ---------- pencarian ---------- */
$("#formCari").addEventListener("submit", async (e) => {
  e.preventDefault();
  const kata = $("#q").value.trim();
  const box = $("#hasil");
  box.innerHTML = "";
  if (!kata) return;
  box.innerHTML = `<div class="p-empty">Mencari…</div>`;
  try {
    const res = await fetch("/api/cari_toko?q=" + encodeURIComponent(kata));
    const data = await res.json();
    const hasil = data.hasil || [];
    if (!hasil.length) {
      box.innerHTML = `<div class="p-empty">Toko tidak ditemukan. Coba potongan nama lain.</div>`;
      return;
    }
    box.innerHTML = hasil
      .map(
        (t) => `<button class="p-result" data-code="${t.store_code}">
          <b>${t.store_code}</b>
          <span>${t.store_name}</span>
          <span style="margin-left:auto">${t.store_type || ""} · ${t.region_canonical || t.city || ""}</span>
        </button>`
      )
      .join("");
    box.querySelectorAll(".p-result").forEach((btn) =>
      btn.addEventListener("click", () => muatToko(btn.dataset.code))
    );
  } catch {
    box.innerHTML = `<div class="p-empty">Gagal mencari. Cek koneksi server.</div>`;
  }
});

/* ---------- profil ---------- */
async function muatToko(code) {
  try {
    const res = await fetch("/api/toko?code=" + encodeURIComponent(code));
    const data = await res.json();
    if (!data.ok) {
      inform(data.error || "Toko tidak ditemukan.", "#hasil");
      return;
    }
    toko = data.toko;
    renderProfil(toko);
  } catch {
    inform("Gagal memuat profil toko.", "#hasil");
  }
}

function renderProfil(t) {
  $("#profilWrap").hidden = false;
  $("#pNama").textContent = t.store_name;
  $("#pKode").textContent = t.store_code;
  $("#pMeta").innerHTML = [
    t.store_type, t.region, t.sale_org_large, t.city, t.province,
  ]
    .filter(Boolean)
    .map((x) => `<span class="tag">${x}</span>`)
    .join("");
  $("#pRsm").textContent = t.rsm || "—";
  $("#pAbm").textContent = t.abm || "—";
  $("#pDm").textContent = t.dm || "—";

  $("#sSo").textContent = angka(t.jumlah_so);
  $("#sNilai").textContent = rp(t.nilai_penjualan);
  $("#sShow").textContent = angka(t.showcase);
  $("#sProm").textContent = angka(t.jumlah_promotor);
  $("#sAset").textContent = angka(t.aset_jumlah);
  $("#sTerakhir").textContent = t.aset_terakhir || "—";

  // kategori default dari store_type
  const tipe = (t.store_type || "").toUpperCase();
  const cocok = TIPE_MAP.find(([kunci]) => tipe.includes(kunci));
  $("#tipe").value = cocok ? cocok[1] : "sis_35";

  const hist = t.pengajuan || [];
  $("#histWrap").hidden = hist.length === 0;
  $("#histBody").innerHTML = hist
    .map(
      (p) => `<tr>
        <td>${(p.tanggal || "").slice(0, 10)}</td>
        <td>${p.jenis}</td>
        <td>${p.kategori || "—"}</td>
        <td>${rp(p.estimasi_biaya)}</td>
        <td>${p.status}</td>
      </tr>`
    )
    .join("");

  $("#profilWrap").scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ---------- tab ---------- */
$("#tabs").addEventListener("click", (e) => {
  const tab = e.target.closest(".tab");
  if (!tab) return;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
  document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
  $("#panel-" + tab.dataset.tab).classList.add("active");
});

/* ---------- foto (terintegrasi ke POSM Submit Checking) ---------- */
function siapkanTombolPosm() {
  const btn = document.getElementById("btnKePosm");
  if (!btn) return;
  btn.disabled = !(typeof toko !== "undefined" && toko);
  btn.onclick = () => {
    const q = new URLSearchParams();
    if (toko && toko.store_code) q.set("store", toko.store_code);
    q.set("tipe", document.getElementById("tipe").value);
    const cat = document.getElementById("catatan").value.trim();
    if (cat) q.set("catatan", cat);
    window.location.href = "/posm-check?" + q.toString();
  };
}

setInterval(siapkanTombolPosm, 800);

/* ---------- estimasi & pengajuan ---------- */
async function hitung(jenis, kategori, qty) {
  const url = `/api/estimasi?jenis=${jenis}&kategori=${kategori}&qty=${qty}`;
  const res = await fetch(url);
  return res.json();
}

function tampilEstimasi(target, d) {
  $(target).innerHTML = `<div class="estimate">
      Estimasi biaya<strong>${rp(d.estimasi)}</strong>
      <span style="font-size:11.5px">Dasar: ${d.dasar || "—"}</span>
    </div>`;
}

async function kirim(target, payload) {
  const res = await fetch("/api/pengajuan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return res.json();
}

function payloadInv() {
  return {
    store_code: toko ? toko.store_code : "",
    jenis: "investment",
    kategori: $("#invKategori").value,
    deskripsi: $("#invDesc").value.trim(),
    qty: Number($("#invQty").value || 1),
    pemohon: $("#invPemohon").value.trim(),
    link_maps: $("#invMaps").value.trim(),
    store_name: toko ? toko.store_name : "",
  };
}

function payloadMnt() {
  return {
    store_code: toko ? toko.store_code : "",
    jenis: "maintenance",
    kategori: "",
    deskripsi: $("#mntDesc").value.trim(),
    qty: Number($("#mntQty").value || 1),
    pemohon: $("#mntPemohon").value.trim(),
    link_maps: toko ? "" : ($("#mntMaps") ? $("#mntMaps").value.trim() : ""),
    store_name: toko ? toko.store_name : "",
  };
}

function renderAnalisis(d) {
  if (!d.ok) return `<div class="estimate" style="background:#fff7f7;border-color:#ffd7d7;color:#a3282c">${d.error || "Analisis gagal"}</div>`;
  const warna = d.skor_prioritas >= 70 ? "#0f8a45" : d.skor_prioritas >= 45 ? "#a67c00" : "#c0272d";
  const stokWarna = d.stok.status === "cukup" ? "#0f8a45" : d.stok.status === "kurang" ? "#a67c00" : "#c0272d";
  const g = d.gudang_terdekat;
  const potensi = d.potensi_sekitar && d.potensi_sekitar.toko
    ? `<div style="font-size:12px;margin-top:6px">Potensi sekitar: <b>${d.potensi_sekitar.toko} toko</b> dalam ${d.potensi_sekitar.radius_km} km · rata-rata penjualan <b>${rp(d.potensi_sekitar.rata_penjualan)}</b></div>`
    : "";
  let grafik = "";
  if (d.chart && d.chart.labels && d.chart.labels.length > 1) {
    const nilai = d.chart.series[0].data;
    const max = Math.max(...nilai, 1);
    const W = 360, H = 64, pad = 6;
    const titik = nilai.map((v, i) => {
      const x = pad + (i / (nilai.length - 1)) * (W - pad * 2);
      const y = H - pad - (v / max) * (H - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");
    grafik = `<div style="margin-top:8px">
        <div style="font-size:10.5px;color:#6b7280">Tren penjualan ${d.chart.labels.length} bulan</div>
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:64px">
          <polyline points="${titik}" fill="none" stroke="#4f46e5" stroke-width="2"/>
        </svg></div>`;
  }
  return `<div class="estimate" style="background:#fbfbff;border-color:#e6e8f0;color:#1f2430">
      <div style="display:flex;align-items:center;gap:10px;margin-bottom:6px">
        <div style="font-size:26px;font-weight:750;color:${warna}">${d.skor_prioritas}</div>
        <div style="font-size:11px;color:#6b7280">skor prioritas<br>
          penjualan ${d.komponen.penjualan} · promotor ${d.komponen.promotor} ·
          lokasi ${d.komponen.lokasi} · branding ${d.komponen.branding}</div>
      </div>
      <div style="font-size:12px;margin-bottom:4px">
        <b>${d.toko.store_name}</b> ${d.toko.baru ? "(toko baru)" : ""} ·
        ${d.lokasi.label} · ${d.branding.kategori || "—"} (${d.branding.tipe})
      </div>
      <div style="font-size:12px">Stok gudang: <b style="color:${stokWarna}">${d.stok.status}</b>
        (${d.stok.total} unit tersedia, butuh ${d.stok.kebutuhan ?? ""})
        ${g ? `· terdekat <b>${g.nama}</b> ${g.jarak_km} km` : ""}</div>
      ${potensi}
      ${grafik}
      <div style="font-size:12px;margin-top:6px;color:#374151">${d.rekomendasi}</div>
      <div style="font-size:11.5px;margin-top:6px;color:#6b7280">Estimasi biaya: <b>${rp(d.estimasi_biaya)}</b> · ${d.dasar_estimasi}</div>
    </div>`;
}

async function analisis(target, payload) {
  const box = $(target);
  box.innerHTML = `<div class="p-empty">Menganalisis…</div>`;
  try {
    const res = await fetch("/api/analisis_pengajuan", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await res.json();
    box.innerHTML = renderAnalisis(d);
  } catch {
    box.innerHTML = `<div class="p-empty" style="color:#a3282c">Gagal menganalisis.</div>`;
  }
}

$("#btnHitungInv").addEventListener("click", async () => {
  if (!toko) return inform("Pilih toko terlebih dahulu.", "#estInv");
  const d = await hitung("investment", $("#invKategori").value, Number($("#invQty").value || 1));
  tampilEstimasi("#estInv", d);
});

$("#btnHitungMnt").addEventListener("click", async () => {
  if (!toko) return inform("Pilih toko terlebih dahulu.", "#estMnt");
  const d = await hitung("maintenance", "", Number($("#mntQty").value || 1));
  tampilEstimasi("#estMnt", d);
});

$("#btnAnalisisInv").addEventListener("click", () => analisis("#analisisInv", payloadInv()));
$("#btnAnalisisMnt").addEventListener("click", () => analisis("#analisisMnt", payloadMnt()));

$("#btnKirimInv").addEventListener("click", async () => {
  const p = payloadInv();
  if (!p.store_code && !p.link_maps) return inform("Pilih toko atau tempel link Google Maps.", "#estInv");
  if (!p.deskripsi) return inform("Deskripsi kebutuhan wajib diisi.", "#estInv");
  const d = await kirim("#estInv", p);
  if (!d.ok) return inform(d.error || "Gagal menyimpan.", "#estInv");
  $("#estInv").innerHTML = "";
  $("#analisisInv").innerHTML = renderAnalisis(d) +
    `<div class="p-empty" style="color:#0f8a45">✓ Pengajuan #${d.id} terkirim ke admin.</div>`;
  if (toko) muatToko(toko.store_code);
});

$("#btnKirimMnt").addEventListener("click", async () => {
  const p = payloadMnt();
  if (!p.store_code && !p.link_maps) return inform("Pilih toko terlebih dahulu.", "#estMnt");
  if (!p.deskripsi) return inform("Bagian yang diperbaiki wajib diisi.", "#estMnt");
  const d = await kirim("#estMnt", p);
  if (!d.ok) return inform(d.error || "Gagal menyimpan.", "#estMnt");
  $("#estMnt").innerHTML = "";
  $("#analisisMnt").innerHTML = renderAnalisis(d) +
    `<div class="p-empty" style="color:#0f8a45">✓ Pengajuan #${d.id} terkirim ke admin.</div>`;
  if (toko) muatToko(toko.store_code);
});
