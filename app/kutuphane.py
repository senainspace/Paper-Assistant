"""Makale kitaplığı: hazır makaleleri indirir, eklenen PDF'leri okur, arama vektörlerini saklar."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np
import pymupdf

from arama import Dizin
from makale import oku
from metin import Parca
from modeller import KOK, durum, modeller

VERI = Path(__file__).parents[1] / "data"
YER = KOK / "makaleler"
ORNEKLER = json.loads((VERI / "ornekler.json").read_text("utf-8"))
RENKLER = ["#0F766E", "#A21CAF", "#B45309", "#1D4ED8", "#BE123C", "#4D7C0F"]
EN_BUYUK = 60_000_000
_pdf_kilidi = threading.Lock()       # PyMuPDF aynı anda birden çok iş parçacığından kullanılamaz


class Kitaplik:
    def __init__(self):
        self.makaleler: dict[str, dict] = {}       # kod -> bilgi
        self.parcalar: dict[str, list[Parca]] = {}
        self.vektorler: dict[str, np.ndarray] = {}
        self._kilit = threading.RLock()
        self._sira: list[str] = []
        self._uyan = threading.Event()

    def baslat(self) -> None:
        for o in ORNEKLER:
            self.makaleler[o["kod"]] = {**o, "ornek": True, "durum": "sirada", "oran": 0, "sayfa": 0, "bolumler": []}
        for y in sorted(YER.glob("*/bilgi.json"), key=lambda y: y.stat().st_mtime) if YER.exists() else []:
            b = json.loads(y.read_text("utf-8"))
            self.makaleler.setdefault(b["kod"], {**b, "ornek": False, "durum": "sirada", "oran": 0, "sayfa": 0, "bolumler": []})
        self._sira = list(self.makaleler)
        threading.Thread(target=self._calis, daemon=True).start()

    # ------------------------------------------------ dosyalar
    def yol(self, kod: str) -> Path:
        return YER / kod / "makale.pdf"

    def ekle(self, veri: bytes, dosya: str) -> str:
        if not veri.startswith(b"%PDF"):
            raise ValueError("Bu dosya PDF değil.")
        if len(veri) > EN_BUYUK:
            raise ValueError("Dosya çok büyük, en fazla 60 MB olabilir.")
        kod = hashlib.sha256(veri).hexdigest()[:12]
        with self._kilit:
            if kod in self.makaleler and self.makaleler[kod]["durum"] != "hata":
                return kod
            self.yol(kod).parent.mkdir(parents=True, exist_ok=True)
            self.yol(kod).write_bytes(veri)
            ad = re.sub(r"[_-]+", " ", Path(dosya).stem).strip()[:120] or "Yeni makale"
            kendi = sum(not m["ornek"] for m in self.makaleler.values())
            b = {"kod": kod, "kisa": ad[:28], "ad": ad, "yazar": "", "yil": "", "renk": RENKLER[kendi % len(RENKLER)]}
            self._bilgi_yaz(b)
            self.makaleler[kod] = {**b, "ornek": False, "durum": "sirada", "oran": 0, "sayfa": 0, "bolumler": []}
            self._sira.insert(0, kod)
        self._uyan.set()
        return kod

    def _bilgi_yaz(self, b: dict) -> None:
        (YER / b["kod"] / "bilgi.json").write_text(
            json.dumps({k: b[k] for k in ("kod", "kisa", "ad", "yazar", "yil", "renk")}, ensure_ascii=False), "utf-8")

    def sil(self, kod: str) -> bool:
        with self._kilit:
            m = self.makaleler.get(kod)
            if not m or m["ornek"]:
                return False
            for s in (self.makaleler, self.parcalar, self.vektorler):
                s.pop(kod, None)
            if kod in self._sira:
                self._sira.remove(kod)
        sayfa_resmi.cache_clear()
        with _pdf_kilidi:
            shutil.rmtree(YER / kod, ignore_errors=True)
        return True

    def _indir(self, m: dict) -> None:
        hedef = self.yol(m["kod"])
        if hedef.exists() and hashlib.sha256(hedef.read_bytes()).hexdigest() == m["sha"]:
            return
        for url in m["url"]:
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "paper-assistant"}), timeout=60) as c:
                    veri = c.read(EN_BUYUK)
            except OSError:
                continue
            if hashlib.sha256(veri).hexdigest() == m["sha"]:
                hedef.parent.mkdir(parents=True, exist_ok=True)
                hedef.write_bytes(veri)
                return
        raise ValueError("Makale indirilemedi. İnternet bağlantını kontrol et.")

    # ------------------------------------------------ okuma ve dizin
    def _calis(self) -> None:
        while True:
            with self._kilit:
                kod = self._sira.pop(0) if self._sira else None
            if kod is None:
                self._uyan.wait()
                self._uyan.clear()
                continue
            m = self.makaleler.get(kod)
            if m:
                try:
                    self._hazirla(m)
                except ValueError as e:
                    m.update(durum="hata", hata=str(e))
                except Exception as e:
                    print("Makale okunamadı:", kod, repr(e))
                    m.update(durum="hata", hata="Bu PDF okunamadı.")

    def _hazirla(self, m: dict) -> None:
        kod = m["kod"]
        if m["ornek"]:
            m["durum"] = "iniyor"
            self._indir(m)
        m["durum"] = "okunuyor"
        with _pdf_kilidi:
            belge = oku(str(self.yol(kod)), kod)
        bolumler: list[dict] = []
        for p in belge.parcalar:
            if not bolumler or bolumler[-1]["ad"] != p.bolum:
                bolumler.append({"ad": p.bolum, "sayfa": p.sayfa})
        m.update(sayfa=belge.sayfa, bolumler=bolumler)
        if not m["ornek"]:
            m.update(ad=belge.ad[:200], kisa=kisa_ad(belge.ad))
            if self.yol(kod).exists():
                self._bilgi_yaz(m)
        v = self._vektorler(m, belge.parcalar)
        if v is None or kod not in self.makaleler:
            return
        self.parcalar[kod], self.vektorler[kod] = belge.parcalar, v
        dizin_yap.cache_clear()
        m.update(durum="hazir", oran=1)

    def _vektorler(self, m: dict, parcalar: list[Parca]) -> np.ndarray | None:
        ozet = hashlib.sha256("\n".join(p.bolum + p.metin for p in parcalar).encode()).hexdigest()[:16]
        for y in (VERI / "vektor" / f"{m['kod']}-{ozet}.npy", YER / m["kod"] / f"vektor-{ozet}.npy"):
            if y.exists():
                return np.load(y)
        while durum.asama != "hazir":
            if m["kod"] not in self.makaleler:
                return None
            m["durum"] = "model"
            time.sleep(.5)
        m["durum"], v = "okunuyor", []
        for n in range(0, len(parcalar), 6):
            if m["kod"] not in self.makaleler:
                return None
            v.append(modeller.belge_gom([(p.bolum, p.metin) for p in parcalar[n:n + 6]]))
            m["oran"] = min(1, (n + 6) / len(parcalar))
        son = np.vstack(v).astype(np.float16)
        np.save(YER / m["kod"] / f"vektor-{ozet}.npy", son)
        return son

    def dizin(self, kodlar: list[str]) -> Dizin | None:
        hazir = tuple(k for k in kodlar if k in self.vektorler)
        return dizin_yap(hazir) if hazir else None

    def sozluk(self) -> list[dict]:
        with self._kilit:
            return [{k: v for k, v in m.items() if k not in ("url", "sha")} for m in self.makaleler.values()]


kitaplik = Kitaplik()


@lru_cache(maxsize=24)
def dizin_yap(kodlar: tuple[str, ...]) -> Dizin:
    return Dizin([p for k in kodlar for p in kitaplik.parcalar[k]], np.vstack([kitaplik.vektorler[k] for k in kodlar]))


def kisa_ad(ad: str) -> str:
    """'BERT: Pre-training of ...' -> 'BERT'; uzun adda ilk birkaç kelime."""
    bas = ad.split(":")[0].strip()
    if ":" in ad and len(bas) <= 24:
        return bas
    out = ""
    for k in ad.split():
        if len(out) + len(k) > 24:
            break
        out = f"{out} {k}".strip()
    return out or ad[:24]


@lru_cache(maxsize=80)
def sayfa_resmi(kod: str, sayfa: int, genislik: int) -> bytes:
    with _pdf_kilidi, pymupdf.open(kitaplik.yol(kod)) as d:
        s = d[sayfa - 1]
        o = genislik / s.rect.width
        return s.get_pixmap(matrix=pymupdf.Matrix(o, o)).tobytes("jpeg", jpg_quality=84)
