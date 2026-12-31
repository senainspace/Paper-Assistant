'use strict';
/* Her makaleye fikrini anlatan bir kapak çizer. Çizim alanı 100 x 139. */
const cizgi = (d, k = '') => `<path d="${d}" ${k}/>`;
const daire = (x, y, r, k = '') => `<circle cx="${x}" cy="${y}" r="${r}" ${k}/>`;
const kare = (x, y, w, h, k = '', r = 2) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" ${k}/>`;
const DOLU = 'fill="var(--k2)" stroke="none"', VURGU = 'fill="var(--k3)" stroke="none"';
const X = [18, 34, 50, 66, 82];

const KAPAKLAR = {
  // her kelime ötekilere bakar
  attention: { r: ['#C8285F', '#FFE3EC', '#FFC93C'], c: () =>
    X.flatMap((a, i) => X.map((b, j) => cizgi(`M${a} 72C${a} 92 ${b} 100 ${b} 120`, `stroke-width="${[.7, 3.4, 1.4][(i * 2 + j * 3) % 3]}" opacity="${[.45, 1, .7][(i * 2 + j * 3) % 3]}"`))).join('')
    + X.map((a, i) => daire(a, 72, 5, i === 1 ? VURGU : DOLU) + daire(a, 120, 5, i === 3 ? VURGU : DOLU)).join('') },
  // bazı kelimeler maskeli
  bert: { r: ['#1F5FD1', '#E3EEFF', '#FFB02E'], c: () =>
    [[24, 14, 32], [16, 30, 20], [34, 18, 14], [20, 26, 22]].map((s, i) => { let x = 13; return s.map((w, j) => { const k = kare(x, 72 + i * 14, w, 8, (i + j) % 3 === 1 ? VURGU : DOLU, 4); x += w + 4; return k; }).join(''); }).join('') },
  // belgeleri bulup getirir
  rag: { r: ['#0B7058', '#DDF7EC', '#FFD23F'], c: () =>
    [-16, -4, 8].map((a, i) => `<g transform="rotate(${a} 50 140)">${kare(26 + i * 5, 68, 36, 48, `fill="var(--k1)"`)}${[78, 86, 94].map(y => cizgi(`M${33 + i * 5} ${y}h22`)).join('')}</g>`).join('')
    + daire(66, 104, 14, 'fill="var(--k3)" stroke="var(--k1)" stroke-width="3"') + cizgi('M76 115l12 13', 'stroke="var(--k3)" stroke-width="6"') },
  // büyük matris yerine iki ince matris
  lora: { r: ['#FF8A3D', '#33160A', '#FFF1DC'], c: () =>
    kare(14, 74, 50, 50, DOLU) + [0, 1, 2, 3].map(i => cizgi(`M${24 + i * 10} 74v50M14 ${84 + i * 10}h50`, 'stroke="var(--k1)" stroke-width="1"')).join('')
    + kare(72, 74, 9, 50, VURGU) + kare(14, 60, 50, 9, VURGU) },
  // adım adım düşünür
  cot: { r: ['#6A35D9', '#EFE6FF', '#7CF0C0'], c: () =>
    cizgi('M20 74L48 84L28 101L60 104L80 124', 'stroke-width="4"') + [[20, 74], [48, 84], [28, 101], [60, 104]].map(([x, y]) => daire(x, y, 7, DOLU)).join('') + daire(80, 124, 10, VURGU) },
  // düşün, yap, bak, yine düşün
  react: { r: ['#0B5F78', '#D9F4FF', '#FF7A5C'], c: () =>
    cizgi('M24 98A26 26 0 0 1 74 88M76 98A26 26 0 0 1 26 108', 'stroke-width="7"') + cizgi('M64 91l13 3 1-14M36 105l-13-3-1 14', 'stroke-width="5"') + daire(50, 98, 8, VURGU) },
};
const KENDI = [['#24304F', '#E8ECFA', '#D5D075'], ['#8C2F1B', '#FFE9DF', '#FFC93C'], ['#1D6B3A', '#E2F7E4', '#FFD84A'], ['#5A2A6E', '#F7E5FF', '#FF9FB2']];

function kapakBilgisi(m) {
  if (KAPAKLAR[m.kod]) return KAPAKLAR[m.kod];
  const t = [...m.kod].reduce((a, h) => (a * 31 + h.charCodeAt(0)) >>> 0, 7);
  const x = 20 + t % 60;                     // kendi PDF'leri: sayfadan yayılan halkalar
  return { r: KENDI[(t >> 3) % KENDI.length], c: () => [44, 34, 24].map(r => daire(x, 116, r, 'stroke-width="4"')).join('') + daire(x, 116, 13, VURGU) };
}
function kapakRengi(e, m) {
  kapakBilgisi(m).r.forEach((r, i) => e.style.setProperty(`--k${i + 1}`, r));
  return e;
}
function kapakCiz(m) {
  const k = kapakRengi(Object.assign(document.createElement('span'), { className: 'kapak' }), m);
  k.innerHTML = `<svg viewBox="0 0 100 139" fill="none" stroke="var(--k2)" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${kapakBilgisi(m).c()}</svg><span class="kap-ad"></span>`;
  k.lastChild.textContent = m.ad.length > 28 ? m.kisa : m.ad;
  return k;
}
