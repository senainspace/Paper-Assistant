"""Paper Assistant: yalnızca bu bilgisayardan açılan yerel web uygulaması."""
from __future__ import annotations

import json
import os
import sys
import threading
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).parent))

import sohbet  # noqa: E402
from kutuphane import EN_BUYUK, kitaplik, sayfa_resmi  # noqa: E402
from modeller import durum, modeller  # noqa: E402

PORT = int(os.environ.get("PAPERASSISTANT_PORT", "8099"))
KOK = Path(__file__).parent


@asynccontextmanager
async def yasam(_: FastAPI):
    modeller.baslat()
    kitaplik.baslat()
    yield
    for s in (modeller.gomme, modeller.sohbet):
        if s:
            s.kapat()


app = FastAPI(lifespan=yasam, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def sadece_bu_bilgisayar(istek: Request, devam):
    """Başka bir sitenin tarayıcı üzerinden bu sunucuya istek atmasını engeller."""
    izinli = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}
    koken = istek.headers.get("origin")
    if istek.headers.get("host") not in izinli or (koken and koken.split("//")[-1] not in izinli):
        return JSONResponse({"detail": "İzin yok"}, 403)
    y = await devam(istek)
    y.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:"
    y.headers["Cache-Control"] = "no-cache"
    return y


class Tur(BaseModel):
    soru: str = ""
    cevap: str = ""


class Soru(BaseModel):
    soru: str = Field(min_length=2, max_length=1000)
    makaleler: list[str] = Field(default=[], max_length=200)
    gecmis: list[Tur] = Field(default=[], max_length=20)


@app.get("/api/durum")
def durum_ver():
    return {"uygulama": "paper-assistant", **durum.sozluk()}


@app.post("/api/tekrar")
def tekrar():
    if durum.asama == "hata":
        durum.asama = "bekliyor"
        modeller.baslat()
    return durum.sozluk()


@app.get("/api/makaleler")
def makaleler():
    return kitaplik.sozluk()


@app.post("/api/makaleler")
async def makale_ekle(istek: Request, dosya: str = "makale.pdf"):
    veri = bytearray()
    async for p in istek.stream():
        veri += p
        if len(veri) > EN_BUYUK:
            raise HTTPException(413, "Dosya çok büyük, en fazla 60 MB olabilir.")
    try:
        return {"kod": kitaplik.ekle(bytes(veri), dosya)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/makaleler/{kod}")
def makale_sil(kod: str):
    if not kitaplik.sil(kod):
        raise HTTPException(404, "Makale silinemedi")
    return {}


def _makale(kod: str) -> dict:
    m = kitaplik.makaleler.get(kod)
    if not m or not m["sayfa"] or not kitaplik.yol(kod).exists():
        raise HTTPException(404, "Makale bulunamadı")
    return m


@app.get("/api/sayfa/{kod}/{no}.jpg")
def sayfa(kod: str, no: int, w: int = 1100):
    if not 1 <= no <= _makale(kod)["sayfa"]:
        raise HTTPException(404, "Sayfa bulunamadı")
    return Response(sayfa_resmi(kod, no, min(max(w, 160), 1800)), media_type="image/jpeg")


@app.get("/api/pdf/{kod}.pdf")
def pdf(kod: str):
    _makale(kod)
    return FileResponse(kitaplik.yol(kod), media_type="application/pdf")


@app.post("/api/sor")
def sor(s: Soru):
    if durum.asama != "hazir":
        raise HTTPException(503, "Model hazırlanıyor, birazdan sorabilirsin.")
    if not any(k in kitaplik.vektorler for k in (s.makaleler or kitaplik.makaleler)):
        raise HTTPException(503, "Makale hâlâ okunuyor, birazdan sorabilirsin.")

    def akis():
        try:
            for tur, veri in sohbet.cevapla(s.soru, [t.model_dump() for t in s.gecmis], s.makaleler):
                yield f"event: {tur}\ndata: {json.dumps(veri, ensure_ascii=False)}\n\n"
        except Exception as e:
            print("Cevap hatası:", repr(e), file=sys.stderr)
            veri = {"yazi": "Model cevap veremedi. Tekrar dene; sürerse uygulamayı kapatıp Baslat.bat ile yeniden aç."}
            yield f"event: hata\ndata: {json.dumps(veri, ensure_ascii=False)}\n\n"
    return StreamingResponse(akis(), media_type="text/event-stream")


@app.get("/")
def ana():
    return FileResponse(KOK / "static" / "index.html")


app.mount("/static", StaticFiles(directory=KOK / "static"), name="static")


def acik_mi() -> bool:
    try:
        return httpx.get(f"http://127.0.0.1:{PORT}/api/durum", timeout=2, trust_env=False).json().get("uygulama") == "paper-assistant"
    except Exception:
        return False


if __name__ == "__main__":
    adres = f"http://localhost:{PORT}"
    if acik_mi():
        print("Uygulama zaten açık, tarayıcı açılıyor.")
        webbrowser.open(adres)
        sys.exit(0)
    print(f"\n  Paper Assistant açılıyor: {adres}\n  Kapatmak için bu pencereyi kapat.\n")
    if "--tarayici-yok" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [adres]).start()
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")
