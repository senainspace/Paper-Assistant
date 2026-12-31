"""Yerel modelleri indirir ve llama.cpp sunucusunu yönetir. Hepsi 127.0.0.1'de çalışır."""
from __future__ import annotations

import atexit
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import httpx
import numpy as np

# OneDrive'a karışmasın diye her şey LOCALAPPDATA altında
KOK = Path(os.environ.get("PAPERASSISTANT_VERI") or
           Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "PaperAssistant")
# Aynı modelleri kullanan başka bir uygulama varsa dosyaları oradan alır, yeniden indirmez
_YERLER = [KOK, *sorted({f.parent.parent for f in KOK.parent.glob("*/modeller/gemma-4-e2b-it-qat.gguf")} - {KOK})]
MODEL_KOK = next((k / "modeller" for k in _YERLER if (k / "modeller").exists()), KOK / "modeller")

# Docker'ın resmi model deposu; dosyalar SHA-256 özetiyle doğrulanır
MODELLER = {
    "gomme": {"depo": "ai/embeddinggemma", "dosya": "embeddinggemma-300m-q8.gguf", "boyut": 328577056,
              "sha": "a0f7b4e13c397a6e1b32c2de75b1f65a14c92ec524d5f674d94a4290a1c4969b", "ad": "EmbeddingGemma 300M"},
    "sohbet": {"depo": "ai/gemma4", "dosya": "gemma-4-e2b-it-qat.gguf", "boyut": 2620370976,
               "sha": "e531007218dfab990486a5de7676a6932d6ea8dea233d1f698d7c21cf8a16889", "ad": "Gemma 4 E2B"},
}


class ModelHatasi(Exception):
    pass


class Durum:
    asama = "bekliyor"     # indiriliyor | aciliyor | hazir | hata
    yazi = ""
    inen = 0
    toplam = 0
    hata = ""

    def sozluk(self) -> dict:
        return {k: getattr(self, k) for k in ("asama", "yazi", "inen", "toplam", "hata")}


durum = Durum()


def _indir(url: str, hedef: Path, basliklar: dict | None = None, sha: str = "") -> None:
    """Yarım kalan indirmeyi kaldığı yerden sürdürür."""
    hedef.parent.mkdir(parents=True, exist_ok=True)
    gecici = hedef.with_suffix(hedef.suffix + ".part")
    taban = durum.inen
    for deneme in range(6):
        var = gecici.stat().st_size if gecici.exists() else 0
        istek = urllib.request.Request(url)
        for k, v in (basliklar or {}).items():
            istek.add_unredirected_header(k, v)
        if var:
            istek.add_header("Range", f"bytes={var}-")
        try:
            with urllib.request.urlopen(istek, timeout=60) as r:
                if r.status != 206:
                    var = 0
                with open(gecici, "ab" if var else "wb") as f:
                    durum.inen = taban + var
                    while b := r.read(1 << 20):
                        f.write(b)
                        durum.inen += len(b)
            break
        except urllib.error.HTTPError as e:
            if e.code == 416:
                break
            hata: Exception = e
        except OSError as e:
            hata = e
        if deneme == 5:
            raise ModelHatasi(f"İndirme tamamlanamadı: {hata}")
        time.sleep(3 * (deneme + 1))
    if sha:
        h = hashlib.sha256()
        with open(gecici, "rb") as f:
            while b := f.read(1 << 22):
                h.update(b)
        if h.hexdigest() != sha:
            gecici.unlink()
            raise ModelHatasi("İnen model dosyası doğrulanamadı. Uygulamayı yeniden aç, tekrar indirilecek.")
    gecici.replace(hedef)


def _docker_token(depo: str) -> str:
    u = f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{depo}:pull"
    with urllib.request.urlopen(u, timeout=30) as r:
        return json.load(r)["token"]


def _sunucu_dosyasi() -> Path | None:
    if p := os.environ.get("LLAMA_SERVER"):
        return Path(p)
    ad = "llama-server.exe" if os.name == "nt" else "llama-server"
    return next((y for k in _YERLER for y in (k / "llama").rglob(ad)), None)


def _llama_indir() -> None:
    """Windows için llama.cpp'nin resmi CPU sürümü."""
    if os.name != "nt":
        yol = shutil.which("llama-server")
        if yol:
            os.environ["LLAMA_SERVER"] = yol
            return
        raise ModelHatasi("llama-server bulunamadı. llama.cpp kur ya da LLAMA_SERVER değişkeniyle yolunu ver.")
    mimari = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"
    istek = urllib.request.Request("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=10",
                                   headers={"User-Agent": "paper-assistant"})
    with urllib.request.urlopen(istek, timeout=30) as r:
        surumler = json.load(r)
    for s in surumler:
        for a in s.get("assets", []):
            if a["name"].endswith(f"bin-win-cpu-{mimari}.zip"):
                zipyol = KOK / "llama.zip"
                ozet = (a.get("digest") or "").removeprefix("sha256:")
                _indir(a["browser_download_url"], zipyol, sha=ozet)
                with zipfile.ZipFile(zipyol) as z:
                    z.extractall(KOK / "llama")
                zipyol.unlink()
                return
    raise ModelHatasi("llama.cpp'nin Windows sürümü bulunamadı.")


def _bos_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LlamaSunucu:
    def __init__(self, dosya: Path, ek: list[str]):
        self.port = _bos_port()
        self.url = f"http://127.0.0.1:{self.port}"
        KOK.mkdir(parents=True, exist_ok=True)
        gunluk = open(KOK / f"llama-{dosya.stem}.log", "wb")
        self.surec = subprocess.Popen(
            [str(_sunucu_dosyasi()), "-m", str(dosya), "--host", "127.0.0.1", "--port", str(self.port), *ek],
            stdout=gunluk, stderr=subprocess.STDOUT)
        atexit.register(self.kapat)

    def bekle(self, sn: int = 240) -> None:
        son = time.time() + sn
        while time.time() < son:
            if self.surec.poll() is not None:
                raise ModelHatasi("Yerel model açılamadı. Bilgisayarda boş bellek azalmış olabilir, "
                                  "başka programları kapatıp tekrar dene.")
            try:
                if httpx.get(self.url + "/health", timeout=2, trust_env=False).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.4)
        raise ModelHatasi("Yerel model zamanında açılmadı.")

    def kapat(self) -> None:
        if self.surec.poll() is None:
            self.surec.terminate()


class Modeller:
    gomme: LlamaSunucu | None = None
    sohbet: LlamaSunucu | None = None

    def baslat(self) -> None:
        threading.Thread(target=self._hazirla, daemon=True).start()

    def _hazirla(self) -> None:
        try:
            durum.hata = ""
            eksik = {k: m for k, m in MODELLER.items() if not (MODEL_KOK / m["dosya"]).exists()}
            if eksik or not _sunucu_dosyasi():
                durum.asama = "indiriliyor"
                durum.inen, durum.toplam = 0, sum(m["boyut"] for m in eksik.values())
                KOK.mkdir(parents=True, exist_ok=True)
                if shutil.disk_usage(KOK).free < durum.toplam + (1 << 30):
                    raise ModelHatasi("Diskte yer yetmiyor. Yaklaşık 4 GB boş yer gerekiyor.")
                if not _sunucu_dosyasi():
                    durum.yazi = "Model çalıştırıcısı iniyor"
                    _llama_indir()
                    durum.inen = 0
                for m in eksik.values():
                    durum.yazi = f"{m['ad']} iniyor"
                    _indir(f"https://registry-1.docker.io/v2/{m['depo']}/blobs/sha256:{m['sha']}",
                           MODEL_KOK / m["dosya"], {"Authorization": "Bearer " + _docker_token(m["depo"])}, m["sha"])
            durum.asama, durum.yazi = "aciliyor", "Model belleğe alınıyor"
            cekirdek = str(max(2, (os.cpu_count() or 4) // 2 if (os.cpu_count() or 4) > 6 else (os.cpu_count() or 4)))
            self.gomme = LlamaSunucu(MODEL_KOK / MODELLER["gomme"]["dosya"],
                                     ["--embedding", "--pooling", "mean", "-c", "2048", "-b", "2048", "-ub", "2048", "-np", "1", "-t", cekirdek])
            self.sohbet = LlamaSunucu(MODEL_KOK / MODELLER["sohbet"]["dosya"],
                                      ["-c", "8192", "-np", "1", "-t", cekirdek, "--jinja", "--reasoning-budget", "0"])
            self.gomme.bekle()
            self.sohbet.bekle()
            durum.asama, durum.yazi = "hazir", ""
        except Exception as e:
            durum.asama = "hata"
            durum.hata = str(e) if isinstance(e, ModelHatasi) else f"Beklenmeyen hata: {e}"

    # -- gömme
    def _gom(self, girdiler: list[str]) -> np.ndarray:
        if not self.gomme:
            raise ModelHatasi("Yerel model henüz hazır değil.")
        out = []
        for i in range(0, len(girdiler), 16):
            r = httpx.post(self.gomme.url + "/v1/embeddings", json={"input": girdiler[i:i + 16]}, timeout=300, trust_env=False)
            r.raise_for_status()
            out += [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
        return np.array(out, dtype=np.float32)

    def belge_gom(self, ciftler: list[tuple[str, str]]) -> np.ndarray:
        return self._gom([f"title: {b or 'none'} | text: {m}" for b, m in ciftler])

    def sorulari_gom(self, sorular: list[str]) -> np.ndarray:
        return self._gom([f"task: search result | query: {s}" for s in sorular])

    def cumleleri_gom(self, cumleler: list[str]) -> np.ndarray:
        return self._gom([f"task: sentence similarity | query: {c}" for c in cumleler])


modeller = Modeller()
