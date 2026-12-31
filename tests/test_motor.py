import sys
from pathlib import Path

import numpy as np
import pymupdf
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import makale  # noqa: E402
from metin import Parca, cumleler  # noqa: E402

DOLGU = ("The proposed encoder reads the whole sentence at once. It was trained for 12 hours on two machines. "
         "Every layer keeps the order of the words, and the output is a single vector. ")


@pytest.fixture
def pdf(tmp_path):
    """İki sütunlu küçük bir makale: başlık, özet, iki bölüm, kaynakça, sayfa numarası."""
    d = pymupdf.open()
    s = d.new_page(width=600, height=800)
    s.insert_text((120, 60), "Small Encoders for Turkish", fontsize=20, fontname="hebo")
    s.insert_text((60, 110), "Abstract", fontsize=12, fontname="hebo")
    s.insert_textbox((60, 120, 290, 330), DOLGU * 2, fontsize=10)
    s.insert_text((60, 350), "1 Introduction", fontsize=12, fontname="hebo")
    s.insert_textbox((60, 360, 290, 700), "Left column text comes first. " + DOLGU * 2, fontsize=10)
    s.insert_text((320, 110), "2 Method", fontsize=12, fontname="hebo")
    s.insert_textbox((320, 120, 550, 400), "Right column text comes second. We use atten-\ntion in 4 heads. " + DOLGU, fontsize=10)
    s.insert_text((320, 500), "References", fontsize=12, fontname="hebo")
    s.insert_textbox((320, 510, 550, 700), "Someone et al. A cited paper about bananas. " * 5, fontsize=10)
    s.insert_text((300, 780), "1", fontsize=9)
    yol = tmp_path / "a.pdf"
    d.save(yol)
    return yol


def test_makale_okuma(pdf):
    m = makale.oku(str(pdf), "a")
    assert m.ad == "Small Encoders for Turkish" and m.sayfa == 1
    assert [b for b in dict.fromkeys(p.bolum for p in m.parcalar)] == ["Abstract", "1 Introduction", "2 Method"]
    metin = " ".join(p.metin for p in m.parcalar)
    assert "attention in 4 heads" in metin and "bananas" not in metin
    assert metin.index("Left column") < metin.index("Right column")


def test_yazisiz_pdf_reddedilir(tmp_path):
    d = pymupdf.open()
    d.new_page()
    d.save(tmp_path / "bos.pdf")
    with pytest.raises(ValueError):
        makale.oku(str(tmp_path / "bos.pdf"), "b")


def test_cumle_bolme():
    assert cumleler("See Smith et al. 2019 for details. We use Fig. 3 here.") == ["See Smith et al. 2019 for details.", "We use Fig. 3 here."]
