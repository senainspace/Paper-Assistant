"""Makale PDF'ini okur: satırları okuma sırasıyla alır, bölümlere ve aranacak parçalara ayırır.

Her satırın sayfadaki yeri saklanır, cevabın dayandığı cümle daha sonra bu yerlerle işaretlenir.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import pymupdf

from metin import Parca

EN_COK = 1300        # parça uzunluğu (harf)
_NO = r"(?:\d{1,2}(?:\.\d{1,2}){0,3}\.?|[A-K](?:\.\d{1,2}){0,2}\.?|(?:IX|IV|V?I{1,3}|V|X)\.)"
_BASLIK = re.compile(rf"^(?:{_NO}\s+)?[A-ZÇĞİÖŞÜ0-9“\"][^\n]{{1,90}}$")
_BILINEN = re.compile(r"^(?:%s\s+)?(abstract|özet|introduction|giriş|related works?|background|methods?|methodology|experiments?|results?|discussion|conclusions?|sonuç|"
                      r"limitations?|references|bibliography|kaynakça|kaynaklar|acknowledge?ments?|appendix.*|appendices|broader impact)\.?$" % _NO, re.I)
_KAYNAKCA = re.compile(r"^(?:%s\s+)?(references|bibliography|kaynakça|kaynaklar)\.?$" % _NO, re.I)
_ALTYAZI = re.compile(r"^(figure|fig\.|table|algorithm|şekil|tablo)\s*\d+\s*[:.|]", re.I)


@dataclass
class Satir:
    sayfa: int
    kutu: tuple[float, float, float, float]
    yazi: str
    punto: float
    kalin: bool
    blok: int


@dataclass
class Makale:
    ad: str
    sayfa: int
    parcalar: list[Parca]


def _satirlar(d: pymupdf.Document) -> list[Satir]:
    out, blok = [], 0
    for n, s in enumerate(d, 1):
        g, y = s.rect.width, s.rect.height
        for b in s.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES & ~pymupdf.TEXT_PRESERVE_LIGATURES)["blocks"]:
            blok += 1
            onceki: Satir | None = None
            for l in b.get("lines", []):
                if abs(l["dir"][0]) < .98:           # kenardaki dikey arXiv damgası, eksen yazıları
                    continue
                yazi = re.sub(r"\s+", " ", "".join(p["text"] for p in l["spans"])).strip()
                if not yazi:
                    continue
                en = max(l["spans"], key=lambda p: len(p["text"].strip()))
                x0, y0, x1, y1 = l["bbox"]
                kutu = (max(0, x0 / g), max(0, y0 / y), min(1, x1 / g), min(1, y1 / y))
                if kutu[2] <= kutu[0] or kutu[3] <= kutu[1]:
                    continue
                kalin = bool(en["flags"] & 16) or bool(re.search(r"bold|medi|demi|-B$|CMBX", en["font"], re.I))
                # Aynı satırdaki parçalar (başlık numarası ile adı, tablo sütunları) birleştirilir
                if onceki and abs(onceki.kutu[1] - kutu[1]) < .006 and kutu[0] >= onceki.kutu[2] - .005:
                    k = onceki.kutu
                    onceki.kutu = (k[0], min(k[1], kutu[1]), kutu[2], max(k[3], kutu[3]))
                    onceki.yazi += " " + yazi
                    onceki.kalin = onceki.kalin and kalin
                    continue
                onceki = Satir(n, kutu, yazi, round(en["size"], 1), kalin, blok)
                out.append(onceki)
    return out


def _govde_puntosu(satirlar: list[Satir]) -> float:
    s = Counter()
    for x in satirlar:
        s[x.punto] += len(x.yazi)
    return s.most_common(1)[0][0] if s else 10


def _kenar_yazilari(satirlar: list[Satir], sayfa: int) -> set[str]:
    """Her sayfada yinelenen üst ve alt yazılar."""
    s = Counter()
    for x in satirlar:
        if x.kutu[1] < .09 or x.kutu[3] > .91:
            s[re.sub(r"\d+", "#", x.yazi)] += 1
    return {k for k, n in s.items() if n >= max(3, sayfa * .3)}


def _baslik_mi(x: Satir, govde: float, onceki: Satir | None) -> bool:
    if len(x.yazi) > 95 or len(re.findall(r"[^\W\d_]", x.yazi)) < 3 or x.yazi.endswith((",", ";", ":")) or _ALTYAZI.match(x.yazi):
        return False
    if _BILINEN.match(x.yazi) and (x.kalin or x.punto > govde + .5 or x.yazi.isupper()):
        return True
    if not _BASLIK.match(x.yazi) or (onceki and onceki.blok == x.blok and onceki.sayfa == x.sayfa and not onceki.kalin and onceki.punto <= govde + .5):
        return False
    numarali = re.match(rf"^{_NO}\s+[^\W\d_]", x.yazi)
    buyuk = x.punto > govde + .8
    return bool(numarali and (x.kalin or buyuk) or (buyuk and x.kalin and len(x.yazi) < 70))


def _ekle(metin: str, yazi: str) -> str:
    """Satır sonu tiresini birleştirir: 'atten-' + 'tion' -> 'attention'."""
    if re.search(r"[a-zçğıöşü]-$", metin) and re.match(r"[a-zçğıöşü]", yazi):
        return metin[:-1] + yazi
    if re.search(r"[A-Z]{2}-$", metin) and re.match(r"[A-Z]{3}", yazi):
        return metin[:-1] + yazi
    return f"{metin} {yazi}" if metin else yazi


def _ad_bul(satirlar: list[Satir], d: pymupdf.Document) -> str:
    ilk = [x for x in satirlar if x.sayfa == 1 and x.kutu[1] < .5 and len(re.findall(r"[^\W\d_]", x.yazi)) > 3]
    if ilk:
        en = max(x.punto for x in ilk)
        ad = ""
        for x in ilk:
            if x.punto >= en - .3 and len(ad) < 160:
                ad = _ekle(ad, x.yazi)
        if len(ad) >= 6:
            return ad
    return (d.metadata or {}).get("title") or "Adsız makale"


def oku(yol: str, kod: str) -> Makale:
    with pymupdf.open(yol) as d:
        if d.needs_pass:
            raise ValueError("Bu PDF şifreli, şifresiz halini ekle.")
        hepsi, sayfa = _satirlar(d), len(d)
        ad = _ad_bul(hepsi, d)
    govde, kenar = _govde_puntosu(hepsi), _kenar_yazilari(hepsi, sayfa)
    satirlar = [x for x in hepsi if re.sub(r"\d+", "#", x.yazi) not in kenar
                and not (re.fullmatch(r"\d{1,4}", x.yazi) and (x.kutu[1] < .09 or x.kutu[3] > .9))]
    if sum(len(x.yazi) for x in satirlar) < 400:
        raise ValueError("Bu PDF'te okunabilir yazı yok. Taranmış bir belge olabilir.")

    parcalar: list[Parca] = []
    bolum, grup, onceki, kaynakca = "Başlangıç", [], None, False

    def bitir():
        nonlocal grup
        metin = ""
        for x in grup:
            metin = _ekle(metin, x.yazi)
        if len(re.findall(r"[^\W\d_]", metin)) >= 40:
            parcalar.append(Parca(f"{kod}-{len(parcalar)}", kod, grup[0].sayfa, bolum, metin,
                                  [[x.sayfa, *(round(k, 4) for k in x.kutu), x.yazi] for x in grup]))
        grup = []

    for x in satirlar:
        if _baslik_mi(x, govde, onceki):
            devam = onceki is not None and onceki.sayfa == x.sayfa and not grup and onceki.blok == x.blok and onceki.punto == x.punto and bolum != "Başlangıç"
            bitir()
            bolum = f"{bolum} {x.yazi}" if devam else x.yazi
            kaynakca = bool(_KAYNAKCA.match(bolum)) or (kaynakca and not re.match(r"^([A-K](\.\d+)*\.?\s|appendi|ek\b|supplement)", bolum, re.I))
            onceki = x
            continue
        onceki = x
        if kaynakca:              # kaynakça listesi her konudan söz eder ama hiçbir soruyu cevaplamaz
            continue
        boy = sum(len(g.yazi) + 1 for g in grup)
        yeni_blok = bool(grup) and x.blok != grup[-1].blok
        if yeni_blok and (_ALTYAZI.match(x.yazi) or _ALTYAZI.match(grup[0].yazi) or boy > EN_COK * .6 and re.search(r"[.!?:]$", grup[-1].yazi)) or boy > EN_COK:
            bitir()
        grup.append(x)
    bitir()
    return Makale(ad, sayfa, parcalar)
