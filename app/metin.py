"""Metin yardımcıları ve arama parçası."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

_KATLA = str.maketrans("çğıöşüâîû", "cgiosuaiu")


@dataclass
class Parca:
    id: str
    makale: str
    sayfa: int       # 1'den başlar
    bolum: str       # "3.2 Attention"
    metin: str
    satirlar: list = field(default_factory=list, repr=False)     # [sayfa, x0, y0, x1, y1, yazı], sayfaya oranla

    def sozluk(self) -> dict:
        return asdict(self)


def katla(s: str) -> str:
    """Türkçe harfleri arama için sadeleştirir."""
    return s.replace("İ", "i").replace("I", "ı").lower().translate(_KATLA)


def cumleler(s: str) -> list[str]:
    s = re.sub(r"\b(et al|i\.e|e\.g|Fig|Eq|Sec|vs|cf|resp)\.\s", lambda m: m[0].strip() + "\u00a0", s)
    return [c.replace("\u00a0", " ").strip() for c in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ(\[•])", s) if c.strip()]
