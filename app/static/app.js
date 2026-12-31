'use strict';
const $ = id => document.getElementById(id);
const el = (etiket, ozellik = {}, ...cocuk) => {
  const e = Object.assign(document.createElement(etiket), ozellik);
  e.append(...cocuk.filter(c => c != null));
  return e;
};
const sayi = (x, d = 2) => x.toLocaleString('tr-TR', { maximumFractionDigits: d });

let makaleler = {}, gecmis = [], mesgul = false, hazir = false;
let kapsam = [];                       // boşsa bütün makalelerde aranır
let acik = { makale: null, sayfa: 1 };
const DEPO = 'paper-assistant-sohbet';

const ORNEKLER = [
  ['Transformer neden attention kullanıyor?', 'attention'],
  ['BERT ile LoRA arasındaki fark ne?', 'bert', 'lora'],
  ['RAG bilgi kaynağı olarak ne kullanıyor?', 'rag'],
  ['Chain of thought küçük modellerde işe yarıyor mu?', 'cot'],
];
const HIZLI = ['Bu makale ne öneriyor?', 'Yöntemi nasıl çalışıyor?', 'Sonuçları ne kadar iyi?', 'Sınırları neler?'];

const resim = (m, s, w) => `/api/sayfa/${m}/${s}.jpg?w=${w}`;
const renkVer = (e, m) => { e.style.setProperty('--renk', makaleler[m]?.renk ?? '#4A5578'); return e; };
const ad = x => `${makaleler[x.makale]?.kisa ?? 'Silinen makale'}, sayfa ${x.sayfa}`;

/* ---------- açılış ---------- */
async function basla() {
  await makaleleriAl();
  try { gecmis = JSON.parse(localStorage.getItem(DEPO)) || []; } catch { gecmis = []; }
  if (gecmis.length) {
    ekran('sohbet');
    gecmis.forEach(t => sonucuYaz(turAc(t.soru), t.son));
    sonKaynagiAc(gecmis.at(-1).son);
  }
  durumBak();
}

/* ---------- makaleler ---------- */
const DURUM = { sirada: 'Sırada', iniyor: 'İndiriliyor', okunuyor: 'Okunuyor', model: 'Model bekleniyor' };
let imza = '';
async function makaleleriAl() {
  let l;
  try { l = await (await fetch('/api/makaleler')).json(); } catch { return void setTimeout(makaleleriAl, 4000); }
  makaleler = Object.fromEntries(l.map(m => [m.kod, m]));
  kapsam = kapsam.filter(k => makaleler[k]);
  const yeni = JSON.stringify([l.map(m => [m.kod, m.durum, m.kisa, m.sayfa > 0]), kapsam]);
  if (yeni !== imza) { imza = yeni; rafYaz(l); kitaplikYaz(l); kapsamYaz(kapsam); }
  l.forEach(m => document.querySelectorAll(`[data-oran="${m.kod}"]`).forEach(e => { e.style.width = `${m.oran * 100}%`; }));
  if (l.some(m => m.durum !== 'hazir' && m.durum !== 'hata')) setTimeout(makaleleriAl, 1200);
}
function kapak(m) {
  const k = kapakCiz(m);
  if (m.durum !== 'hazir') {
    const dolu = el('i'); dolu.dataset.oran = m.kod;
    k.append(el('div', { className: 'okunuyor' + (m.durum === 'hata' ? ' hata' : '') }, m.durum === 'hata' ? m.hata : DURUM[m.durum], m.durum === 'okunuyor' ? el('span', {}, dolu) : null));
  }
  return k;
}
function rafYaz(l) {
  $('ornekler').replaceChildren(...ORNEKLER.filter(([, ...k]) => k.every(x => makaleler[x])).map(([o, ...k]) => {
    const b = el('button', { type: 'button', className: 'soru-kart', onclick: () => { kapsamYaz([]); sor(o); } },
      el('span', { className: 'kapaklar' }, ...k.map(x => kapakCiz(makaleler[x]))),
      el('span', { className: 'soru-yazi' }, el('b', { textContent: o }), el('small', { textContent: k.map(x => makaleler[x].kisa).join(' ve ') })));
    kapakRengi(b, makaleler[k[0]]);
    return b;
  }));
  const sira = [...l.filter(m => !m.ornek).reverse(), ...l.filter(m => m.ornek)].slice(0, 7);
  $('raf').replaceChildren(el('button', { type: 'button', className: 'yaprakcik ekle', onclick: dosyaSec }, el('div', { className: 'kapak' }, el('span', { textContent: '+' })), el('b', { textContent: 'Kendi PDF\'in' }), el('small', { textContent: 'Sürükle ya da seç' })),
    ...sira.map(m => {
      const b = el('button', { type: 'button', className: 'yaprakcik', onclick: () => makaleyeGir(m.kod) }, kapak(m), el('b', { textContent: m.kisa }), el('small', { textContent: [m.yazar, m.yil].filter(Boolean).join(', ') || (m.sayfa ? `${m.sayfa} sayfa` : '') }));
      b.setAttribute('aria-label', `${m.ad} makalesine sor`);
      return b;
    }));
}
function kitaplikYaz(l) {
  $('kartlar').replaceChildren(...[...l].sort((a, b) => a.ornek - b.ornek).map(m => renkVer(el('article', { className: 'kart' },
    el('button', { type: 'button', className: 'kart-kapak', onclick: () => makaleyeGir(m.kod), ariaLabel: `${m.ad}, aç` }, kapak(m)),
    el('div', {}, el('h3', { textContent: m.ad }),
      el('p', { textContent: [m.yazar, m.yil, m.sayfa ? `${m.sayfa} sayfa` : ''].filter(Boolean).join(', ') }),
      el('div', { className: 'hizli' }, ...HIZLI.map(h => el('button', { type: 'button', textContent: h, disabled: m.durum !== 'hazir', onclick: () => { git('sor'); kapsamYaz([m.kod]); sor(h); } }))),
      m.ornek ? null : el('button', { type: 'button', className: 'sil', textContent: 'Kitaplıktan çıkar', onclick: e => sil(e.target, m.kod) }))), m.kod)));
}
async function sil(d, kod) {
  if (!d.dataset.emin) { d.dataset.emin = 1; d.textContent = 'Emin misin? Çıkar'; setTimeout(() => { delete d.dataset.emin; d.textContent = 'Kitaplıktan çıkar'; }, 4000); return; }
  await fetch(`/api/makaleler/${kod}`, { method: 'DELETE' });
  if (acik.makale === kod) okuyucuBos();
  makaleleriAl();
}
function makaleyeGir(kod) {
  const m = makaleler[kod];
  if (!m.sayfa) { haberVer(m.hata || `${m.kisa} hazırlanıyor.`); return; }
  git('sor'); kapsamYaz([kod]);
  $('ok-dipnotlar').replaceChildren(renkVer(el('button', { type: 'button', textContent: m.kisa }), kod));
  $('ok-dipnotlar').firstChild.setAttribute('aria-pressed', true);
  sayfaAc(kod, 1, [], true); kutu.focus();
}
function kapsamYaz(l) {
  kapsam = l;
  $('kapsam').hidden = !l.length;
  const m = makaleler[l[0]];
  if (!m) return;
  const hizli = document.body.dataset.ekran === 'sohbet' && !gecmis.some(t => t.kapsam?.[0] === l[0]);
  $('kapsam').replaceChildren(renkVer(el('button', { type: 'button', className: 'secili', textContent: `${m.kisa} ×`, ariaLabel: `${m.kisa} seçimini kaldır, bütün makalelerde ara`, onclick: () => kapsamYaz([]) }), m.kod),
    ...(hizli ? HIZLI.map(h => el('button', { type: 'button', textContent: h, onclick: () => sor(h) })) : []));
}

/* ---------- PDF ekleme ---------- */
const dosyaSec = () => $('dosya').click();
document.querySelectorAll('[data-ekle]').forEach(b => { b.onclick = dosyaSec; });
$('dosya').onchange = e => { ekle([...e.target.files]); e.target.value = ''; };
async function ekle(dosyalar) {
  let son = null;
  for (const d of dosyalar) {
    try {
      const y = await fetch(`/api/makaleler?dosya=${encodeURIComponent(d.name)}`, { method: 'POST', headers: { 'Content-Type': 'application/pdf' }, body: d });
      const v = await y.json();
      if (!y.ok) throw new Error(v.detail);
      son = v.kod;
    } catch (e) { haberVer(e.message || 'PDF eklenemedi.'); }
  }
  await makaleleriAl();
  if (son) { kapsamYaz([son]); haberVer('Makaleyi okuyorum. Hazır olunca sorabilirsin.'); }
}
let surukle = 0;
const dosyaMi = e => [...(e.dataTransfer?.types ?? [])].includes('Files');
addEventListener('dragenter', e => { if (dosyaMi(e)) { surukle++; $('birak').hidden = false; } });
addEventListener('dragleave', e => { if (dosyaMi(e) && --surukle <= 0) { surukle = 0; $('birak').hidden = true; } });
addEventListener('dragover', e => { if (dosyaMi(e)) e.preventDefault(); });
addEventListener('drop', e => { if (!dosyaMi(e)) return; e.preventDefault(); surukle = 0; $('birak').hidden = true; ekle([...e.dataTransfer.files]); });
let haberSaat;
function haberVer(yazi) { $('haber').textContent = yazi; $('haber').hidden = false; clearTimeout(haberSaat); haberSaat = setTimeout(() => { $('haber').hidden = true; }, 5000); }

async function durumBak() {
  let d;
  try { d = await (await fetch('/api/durum')).json(); }
  catch { d = { asama: 'hata', hata: 'Uygulama kapanmış. Baslat.bat ile yeniden aç.' }; }
  hazir = d.asama === 'hazir';
  $('kurulum').hidden = hazir;
  $('kur-tekrar').hidden = d.asama !== 'hata';
  dugme();
  if (hazir) return;
  $('kur-yazi').textContent = d.asama === 'hata' ? d.hata : (d.yazi || 'Hazırlanıyor');
  const iniyor = d.asama === 'indiriliyor' && d.toplam;
  $('kur-alt').textContent = iniyor ? `${sayi(d.inen / 1e9, 1)} / ${sayi(d.toplam / 1e9, 1)} GB, yalnızca ilk açılışta` : '';
  $('kur-dolu').style.width = iniyor ? `${Math.min(100, 100 * d.inen / d.toplam)}%` : d.asama === 'aciliyor' ? '100%' : '0';
  setTimeout(durumBak, d.asama === 'hata' ? 5000 : 1000);
}
$('kur-tekrar').onclick = () => fetch('/api/tekrar', { method: 'POST' });

/* ---------- gezinme ---------- */
function ekran(ad) {
  document.body.dataset.ekran = ad;
  if (ad === 'sohbet') $('sohbet-git').hidden = $('yeni').hidden = false;
  if (!$('sor').hidden) isaretle(ad === 'sohbet' ? 'sor' : 'ev');
}
function isaretle(bolum) {
  document.querySelectorAll('[data-git]').forEach(b => b.dataset.git === bolum ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current'));
}
function git(bolum) {
  $('sor').hidden = bolum === 'kitaplik';
  $('kitaplik').hidden = bolum !== 'kitaplik';
  if (bolum === 'kitaplik') return isaretle(bolum);
  $('okuyucu').classList.remove('acik');
  ekran(bolum === 'ev' ? 'giris' : 'sohbet');
}
document.querySelectorAll('[data-git]').forEach(b => { b.onclick = () => git(b.dataset.git); });
function sifirla() {
  if (mesgul) return;
  gecmis = [];
  localStorage.removeItem(DEPO);
  $('akis').replaceChildren();
  $('okuyucu').classList.remove('acik');
  kapsamYaz([]);
  okuyucuBos();
  git('ev'); $('sohbet-git').hidden = $('yeni').hidden = true; $('soru').focus();
}
$('yeni').onclick = sifirla;
$('logo').onclick = () => git('ev');

/* ---------- soru ---------- */
const kutu = $('soru');
const dugme = () => { $('gonder').disabled = mesgul || !hazir || kutu.value.trim().length < 2; };
kutu.oninput = () => { kutu.style.height = 'auto'; kutu.style.height = kutu.scrollHeight + 'px'; dugme(); };
kutu.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('form').requestSubmit(); } };
$('form').onsubmit = e => { e.preventDefault(); sor(kutu.value); };

function turAc(soru) {
  const k = { tur: el('article', { className: 'tur' }), baslik: el('h3', { textContent: soru }), govde: el('div') };
  k.tur.append(k.baslik, k.govde);
  $('akis').append(k.tur);
  return k;
}

async function sor(soru) {
  soru = soru.trim();
  if (mesgul || soru.length < 2) return;
  if (kapsam.length && makaleler[kapsam[0]]?.durum !== 'hazir') { kutu.value = soru; kutu.oninput(); haberVer('Makale hâlâ okunuyor, az sonra sorabilirsin.'); return; }
  const secilen = kapsam;
  if (!hazir) { kutu.value = soru; kutu.oninput(); kutu.focus(); return; }
  mesgul = true; dugme();
  kutu.value = ''; kutu.style.height = 'auto';
  ekran('sohbet');
  const k = turAc(soru);
  const bekleyen = el('div', { className: 'bekle' }, el('span', { textContent: 'Başlıyorum' }));
  k.govde.append(bekleyen);
  k.tur.scrollIntoView({ block: 'start', behavior: 'smooth' });
  let metin = '', kart = null, bitti = false;
  const isle = {
    adim: v => {
      const minik = v.sayfalar ? el('div', { className: 'minik' }, ...v.sayfalar.slice(0, 6).map(([m, n], i) => {
        const e = renkVer(el('i'), m);
        e.style.backgroundImage = `url(${resim(m, n, 200)})`;
        e.style.animationDelay = `${i * .08}s, ${i * .2}s`;
        return e;
      })) : null;
      bekleyen.replaceChildren(...[minik, el('span', { textContent: v.yazi })].filter(Boolean));
    },
    parca: v => {
      metin += v.yazi;
      if (!kart) { kart = el('div', { className: 'cevap' }); k.govde.append(kart); }
      kart.textContent = metin.replace(/\s*\[\d*\]?/g, '');
    },
    bastan: v => { metin = ''; kart?.remove(); kart = null; bekleyen.lastChild.textContent = v.yazi; },
    son: v => {
      bitti = true;
      sonucuYaz(k, v, soru);
      sonKaynagiAc(v);
      gecmis.push({ soru, son: v, kapsam: secilen });
      kapsamYaz(secilen);
      gecmis = gecmis.slice(-20);
      localStorage.setItem(DEPO, JSON.stringify(gecmis));
    },
    hata: v => { bitti = true; k.govde.replaceChildren(el('div', { className: 'cevap yok' }, el('b', { textContent: 'Cevap gelmedi' }), v.yazi)); },
  };
  try {
    const y = await fetch('/api/sor', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({
      soru, makaleler: secilen,
      gecmis: gecmis.filter(t => t.son.bulundu && String(t.kapsam ?? '') === String(secilen)).slice(-2).map(t => ({ soru: t.soru, cevap: t.son.cevap })) }) });
    if (!y.ok) throw new Error((await y.json()).detail);
    const oku = y.body.pipeThrough(new TextDecoderStream()).getReader();
    let tampon = '';
    for (;;) {
      const { value, done } = await oku.read();
      if (done) break;
      tampon += value;
      let s;
      while ((s = tampon.indexOf('\n\n')) >= 0) {
        const [tur, veri] = tampon.slice(0, s).split('\ndata: ');
        tampon = tampon.slice(s + 2);
        isle[tur.replace('event: ', '')]?.(JSON.parse(veri));
      }
    }
    if (!bitti) throw new Error('Bağlantı yarıda kesildi. Tekrar sor.');
  } catch (e) {
    isle.hata({ yazi: typeof e.message === 'string' && !/fetch/i.test(e.message) ? e.message : 'Uygulama kapanmış olabilir. Baslat.bat ile yeniden aç.' });
  }
  mesgul = false; dugme();
}

function sonucuYaz(k, v) {
  if (!v.bulundu) {
    k.govde.replaceChildren(el('div', { className: 'cevap yok' }, el('b', { textContent: 'Makalede bulamadım' }),
      `“${v.sorgu}” diye aradım. Soruyu başka kelimelerle sorabilirsin.`));
    return;
  }
  const kart = el('div', { className: 'cevap' });
  const sira = new Map(v.kaynaklar.map((x, i) => [x.no, i]));
  v.cevap.split(/(\[\d+\])/).forEach(p => {
    const m = p.match(/^\[(\d+)\]$/);
    if (!m) { kart.append(p.replace(/ +$/, '')); return; }
    const i = sira.get(+m[1]);
    if (i === undefined) return;
    const x = v.kaynaklar[i];
    const d = renkVer(el('button', { className: 'dip', type: 'button', textContent: `s. ${x.sayfa}`, title: x.cumle }), x.makale);
    d.setAttribute('aria-label', `Kaynak: ${ad(x)}`);
    d.onclick = () => kaynagiAc(v.kaynaklar, i, true);
    kart.append(d);
  });
  if (v.supheli.length)
    kart.append(el('p', { className: 'uyari' }, el('b', { textContent: 'Kontrol et: ' }), `${v.supheli.join(', ')} okuduğum bölümlerde geçmiyor, model yanılmış olabilir.`));
  k.govde.replaceChildren(kart);
}

/* ---------- okuyucu ---------- */
function sonKaynagiAc(v) { if (v.bulundu) kaynagiAc(v.kaynaklar, 0, false); }
function okuyucuBos() {
  acik = { makale: null, sayfa: 1 };
  $('okuyucu').dataset.bos = '1';
  $('ok-dipnotlar').replaceChildren();
  $('ok-sayfa').replaceChildren(el('div', { className: 'ok-bos', textContent: 'Cevap gelince dayandığı sayfa burada açılır.' }));
}
function kaynagiAc(kaynaklar, i, goster) {
  if (!makaleler[kaynaklar[i].makale]) return;
  $('ok-dipnotlar').replaceChildren(...kaynaklar.map((x, j) => {
    const b = renkVer(el('button', { type: 'button', textContent: ad(x), title: x.bolum, onclick: () => kaynagiAc(kaynaklar, j, true) }), x.makale);
    b.setAttribute('aria-pressed', j === i);
    return b;
  }));
  const x = kaynaklar[i];
  sayfaAc(x.makale, x.sayfa, x.kutular, goster, x.bolum);
}
async function sayfaAc(kod, no, kutular = [], goster = true, bolum = null) {
  const m = makaleler[kod];
  if (acik.makale !== kod) $('ok-bolum').replaceChildren(el('option', { value: '', textContent: 'Bölüme git' }), ...m.bolumler.map((b, i) => el('option', { value: i, textContent: b.ad })));
  acik = { makale: kod, sayfa: no };
  delete $('okuyucu').dataset.bos;
  const bi = m.bolumler.findIndex(b => b.ad === bolum);
  $('ok-bolum').value = bi < 0 ? '' : bi;
  if (goster) $('okuyucu').classList.add('acik');
  $('ok-bilgi').textContent = `Sayfa ${no} / ${m.sayfa}`;
  $('ok-geri').disabled = no <= 1; $('ok-ileri').disabled = no >= m.sayfa;
  $('ok-pdf').href = `/api/pdf/${kod}.pdf#page=${no}`;
  const im = el('img', { src: resim(kod, no, 1400), alt: `${m.ad}, sayfa ${no}` });
  const yaprak = el('div', { className: 'yaprak' }, im);
  await im.decode().catch(() => {});
  if (acik.makale !== kod || acik.sayfa !== no) return;
  $('ok-sayfa').replaceChildren(yaprak);
  $('ok-sayfa').scrollTop = 0;
  kutular.forEach(([x0, y0, x1, y1], i) => {
    const c = el('i');
    Object.assign(c.style, { left: `${x0 * 100 - .4}%`, top: `${y0 * 100 - .1}%`, width: `${(x1 - x0) * 100 + .8}%`, height: `${(y1 - y0) * 100 + .2}%`, animationDelay: `${.15 + Math.min(i, 12) * .09}s` });
    yaprak.append(c);
  });
  if (kutular.length) $('ok-sayfa').scrollTo({ top: Math.min(...kutular.map(k => k[1])) * yaprak.offsetHeight - $('ok-sayfa').clientHeight / 4, behavior: 'smooth' });
}
$('ok-geri').onclick = () => sayfaAc(acik.makale, acik.sayfa - 1);
$('ok-ileri').onclick = () => sayfaAc(acik.makale, acik.sayfa + 1);
$('ok-bolum').onchange = e => { const b = makaleler[acik.makale].bolumler[e.target.value]; if (e.target.value !== '') sayfaAc(acik.makale, b.sayfa, [], true, b.ad); };
$('ok-kapat').onclick = () => $('okuyucu').classList.remove('acik');
addEventListener('keydown', e => { if (e.key === 'Escape') $('okuyucu').classList.remove('acik'); });

if (innerWidth < 900) kutu.placeholder = 'Makaleye sor';
okuyucuBos();
basla();
