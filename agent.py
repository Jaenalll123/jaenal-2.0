"""Agen AI: mengubah pertanyaan bahasa Indonesia menjadi SQL, menjalankan,
lalu menarasikan hasilnya. Tanpa API key, agen memakai mode offline
(pencarian kata kunci) agar aplikasi tetap bisa dipakai.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import db
import offline

DEFAULT_CONFIG: dict[str, Any] = {
    "db_path": "data/demo.db",
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "max_rows": 200,
    "temperature": 0,
}

PROVIDER_PRESETS = {
    "deepseek": {"base_url": "https://api.deepseek.com", "model": "deepseek-chat",
                 "key_env": "DEEPSEEK_API_KEY"},
    "gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "model": "gemini-3.6-flash", "key_env": "GEMINI_API_KEY"},
    "groq": {"base_url": "https://api.groq.com/openai/v1",
             "model": "llama-3.3-70b-versatile", "key_env": "GROQ_API_KEY"},
    "openrouter": {"base_url": "https://openrouter.ai/api/v1",
                   "model": "deepseek/deepseek-chat-v3-0324:free",
                   "key_env": "OPENROUTER_API_KEY"},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini",
               "key_env": "OPENAI_API_KEY"},
    "custom": {"base_url": "", "model": "", "key_env": "LLM_API_KEY"},
}

SYSTEM_SQL = """Anda adalah analis data senior. Tugas Anda: ubah pertanyaan pengguna menjadi SATU query SQLite yang valid.

SKEMA DATABASE:
{schema}

KONTEKS BISNIS:
{context}

ATURAN WAJIB:
1. Hanya boleh SELECT atau WITH. Dilarang INSERT/UPDATE/DELETE/DDL.
2. Gunakan nama tabel dan kolom persis seperti di skema. Bungkus identifier dengan tanda kutip ganda bila mengandung spasi.
3. Selalu tambahkan LIMIT (maksimal {max_rows}) kecuali query agregasi yang menghasilkan sedikit baris.
4. Kolom tanggal/waktu disimpan sebagai TEXT: create_date = 'YYYY-MM-DD', create_month = 'YYYY-MM'. Gunakan strftime() atau GROUP BY create_month untuk grouping bulanan.
5. Untuk pencarian teks gunakan LIKE '%kata%' (case-insensitive pada SQLite untuk ASCII).
6. Untuk produk/SPU paling laku gunakan tabel brand_store_spu (kolom spu, qty, bulan). Untuk pertanyaan tentang toko brand/istilah toko (RS, brand store, experience store), pakai tabel brand_store, brand_store_alias, brand_store_aset, brand_store_jual. brand_store_aset = planogram/aset resmi; brand_store_jual = penjualan bulanan; brand_store_spu = penjualan per produk/SPU. Untuk pertanyaan peta/lokasi/visual titik toko, pilih kolom latitude dan longitude dari brand_store (atau join ke tabel toko). Jangan pakai aset_branding untuk aset brand store.
7. Jangan mengarang tabel atau kolom. Jika pertanyaan tidak bisa dijawab dari skema, kembalikan sql null.
8. Untuk pertanyaan lanjutan ("lanjutkan", "kalau yang itu"), gunakan konteks percakapan sebelumnya.
9. ALIAS MATERIAL: "demo table" = "meja demo" = "meja display" = "体验台" = "meja demo NL".
   Untuk pertanyaan pembelian demo table, cari dengan OR beberapa pola LIKE:
   UPPER(goods) LIKE '%MEJA DEMO%' OR UPPER(goods) LIKE '%MEJA DISPLAY%' OR goods LIKE '%体验台%'.
   "MEJA STAND PROMOSI" adalah meja promosi outdoor, BUKAN demo table — jangan dicampur kecuali diminta.
   ALIAS LIGHTBOX: "lightbox" = "light box" = "neon box kain" = "neonbox" = "integrated lightbox" = "灯箱".
   Cari dengan OR: UPPER(goods) LIKE '%LIGHTBOX%' OR ... '%LIGHT BOX%' OR ... '%NEON BOX%' OR ... '%NEONBOX%'.
10. ISTILAH PERSONEL (tabel toko): RSM = regional_manager, ABM = area_manager, DM/Salesman = salesman.
   "Area/wilayah yang di-cover" = region_canonical (atau region) + sale_org_terminal.
   Jika ditanya area seorang DM/ABM/RSM, cari di tabel toko berdasarkan kolom personel tersebut,
   GROUP BY region_canonical, sale_org_terminal. JANGAN memakai posm_dm/posm_abm untuk pertanyaan coverage;
   tabel itu rekap POSM, bukan wilayah. Jangan menyebut nilai abm sebagai nama area.

Balas HANYA dengan JSON tanpa penjelasan, salah satu bentuk:
{{"sql": "SELECT ..."}}
{{"sql": null, "reason": "alasan singkat dalam bahasa Indonesia"}}"""

SYSTEM_NARRATE = """Anda adalah asisten data yang ramah. Jawab pertanyaan pengguna HANYA berdasarkan data hasil query di bawah.

Aturan:
- Bahasa Indonesia, ringkas dan jelas. Langsung ke inti.
- Sebutkan angka penting (total, rata-rata, jumlah baris) bila relevan.
- Boleh memakai markdown: **tebal**, daftar berpoin, dan tabel markdown bila membantu.
- Jangan mengarang data yang tidak ada di hasil query.
- Jika hasil kosong, katakan datanya tidak ditemukan dan sebutkan filter yang dipakai.
- Jangan menampilkan query SQL kepada pengguna."""

OFFLINE_STOPWORDS = {
    "yang", "di", "ke", "dari", "untuk", "pada", "dengan", "dan", "atau", "apa",
    "berapa", "siapa", "kapan", "dimana", "mana", "bagaimana", "apakah", "ada",
    "adalah", "itu", "ini", "saya", "mau", "minta", "tolong", "tampilkan",
    "tunjukkan", "berikan", "data", "jumlah", "total", "per", "semua", "seluruh",
    "daftar", "list", "show", "banyak", "the", "of", "in", "is", "are", "what",
    "tabel", "table", "baris", "contoh", "isi", "lihat", "cari", "carikan", "nama",
}


class LLMError(RuntimeError):
    pass


def _read_dotenv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            out[key.strip()] = val.strip().strip("'\"")
    except OSError:
        pass
    return out


def load_config(project_dir: Path) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    cfg_path = project_dir / "config.json"
    if cfg_path.exists():
        try:
            user_cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(user_cfg, dict):
                cfg.update({k: v for k, v in user_cfg.items() if v is not None})
        except (OSError, json.JSONDecodeError):
            pass
    return cfg


def _extract_json(text: str) -> dict[str, Any] | None:
    """Ambil objek JSON pertama dari keluaran model (toleran code fence)."""
    if not text:
        return None
    cleaned = re.sub(r"```(?:json)?", "", text).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    snippet = cleaned[start : end + 1]
    try:
        obj = json.loads(snippet)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def _keywords(question: str) -> list[str]:
    words = re.findall(r"[0-9A-Za-z\u00C0-\u024F_]+", question.lower())
    out: list[str] = []
    for w in words:
        if len(w) < 2 or w in OFFLINE_STOPWORDS:
            continue
        if w not in out:
            out.append(w)
    return out


class Asisten:
    """Satu instance per proses server; menyimpan konfigurasi dan API key."""

    def __init__(self, project_dir: str | Path):
        self.dir = Path(project_dir).resolve()
        self.cfg: dict[str, Any] = dict(DEFAULT_CONFIG)
        self.api_key = ""
        self.reload()

    # ---------- konfigurasi ----------
    def reload(self) -> None:
        self.cfg = load_config(self.dir)
        env = _read_dotenv(self.dir / ".env")
        preset = PROVIDER_PRESETS.get(str(self.cfg.get("provider", "deepseek")), {})
        key_env = preset.get("key_env", "LLM_API_KEY")
        self.api_key = (
            env.get(key_env, "")
            or os.environ.get(key_env, "")
            or env.get("LLM_API_KEY", "")
        ).strip()
        self.access_password = (
            env.get("ACCESS_PASSWORD", "")
            or os.environ.get("ACCESS_PASSWORD", "")
            or str(self.cfg.get("access_password") or "")
        ).strip()
        raw_db = str(self.cfg.get("db_path") or "data/demo.db")
        db_path = Path(raw_db)
        if not db_path.is_absolute():
            db_path = self.dir / db_path
        self.db_path = db_path

    def save_config(self, *, api_key: str | None = None, provider: str | None = None,
                    model: str | None = None, base_url: str | None = None) -> None:
        cfg = load_config(self.dir)
        if provider:
            cfg["provider"] = provider
            preset = PROVIDER_PRESETS.get(provider, {})
            if not base_url and preset.get("base_url"):
                cfg["base_url"] = preset["base_url"]
            if not model and preset.get("model"):
                cfg["model"] = preset["model"]
        if model:
            cfg["model"] = model
        if base_url:
            cfg["base_url"] = base_url.rstrip("/")
        (self.dir / "config.json").write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        if api_key is not None:
            preset = PROVIDER_PRESETS.get(str(cfg.get("provider")), {})
            key_env = preset.get("key_env", "LLM_API_KEY")
            env_path = self.dir / ".env"
            env = _read_dotenv(env_path)
            if api_key.strip():
                env[key_env] = api_key.strip()
            else:
                env.pop(key_env, None)
            body = "# Kunci API (jangan dibagikan). Dibuat otomatis oleh panel Pengaturan.\n"
            body += "\n".join(f"{k}={v}" for k, v in env.items()) + "\n"
            env_path.write_text(body, encoding="utf-8")
        self.reload()

    @property
    def mode(self) -> str:
        return "llm" if self.api_key else "offline"

    def meta(self) -> dict[str, Any]:
        tables: list[dict[str, Any]] = []
        db_error = ""
        if self.db_path.exists():
            try:
                conn = db.connect(self.db_path)
                try:
                    for t in db.list_tables(conn):
                        tables.append({
                            "name": t.name,
                            "rows": t.row_count,
                            "columns": [{"name": c, "type": ty} for c, ty in t.columns],
                        })
                finally:
                    conn.close()
            except Exception as exc:  # noqa: BLE001
                db_error = str(exc)
        else:
            db_error = f"File database tidak ditemukan: {self.db_path}"
        custom = self.cfg.get("examples")
        examples = (
            [str(x) for x in custom][:6]
            if isinstance(custom, list) and custom
            else self._examples(tables)
        )
        return {
            "mode": self.mode,
            "provider": self.cfg.get("provider"),
            "model": self.cfg.get("model"),
            "base_url": self.cfg.get("base_url"),
            "db_name": self.db_path.name,
            "db_path": str(self.db_path),
            "db_error": db_error,
            "tables": tables,
            "examples": examples,
        }

    @staticmethod
    def _examples(tables: list[dict[str, Any]]) -> list[str]:
        if not tables:
            return []
        out: list[str] = []
        for t in tables[:3]:
            name = t["name"]
            out.append(f"Ada berapa baris data di tabel {name}?")
            out.append(f"Tampilkan 10 contoh data dari tabel {name}")
        return out[:5]

    # ---------- pemanggilan LLM ----------
    def _model_chain(self) -> list[str]:
        """Model utama + cadangan (dipakai bila model utama 404/429/503)."""
        primary = str(self.cfg.get("model") or "deepseek-chat").strip()
        chain = [primary]
        for alt in (self.cfg.get("model_fallbacks") or []):
            alt = str(alt or "").strip()
            if alt and alt not in chain:
                chain.append(alt)
        return chain

    @staticmethod
    def _retryable(exc: "LLMError") -> bool:
        match = re.search(r"HTTP (\d{3})", str(exc))
        return bool(match) and match.group(1) in {"404", "429", "500", "502", "503", "504"}

    def _chat(self, messages: list[dict[str, str]], temperature: float | None = None) -> str:
        chain = self._model_chain()
        last: LLMError | None = None
        for index, model in enumerate(chain):
            for percobaan in range(2 if index == 0 else 1):
                try:
                    return self._chat_once(model, messages, temperature)
                except LLMError as exc:
                    last = exc
                    sibuk = self._retryable(exc)
                    if sibuk and percobaan == 0:
                        time.sleep(1.2)
                        continue
                    if index == len(chain) - 1 or not sibuk:
                        raise
                    break
        raise last or LLMError("Tidak ada model yang dapat dipakai.")

    def _chat_once(self, model: str, messages: list[dict[str, str]],
                   temperature: float | None) -> str:
        base = str(self.cfg.get("base_url") or "").rstrip("/")
        if not base:
            raise LLMError("base_url belum diisi di Pengaturan.")
        url = base + "/chat/completions"
        payload = {
            "model": model,
            "messages": messages,
            "temperature": self.cfg.get("temperature", 0) if temperature is None else temperature,
            "stream": False,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            pesan = ""
            try:
                mentah = exc.read().decode("utf-8", "replace")
                try:
                    isi = json.loads(mentah)
                    pesan = str(isi.get("error", {}).get("message") or isi.get("message") or "")
                except json.JSONDecodeError:
                    pesan = mentah
            except Exception:  # noqa: BLE001
                pass
            pesan = re.sub(r"\s+", " ", pesan).strip()[:180]
            raise LLMError(f"HTTP {exc.code}: {pesan or 'layanan AI menolak permintaan'}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise LLMError(f"Gagal menghubungi penyedia AI: {exc}") from exc
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Format respons AI tidak dikenali.") from exc

    def test_connection(self) -> dict[str, Any]:
        """Kirim satu pesan pendek untuk memastikan key & model benar-benar jalan."""
        if not self.api_key:
            return {"ok": False, "message": "API key belum diisi."}
        started = time.time()
        try:
            reply = self._chat(
                [{"role": "user", "content": "Balas dengan satu kata: OK"}],
                temperature=0,
            )
        except LLMError as exc:
            return {"ok": False, "message": str(exc),
                    "seconds": round(time.time() - started, 1)}
        return {"ok": True, "message": (reply or "").strip()[:160] or "(kosong)",
                "seconds": round(time.time() - started, 1)}

    def _history_messages(self, history: list[dict[str, str]]) -> list[dict[str, str]]:
        msgs: list[dict[str, str]] = []
        for item in history[-6:]:
            role = item.get("role")
            content = (item.get("content") or "").strip()
            if role in ("user", "assistant") and content:
                msgs.append({"role": role, "content": content[:1500]})
        return msgs

    def _generate_sql(self, question: str, schema: str,
                      history: list[dict[str, str]], conn) -> tuple[str | None, str]:
        system = SYSTEM_SQL.format(
            schema=schema,
            max_rows=self.cfg.get("max_rows", 200),
            context=str(self.cfg.get("context") or "Tidak ada konteks tambahan.").strip(),
        )
        messages = [{"role": "system", "content": system}]
        messages += self._history_messages(history)
        messages.append({"role": "user", "content": question})

        last_error = ""
        for attempt in range(3):
            raw = self._chat(messages, temperature=0)
            obj = _extract_json(raw)
            if not obj or "sql" not in obj:
                last_error = "Model tidak mengembalikan JSON yang valid."
                messages += [
                    {"role": "assistant", "content": raw[:500]},
                    {"role": "user", "content": 'Balas hanya JSON: {"sql": "..."} tanpa teks lain.'},
                ]
                continue
            sql = obj.get("sql")
            if not sql:
                return None, str(obj.get("reason") or "Pertanyaan tidak dapat dijawab dari skema database.")
            sql = str(sql).strip()
            ok, reason = db.check_sql(sql)
            if not ok:
                last_error = reason
                messages += [
                    {"role": "assistant", "content": raw[:500]},
                    {"role": "user", "content": f'Query ditolak: {reason} Perbaiki dan balas hanya JSON.'},
                ]
                continue
            try:
                db.run_query(conn, sql, max_rows=int(self.cfg.get("max_rows", 200)))
                return sql, ""
            except Exception as exc:  # noqa: BLE001
                last_error = str(exc)
                messages += [
                    {"role": "assistant", "content": raw[:500]},
                    {"role": "user",
                     "content": f"Query error: {last_error}. Perbaiki query dan balas hanya JSON."},
                ]
        return None, f"Gagal menyusun query yang valid: {last_error}"

    def _narrate(self, question: str, sql: str, result: db.QueryResult,
                 lang: str = "id", petunjuk: str = "") -> str:
        data = db.rows_to_text(result.columns, result.rows)
        if result.truncated:
            data += "\n(hasil dipotong sesuai batas baris)"
        instruksi = {
            "en": "\n\nIMPORTANT: Answer in English, concise and clear.",
            "zh": "\n\n重要：请用简体中文回答，简洁清晰。",
        }.get(lang, "")
        messages = [
            {"role": "system", "content": SYSTEM_NARRATE + instruksi + (chr(10)+chr(10)+petunjuk if petunjuk else "")},
            {"role": "user",
             "content": f"Pertanyaan: {question}\n\nHasil query ({len(result.rows)} baris):\n{data}"},
        ]
        text = self._chat(messages, temperature=0.2).strip()
        return text or "Data ditemukan, tetapi jawaban tidak dapat dirumuskan."

    # ---------- mode offline ----------
    def _offline(self, conn, question: str) -> dict[str, Any]:
        """Jawaban tanpa LLM: filter kategorikal + agregasi sederhana."""
        return offline.answer(conn, question, ada_key=bool(self.api_key))

    # ---------- entry point ----------
    def ask(self, question: str, history: list[dict[str, str]] | None = None,
            lang: str = "id") -> dict[str, Any]:
        question = (question or "").strip()
        history = history or []
        if not question:
            return {"answer": "Silakan tulis pertanyaan Anda.", "sql": None,
                    "columns": [], "rows": [], "truncated": False, "mode": self.mode}
        if not self.db_path.exists():
            return {"answer": f"File database tidak ditemukan: `{self.db_path}`.\n"
                              "Jalankan `python make_demo.py` atau impor data Anda dengan `python ingest.py`.",
                    "sql": None, "columns": [], "rows": [], "truncated": False, "mode": self.mode}

        conn = db.connect(self.db_path)
        try:
            if not self.api_key:
                hasil = self._offline(conn, question)
                if _wants_chart(question):
                    hasil["chart"] = _chart_spec(
                        question, hasil.get("columns") or [], hasil.get("rows") or [])
                return hasil

            if _wants_map(question):
                konteks = question + " " + " ".join(
                    str(h.get("content") or "") for h in history[-4:])
                cepat = _peta_gudang_langsung(conn, konteks)
                if cepat:
                    return cepat

            stok_cepat = _stok_gudang_langsung(conn, question)
            if stok_cepat:
                return stok_cepat

            tanya_rule = question
            if re.search(r"^(cek(\s+lagi|\s+ulang)?|ulangi|yang tadi|sama|lalu)\b", question.strip(), re.I):
                for _item in reversed(history):
                    if _item.get("role") == "user" and (_item.get("content") or "").strip():
                        tanya_rule = (_item["content"] + " " + question).strip()
                        break

            personel = _personel_coverage(conn, tanya_rule)
            if personel:
                return personel

            beli = _pembelian_material(conn, tanya_rule)
            if beli:
                return beli

            schema = db.schema_summary(conn)
            try:
                import brandstore as _bs
                _petunjuk = _bs.petunjuk_istilah(question)
                if not _petunjuk and re.search(
                        r"(toko|store)\s+(itu|tersebut|ini)|di sana|toko tadi", question, re.I):
                    for _item in reversed(history):
                        if _item.get("role") == "user":
                            _petunjuk = _bs.petunjuk_istilah(_item.get("content") or "")
                            if _petunjuk:
                                break
                if _petunjuk:
                    schema = schema + chr(10) + chr(10) + _petunjuk
            except Exception:
                pass
            schema = schema + chr(10) + chr(10) + GLOSARIUM_PERSONEL
            try:
                sql, err = self._generate_sql(question, schema, history, conn)
            except LLMError as exc:
                fallback = self._offline(conn, question)
                fallback["answer"] = (
                    f"⚠️ {_pesan_ramah(exc)} Jawaban di bawah dibuat dari data langsung "
                    "(mode offline), jadi narasinya lebih sederhana.\n\n" + fallback["answer"]
                )
                return fallback

            if not sql:
                names = ", ".join(f"`{t.name}`" for t in db.list_tables(conn)[:12])
                return {
                    "answer": f"Saya belum bisa menjawab itu dari data yang ada.\n\n**Alasan:** {err}\n\n"
                              f"Tabel yang tersedia: {names}.\n"
                              "Coba sebutkan tabel, kolom, atau rentang waktu yang lebih spesifik.",
                    "sql": None, "columns": [], "rows": [], "truncated": False, "mode": "llm",
                }

            result = db.run_query(conn, sql, max_rows=int(self.cfg.get("max_rows", 200)))
            if not result.rows:
                # satu percobaan perbaikan: longgarkan filter
                try:
                    sql2, _ = self._generate_sql(
                        question + "\n\nCatatan: query sebelumnya menghasilkan 0 baris. "
                                   "Longgarkan filter (pakai LIKE), jangan mengunci store_code "
                                   "atau status yang tidak diminta.",
                        schema, history, conn)
                except LLMError:
                    sql2 = None
                if sql2 and sql2 != sql:
                    try:
                        ulang = db.run_query(conn, sql2, max_rows=int(self.cfg.get("max_rows", 200)))
                        if ulang.rows:
                            sql, result = sql2, ulang
                    except Exception:  # noqa: BLE001
                        pass

            if not result.rows:
                answer = ("Tidak ada data yang cocok dengan filter yang saya susun. "
                          "Coba sebutkan nama tabel/item lain, atau minta tanpa filter "
                          "(mis. \"semua gudang\").")
            else:
                try:
                    answer = self._narrate(question, sql, result, lang, _petunjuk if "_petunjuk" in dir() else "")
                except LLMError as exc:
                    answer = (f"⚠️ Data berhasil diambil, tetapi narasi gagal dibuat ({exc}).\n\n"
                              + _markdown_table(result.columns, result.rows[:20]))
            chart = _chart_spec(question, result.columns, result.rows) if _wants_chart(question) else None
            peta = _map_spec(result.columns, result.rows) if _wants_map(question) else None
            if peta:
                import re as _re
                answer = _re.sub(
                    r"(?i)(mohon maaf,?\s*)?saya tidak (dapat|bisa) menampilkan peta[^.]*\.",
                    "", answer or "")
                answer = _re.sub(
                    r"(?i)saya tidak memiliki fitur untuk menampilkan peta[^.]*\.",
                    "", answer or "")
                answer = _re.sub(r"(?i)\s*n?#{1,6}\s*$", "", answer).strip()
                answer = "📍 Peta lokasi ditampilkan di bawah ini.\n\n" + answer
            return {"answer": answer, "sql": sql, "columns": result.columns,
                    "rows": result.rows, "truncated": result.truncated, "mode": "llm",
                    "chart": chart, "map": peta}
        finally:
            conn.close()


CHART_WORDS = (
    "grafik", "chart", "diagram", "visualisasi", "plot", "tren", "trend",
    "pie", "donut", "doughnut", "lingkaran", "batang", "kolom", "bar",
    "persentase", "proporsi", "distribusi", "komposisi",
    "饼图", "图表", "柱状", "圆环", "占比", "分布",
)

MAP_WORDS = ("peta", "map", "jarak", "rute", "route", "lokasi", "dijkstra", "bellman", "terdekat")



GLOSARIUM_PERSONEL = """
ISTILAH PERSONEL & WILAYAH (WAJIB DIPAKAI):
- Tabel `toko` adalah master toko. Kolom personel: regional_manager (RSM), area_manager (ABM),
  salesman (DM/salesman).
- Wilayah: region / region_canonical (area), sale_org_terminal (terminal), city, province_canonical.
- "DM yang meng-cover area mana" = SELECT region_canonical, sale_org_terminal FROM toko
  WHERE UPPER(salesman) LIKE '%NAMA%' GROUP BY 1,2.
- "ABM ..." pakai area_manager; "RSM ..." pakai regional_manager.
- Jangan memakai tabel posm_dm / posm_abm untuk pertanyaan coverage personel; itu rekap POSM.
"""



def _personel_coverage(conn, question: str) -> dict | None:
    """Jawab pertanyaan 'DM/ABM/RSM X cover area mana' langsung dari tabel toko."""
    q = question.lower()
    if not re.search(r"cover|coverage|meng-?cover|wilayah|area|pegang|handle|tangani", q):
        return None
    peran_kata = re.search(r"\b(dm|abm|rsm|salesman|sales|manager)\b", q)
    tokens = re.findall(r"[A-Za-z]{4,}", question)
    lupakan = {
        "yang", "mana", "saja", "area", "wilayah", "cover", "coverage", "mengcover",
        "untuk", "dari", "toko", "store", "data", "nama", "atas", "adalah", "dimana",
        "salesman", "manager", "sales", "bapak", "ibu", "pak", "bu", "mas", "mbak",
    }
    kandidat: list[tuple[str, str]] = []
    for tok in sorted(set(tokens), key=len, reverse=True):
        if tok.lower() in lupakan:
            continue
        for peran, kol in (("DM", "salesman"), ("ABM", "area_manager"), ("RSM", "regional_manager")):
            rows = conn.execute(
                f"SELECT DISTINCT {kol} FROM toko WHERE {kol} IS NOT NULL AND UPPER({kol}) LIKE ?",
                (f"%{tok.upper()}%",)).fetchall()
            for r in rows:
                nama = str(r[0]).strip()
                if nama and (peran, nama) not in kandidat:
                    kandidat.append((peran, nama))
        if kandidat:
            break
    if not kandidat:
        return None
    if peran_kata:
        diminta = peran_kata.group(1).upper()
        cocok = [x for x in kandidat if x[0] == diminta]
        if cocok:
            kandidat = cocok

    kolom = {"DM": "salesman", "ABM": "area_manager", "RSM": "regional_manager"}
    hasil_rows, judul, sql_akhir = [], [], ""
    for peran, nama in kandidat[:3]:
        kol = kolom[peran]
        sql_akhir = (f"SELECT '{peran}' peran, COALESCE(region_canonical, region) area, "
                     f"sale_org_terminal terminal, COUNT(*) toko, MIN(area_manager) abm, "
                     f"MIN(regional_manager) rsm FROM toko WHERE UPPER({kol})=? "
                     f"GROUP BY 1,2,3 ORDER BY 2,3")
        rows = conn.execute(sql_akhir, (nama.upper(),)).fetchall()
        for r in rows:
            hasil_rows.append([peran, nama, r[1], r[2], r[3], r[4], r[5]])
        area = sorted({str(r[1]) for r in rows if r[1]})
        term = sorted({str(r[2]) for r in rows if r[2]})
        total = sum(int(r[3] or 0) for r in rows)
        judul.append(f"**{nama}** terdaftar sebagai **{peran}**. Area coverage: "
                     f"**{', '.join(area) or '-'}**; terminal: {', '.join(term) or '-'}; "
                     f"{total} toko.")
    return {
        "answer": "\n\n".join(judul),
        "sql": sql_akhir,
        "columns": ["Peran", "Nama", "Area", "Terminal", "Toko", "ABM", "RSM"],
        "rows": hasil_rows,
        "truncated": False,
        "mode": "rule",
    }



def _pembelian_material(conn, question: str) -> dict | None:
    """Jawab 'berapa demo table dibeli tahun X' dengan padanan istilah material."""
    q = question.lower()
    if not re.search(r"beli|dibeli|pembelian|purchase|belanja|dipesan", q):
        if not re.search(r"(ada\s+)?berapa|jumlah|total", q):
            return None
        if re.search(r"stok|stock|terpasang|aset\s+di\s+toko|gudang|warehouse", q):
            return None
    m = re.search(r"(20\d{2})", question)
    if not m:
        return None
    tahun = m.group(1)
    if re.search(r"demo table|meja demo|meja display|体验台|demo meja", q):
        pola = ["%MEJA DEMO%", "%MEJA DISPLAY%", "%体验台%"]
        label = "demo table / meja demo / meja display"
    elif re.search(r"meja stand promosi|meja promosi|stand promosi", q):
        pola = ["%MEJA STAND PROMOSI%", "%MEJA PROMOSI%"]
        label = "meja stand promosi"
    elif re.search(r"lightbox|light box|neon ?box|integrated light|灯箱", q):
        pola = ["%LIGHTBOX%", "%LIGHT BOX%", "%NEON BOX%", "%NEONBOX%", "%INTEGRATED LIGHT%"]
        label = "lightbox / neon box kain / integrated lightbox"
    elif re.search(r"\bmeja\b", q):
        pola = ["%MEJA%"]
        label = "meja"
    else:
        return None

    kondisi = " OR ".join(["UPPER(goods) LIKE ?"] * len(pola))
    args = [tahun] + [p.upper() for p in pola]
    rows = conn.execute(f"""SELECT goods, SUM(qty) qty, COUNT(*) baris,
                                   MIN(tanggal) awal, MAX(tanggal) akhir
                            FROM pembelian_aset
                            WHERE tahun=? AND ({kondisi})
                            GROUP BY goods ORDER BY qty DESC""", args).fetchall()
    if not rows:
        return None
    total = sum(float(r[1] or 0) for r in rows)
    baris = sum(int(r[2] or 0) for r in rows)
    rincian = "\n".join(f"- {r[0]}: **{int(r[1] or 0)} unit** ({r[2]} baris)" for r in rows[:12])
    sql = (f"SELECT goods, SUM(qty) qty, COUNT(*) baris FROM pembelian_aset "
           f"WHERE tahun='{tahun}' AND ({kondisi}) GROUP BY goods ORDER BY qty DESC")
    return {
        "answer": (f"Pembelian **{label}** tahun **{tahun}**: **{int(total)} unit** "
                   f"dari {baris} baris transaksi.\n\n{rincian}"),
        "sql": sql,
        "columns": ["goods", "qty", "baris", "awal", "akhir"],
        "rows": [list(r) for r in rows],
        "truncated": False,
        "mode": "rule",
    }


def _wants_map(question: str) -> bool:
    q = (question or "").lower()
    return any(k in q for k in MAP_WORDS)


def _map_spec(columns: list[str], rows: list[list[Any]]) -> dict | None:
    """Bangun titik peta dari hasil query yang memuat latitude/longitude.

    Mendukung satu pasang koordinat per baris maupun dua pasang
    (mis. latitude/longitude toko + lat_gudang/lon_gudang).
    """
    if len(rows) < 1:
        return None
    nama_kol = [str(c).lower() for c in columns]

    def cari(*kunci: str) -> int | None:
        for i, c in enumerate(nama_kol):
            if any(k == c or k in c for k in kunci):
                return i
        return None

    # kumpulkan pasangan (lat, lon, label) untuk berbagai gaya nama kolom
    pasangan: list[tuple[int, int, str]] = []
    for i, c in enumerate(nama_kol):
        if "lat" not in c:
            continue
        prefix, _, suffix = c.partition("lat")
        calon = [prefix + "lon", prefix + "lng", prefix + "longitude"]
        if suffix:
            calon += ["lon" + suffix, "lng" + suffix, "longitude" + suffix]
        for kandidat in calon:
            if kandidat in nama_kol:
                j = nama_kol.index(kandidat)
                if (i, j) not in [(a, b) for a, b, _ in pasangan]:
                    pasangan.append((i, j, (prefix + suffix).strip("_")))
                break

    if not pasangan:
        return None

    from math import asin, cos, radians, sin, sqrt

    def jarak_km(a, b, c, d) -> float:
        dlat, dlon = radians(c - a), radians(d - b)
        x = sin(dlat / 2) ** 2 + cos(radians(a)) * cos(radians(c)) * sin(dlon / 2) ** 2
        return round(2 * 6371 * asin(sqrt(x)), 1)

    i_nama_gudang = cari("nama_gudang", "warehouse_name", "gudang")
    i_nama_toko = cari("store_name", "nama_toko", "nama")
    i_kode = cari("kode", "store_code")
    i_jarak = cari("jarak")

    titik: list[dict] = []
    terlihat: set[str] = set()
    asal: dict | None = None

    for idx, r in enumerate(rows[:60]):
        for lat_i, lon_i, label_akhiran in pasangan:
            try:
                lat = float(r[lat_i])
                lon = float(r[lon_i])
            except (TypeError, ValueError, IndexError):
                continue
            gudang = any(k in label_akhiran for k in ("gudang", "wh", "warehouse"))
            nama_i = i_nama_gudang if gudang else i_nama_toko
            nama = str(r[nama_i]) if nama_i is not None and nama_i < len(r) and r[nama_i] else ""
            if not nama:
                nama = f"Titik {idx + 1}"
            kunci = f"{round(lat,4)}|{round(lon,4)}"
            if kunci in terlihat:
                continue
            terlihat.add(kunci)
            titik.append({"nama": nama, "kode": "", "jenis": "Gudang" if gudang else "Toko",
                          "lat": lat, "lon": lon, "row": idx})

        if asal is None:
            try:
                asal = {"nama": str(r[i_nama_toko]) if i_nama_toko is not None and i_nama_toko < len(r) else "Toko",
                        "kode": str(r[i_kode]) if i_kode is not None and i_kode < len(r) else "",
                        "jenis": "Toko",
                        "lat": float(r[pasangan[0][0]]), "lon": float(r[pasangan[0][1]]),
                        "row": idx}
            except (TypeError, ValueError, IndexError):
                continue

    if asal is None or len(titik) < 2:
        return None

    titik = [t for t in titik if not (t["lat"] == asal["lat"] and t["lon"] == asal["lon"])]
    titik = [asal] + titik

    for i, t in enumerate(titik):
        d = 0.0
        if i > 0:
            d = jarak_km(asal["lat"], asal["lon"], t["lat"], t["lon"])
            if i_jarak is not None:
                try:
                    nilai = float(rows[t["row"]][i_jarak])
                    if nilai > 0:
                        d = nilai
                except (TypeError, ValueError, IndexError):
                    pass
        t["jarak_km"] = d

    titik = [titik[0]] + sorted(titik[1:], key=lambda t: t["jarak_km"])
    for i, t in enumerate(titik):
        t["label"] = chr(65 + i)
    return {"center": [asal["lat"], asal["lon"]], "titik": titik,
            "rute": [t["label"] for t in titik]}


def _wants_chart(question: str) -> bool:
    q = (question or "").lower()
    # toleransi salah ketik: "pie chat", "piechart", "pie chart"
    if re.search(r"pie\s*cha?r?t", q):
        return True
    for k in CHART_WORDS:
        if len(k) <= 3:
            if re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", q):
                return True
        elif k in q:
            return True
    return False


def _chart_spec(question: str, columns: list[str], rows: list[list[Any]]) -> dict | None:
    """Bangun spesifikasi chart sederhana dari hasil query (tanpa panggilan LLM)."""
    if len(columns) < 2 or len(rows) < 2:
        return None
    rows = rows[:25]
    labels = [str(r[0])[:30] for r in rows]
    series: list[dict] = []
    for j in range(1, len(columns)):
        values: list[float] = []
        valid = True
        for r in rows:
            v = r[j]
            if isinstance(v, (int, float)):
                values.append(float(v))
            else:
                try:
                    values.append(float(str(v).replace(",", ".")))
                except (TypeError, ValueError):
                    valid = False
                    break
        if valid and len(values) == len(rows) and any(abs(v) > 0 for v in values):
            series.append({"name": str(columns[j]), "data": values})
    if not series:
        return None

    q = (question or "").lower()
    kata_pie = ("persentase", "proporsi", "distribusi", "komposisi", "donut",
                "doughnut", "pie", "lingkaran", "饼", "圆环", "占比", "分布")
    if any(w in q for w in kata_pie) and len(series) == 1:
        gabung: dict[str, float] = {}
        nama: dict[str, str] = {}
        for label, nilai in zip(labels, series[0]["data"]):
            kunci = str(label).strip().upper()
            gabung[kunci] = gabung.get(kunci, 0.0) + float(nilai)
            nama.setdefault(kunci, str(label).strip())
        if len(gabung) != len(labels):
            labels = [nama[k] for k in gabung]
            series = [{"name": series[0]["name"], "data": list(gabung.values())}]
    if any(w in q for w in kata_pie) and len(series) == 1 and len(labels) > 8:
        pasangan = sorted(zip(labels, series[0]["data"]), key=lambda x: -abs(x[1]))
        atas = pasangan[:7]
        sisa = sum(v for _, v in pasangan[7:])
        labels = [k for k, _ in atas] + ["Others"]
        series = [{"name": series[0]["name"], "data": [v for _, v in atas] + [sisa]}]
    if any(w in q for w in kata_pie) and len(series) == 1 and len(labels) <= 8:
        jenis = "doughnut"
    elif "tren" in q or any(re.match(r"^\d{4}[-/]\d{1,2}", l.strip()) for l in labels[:3]):
        jenis = "line"
    else:
        jenis = "bar"

    return {
        "type": jenis,
        "labels": labels,
        "series": series[:3],
        "title": (question or "")[:90],
    }


def _peta_gudang_langsung(conn, question: str) -> dict | None:
    """Bangun peta jarak toko->semua gudang tanpa lewat SQL AI."""
    import re as _re
    from math import asin, cos, radians, sin, sqrt

    m = _re.search(r"\b([A-Z]{2,6}\s?\d{3,5})\b", (question or "").upper())
    if not m:
        return None
    kode = m.group(1).replace(" ", "")
    toko = conn.execute(
        "SELECT store_code, store_name, latitude, longitude FROM toko WHERE store_code = ?",
        (kode,)).fetchone()
    if not toko:
        return None
    gudang = conn.execute(
        "SELECT kode, nama, latitude, longitude FROM warehouse "
        "WHERE latitude IS NOT NULL AND longitude IS NOT NULL").fetchall()
    if not gudang:
        return None

    def jarak(a, b, c, d) -> float:
        dlat, dlon = radians(c - a), radians(d - b)
        x = sin(dlat / 2) ** 2 + cos(radians(a)) * cos(radians(c)) * sin(dlon / 2) ** 2
        return round(2 * 6371 * asin(sqrt(x)), 1)

    titik = [{"nama": toko[1], "kode": toko[0], "jenis": "Toko",
              "lat": toko[2], "lon": toko[3], "jarak_km": 0.0}]
    for g in gudang:
        titik.append({"nama": g[1], "kode": g[0], "jenis": "Gudang",
                      "lat": g[2], "lon": g[3],
                      "jarak_km": jarak(toko[2], toko[3], g[2], g[3])})
    titik[1:] = sorted(titik[1:], key=lambda t: t["jarak_km"])
    for i, t in enumerate(titik):
        t["label"] = chr(65 + i)

    kolom = ["jenis", "kode", "nama", "latitude", "longitude", "jarak_km"]
    baris = [[t["jenis"], t["kode"], t["nama"], t["lat"], t["lon"], t["jarak_km"]] for t in titik]
    terdekat = titik[1]
    jawab = (f"Peta jarak dari **{toko[1]}** ({toko[0]}) ke {len(titik) - 1} gudang inti. "
             f"Gudang terdekat: **{terdekat['nama']}** ({terdekat['jarak_km']} km).\n\n"
             "Garis biru = gudang terdekat, garis putus-putus = gudang lain. "
             "Jarak dihitung lurus (haversine), bukan jarak tempuh jalan.")
    return {"answer": jawab, "sql": None, "columns": kolom, "rows": baris,
            "truncated": False, "mode": "peta",
            "map": {"center": [toko[2], toko[3]], "titik": titik,
                    "rute": [t["label"] for t in titik]}}


def _pesan_ramah(exc: Exception) -> str:
    """Ubah error teknis menjadi satu kalimat yang mudah dipahami."""
    s = str(exc)
    if "HTTP 503" in s or "UNAVAILABLE" in s.upper() or "high demand" in s.lower():
        return "Layanan AI sedang sibuk (503), permintaan ditolak sementara."
    if "HTTP 429" in s:
        return "Kuota AI sedang penuh (429), coba lagi beberapa saat."
    if "HTTP 401" in s or "HTTP 403" in s:
        return "API key AI tidak valid atau kedaluwarsa."
    if "HTTP 404" in s:
        return "Model AI tidak tersedia (404)."
    if "timeout" in s.lower() or "timed out" in s.lower():
        return "Layanan AI tidak merespons tepat waktu."
    return "Layanan AI tidak dapat dihubungi."


def _stok_gudang_langsung(conn, question: str) -> dict | None:
    """Jawab pertanyaan stok gudang tanpa SQL AI (lebih presisi)."""
    import istilah

    q = (question or "").lower()
    if "gudang" not in q:
        return None

    baku = istilah.cari_baku(q)
    if not baku:
        return None
    pola = istilah.pola_like(baku)
    kata = baku

    daftar_wh = conn.execute("SELECT kode, nama FROM warehouse").fetchall()
    wh_diminta = None
    for kd, nm in daftar_wh:
        bagian = (nm or "").lower().replace("gudang", "").strip()
        if bagian and bagian in q:
            wh_diminta = (kd, nm)
            break

    syarat = " OR ".join("UPPER(s.nama_barang) LIKE ?" for _ in pola)
    sql = ("SELECT w.kode, w.nama, w.latitude, w.longitude, s.nama_barang, s.qty "
           "FROM warehouse_stok s JOIN warehouse w ON w.kode = s.warehouse_kode "
           f"WHERE ({syarat}) AND s.qty > 0")
    params: list = list(pola)
    if wh_diminta:
        sql += " AND w.kode = ?"
        params.append(wh_diminta[0])
    sql += " ORDER BY w.nama, s.nama_barang"
    rows = conn.execute(sql, tuple(params)).fetchall()

    if not rows:
        tempat = f" di **{wh_diminta[1]}**" if wh_diminta else " di gudang inti"
        return {"answer": f"Tidak ada stok **{kata}**{tempat} saat ini.",
                "sql": None, "columns": ["gudang", "barang", "qty"], "rows": [],
                "truncated": False, "mode": "stok"}

    per_gudang: dict[str, dict] = {}
    baris = []
    for kode, nama, lat, lon, barang, qty in rows:
        agg = per_gudang.setdefault(kode, {"nama": nama, "lat": lat, "lon": lon, "qty": 0,
                                           "barang": []})
        agg["qty"] += qty
        agg["barang"].append(f"{barang} ({qty})")
        baris.append([nama, barang, qty])

    total = sum(v["qty"] for v in per_gudang.values())
    rincian = "\n".join(
        f"- **{v['nama']}**: {v['qty']} unit — {', '.join(v['barang'][:3])}"
        for v in sorted(per_gudang.values(), key=lambda x: -x["qty"]))

    catatan = f"\n\nIstilah **{kata}** mencakup: {', '.join(istilah.ISTILAH.get(kata, []))}."

    return {
        "answer": f"Stok **{kata}** di gudang inti: **{total} unit** dari {len(per_gudang)} gudang.\n\n"
                  f"{rincian}{catatan}",
        "sql": None, "columns": ["gudang", "barang", "qty"], "rows": baris,
        "truncated": False, "mode": "stok",
    }


def _markdown_table(columns: list[str], rows: list[list[Any]]) -> str:
    if not columns:
        return ""
    head = "| " + " | ".join(str(c) for c in columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    body = []
    for r in rows:
        body.append("| " + " | ".join("" if v is None else str(v) for v in r) + " |")
    return "\n".join([head, sep, *body])
