/* Menampilkan identitas user + menyembunyikan menu khusus admin. */
(async function () {
  let user = null;
  try {
    user = await (await fetch("/api/me")).json();
  } catch {
    return;
  }
  window.__USER = user || {};
  if (!user || !user.ok) return;

  const isAdmin = user.role === "admin";
  const css = document.createElement("style");
  css.textContent = `
    #userBadge { display:inline-flex; align-items:center; gap:7px; font-size:11.5px; }
    #userBadge .ub-name { color:#dfe3ee; }
    #userBadge .ub-role { padding:2px 7px; border-radius:999px; font-size:10px; font-weight:700; }
    #userBadge .ub-role.admin { background:#f4b400; color:#332700; }
    #userBadge .ub-role.area { background:#2b3040; color:#dfe3ee; }
    #userBadge a { color:#9aa1b1; text-decoration:none; }
    #userBadge a:hover { color:#fff; }
    .p-head #userBadge .ub-name { color:#4b5563; }`;
  document.head.appendChild(css);

  document.querySelectorAll("[data-admin-only]").forEach((el) => {
    if (!isAdmin) el.style.display = "none";
  });

  const badge = document.getElementById("userBadge");
  if (badge) {
    badge.innerHTML = `<span class="ub-name">${user.nama || user.username}</span>
      <span class="ub-role ${isAdmin ? "admin" : "area"}">${isAdmin ? "Admin" : "Area"}</span>
      <a href="#" id="logoutLink" title="Keluar">Keluar</a>`;
    document.getElementById("logoutLink").addEventListener("click", async (e) => {
      e.preventDefault();
      await fetch("/api/logout", { method: "POST" });
      window.location.href = "/login";
    });
  }
})();
