// ─────────────────────────────────────────────────────────────────────────────
// Workflow mantığı testleri — Docker ve n8n GEREKMEZ.
//
// Çalıştırmak için (Node.js kurulu olmalı):
//     node testler/kod-testleri.js
//
// Ne yapar: workflow JSON dosyalarındaki Code düğümlerinin JavaScript'ini
// okur ve n8n'in çalışma ortamının küçük bir taklidinde ($, $input, $env)
// çalıştırır. Böylece "dosya bozuksa duruyor mu", "Ollama kapalıyken veri
// kayboluyor mu", "aynı haber iki kez gönderiliyor mu" gibi sorular n8n'i
// hiç başlatmadan yanıtlanabilir.
//
// Ne YAPMAZ: gerçek HTTP istekleri, gerçek dosya okuma/yazma, n8n'in kendi
// düğüm davranışları (IMAP, Telegram, zamanlayıcı) test edilmez. Bunlar için
// workflow'u panelde elle çalıştırmak gerekir.
//
// Bir workflow'un Code düğümünü değiştirirseniz bu testleri çalıştırın.
// ─────────────────────────────────────────────────────────────────────────────

// n8n Code düğümü ortamının küçük bir taklidi: $(), $input, $env.
const fs = require('fs');

function calistir(kod, { dugumler = {}, girdi = [], env = {}, ikili = undefined } = {}) {
  const it = (a) => a.map((j) => ({ json: j, binary: undefined }));
  const $ = (ad) => {
    if (!(ad in dugumler)) throw new Error('Düğüm çalışmadı: ' + ad);
    const arr = it(dugumler[ad]);
    return { first: () => arr[0], all: () => arr, item: arr[0] };
  };
  const arr = it(girdi);
  if (ikili && arr[0]) arr[0].binary = ikili; // gelen dosya (yalnızca ilk öğede)
  const $input = { first: () => arr[0], all: () => arr, last: () => arr[arr.length - 1] };
  const f = new Function('$', '$input', '$env', '"use strict";' + kod);
  return f($, $input, env);
}

const wf = (n) => JSON.parse(fs.readFileSync('workflows/' + n, 'utf8'));
const kodu = (d, ad) => d.nodes.find((x) => x.name === ad).parameters.jsCode;
let basari = 0, hata = 0;
const dene = (ad, fn) => {
  try { fn(); console.log('  ✓', ad); basari++; }
  catch (e) { console.log('  ✗', ad, '→', e.message); hata++; }
};
const esit = (a, b, m) => { if (a !== b) throw new Error((m||'') + ' beklenen ' + JSON.stringify(b) + ', gelen ' + JSON.stringify(a)); };
// Saati sabitler: argümansız new Date() ve Date.now() verilen anı döndürür.
// Ay sonu, artık yıl gibi takvime bağlı kuralları her gün aynı sonuçla denemek için.
const sabitZaman = (iso, fn) => {
  const Gercek = Date;
  const an = new Gercek(iso).getTime();
  class Sahte extends Gercek {
    constructor(...a) { if (a.length === 0) super(an); else super(...a); }
    static now() { return an; }
  }
  global.Date = Sahte;
  try { return fn(); } finally { global.Date = Gercek; }
};

// ═══ 10 — Brifingi Hazırla ═══
console.log('10 — Günaydın brifingi');
{
  const kod = kodu(wf('10-gunaydin-brifingi.json'), 'Brifingi Hazırla');
  // Dün öğlen: testin günün hangi saatinde çalıştığından bağımsız olarak "dün".
  const dunD = new Date(); dunD.setDate(dunD.getDate() - 1); dunD.setHours(12, 0, 0, 0);
  const dun = dunD.toISOString();
  const bugunSaat = new Date(); bugunSaat.setHours(23, 0, 0, 0);
  const temel = {
    'Görevleri Oku (Brifing)': [{}], 'Notları Oku (Brifing)': [{}], 'Harcamaları Oku (Brifing)': [{}],
    'Görevleri Çıkar (Brifing)': [{ data: { gorevler: [{ id: 1, baslik: 'Süt al', durum: 'acik' }, { id: 2, baslik: 'Bitti', durum: 'tamam' }] } }],
    'Notları Çıkar (Brifing)': [{ data: { notlar: [{ id: 1, metin: 'Doktoru ara', hatirlat: bugunSaat.toISOString(), durum: 'acik' }] } }],
    'Harcamaları Çıkar (Brifing)': [{ data: { harcamalar: [{ tarih: dun, tutar: 250, kimden: 'Market' }] } }],
    'Hava Durumunu Al': [{ daily: { weather_code: [61], temperature_2m_max: [22.4], temperature_2m_min: [14.1], precipitation_probability_max: [80] } }],
    'Kurları Al (TCMB)': [{ data: '<Tarih_Date><Currency CurrencyCode="USD"><ForexSelling>34.1234</ForexSelling></Currency><Currency CurrencyCode="EUR"><ForexSelling>37.5000</ForexSelling></Currency></Tarih_Date>' }],
  };
  dene('tam veri: hava, kur, görev, hatırlatma, harcama', () => {
    const r = calistir(kod, { dugumler: temel, girdi: [{}], env: { HAVA_SEHIR: 'İzmir' } })[0].json;
    const t = r.text;
    if (!t.includes('🌧 İzmir: Hafif yağmur, 14° / 22°')) throw new Error('hava satırı: ' + t.split('\n')[2]);
    if (!t.includes('☔ yağış %80')) throw new Error('yağış yok');
    if (!t.includes('$ 34.12') || !t.includes('€ 37.50')) throw new Error('kur yok');
    if (!t.includes('#1 Süt al') || t.includes('#2 Bitti')) throw new Error('görev süzme hatalı');
    if (!t.includes('Doktoru ara')) throw new Error('hatırlatma yok');
    if (!t.includes('💸 Dün: 250 TL')) throw new Error('dünkü harcama: ' + t);
    esit(r.gonderilecek, true);
  });
  dene('hava ve kur alınamadı → brifing yine gider', () => {
    const d = { ...temel, 'Hava Durumunu Al': [{ error: { message: 'ETIMEDOUT' } }], 'Kurları Al (TCMB)': [{ error: { message: 'ETIMEDOUT' } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{}] })[0].json;
    if (!r.text.includes('Hava durumu alınamadı')) throw new Error('hava hatası bildirilmiyor');
    if (r.text.includes('💱')) throw new Error('kur satırı olmamalı');
    if (!r.text.includes('#1 Süt al')) throw new Error('görevler kaybolmuş');
  });
  dene('dosyalar hiç yok → boş listelerle çalışır', () => {
    const yok = { message: 'ENOENT: no such file or directory' };
    const d = { ...temel,
      'Görevleri Oku (Brifing)': [{ error: yok }], 'Görevleri Çıkar (Brifing)': [{ error: yok }],
      'Notları Oku (Brifing)': [{ error: yok }], 'Notları Çıkar (Brifing)': [{ error: yok }],
      'Harcamaları Oku (Brifing)': [{ error: yok }], 'Harcamaları Çıkar (Brifing)': [{ error: yok }] };
    const r = calistir(kod, { dugumler: d, girdi: [{}] })[0].json;
    if (!r.text.includes('Açık görev yok')) throw new Error('boş liste işlenmedi');
  });
  dene('gorevler.json BOZUK → durur (üzerine yazmaz)', () => {
    const d = { ...temel, 'Görevleri Çıkar (Brifing)': [{ error: { message: 'Unexpected token } in JSON' } }] };
    let attı = false;
    try { calistir(kod, { dugumler: d, girdi: [{}] }); } catch (e) { attı = /gorevler\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
}

// ═══ 14 — Yeni Haberleri Bul ═══
console.log('14 — RSS haber özeti');
{
  const kod = kodu(wf('14-rss-haber-ozeti.json'), 'Yeni Haberleri Bul');
  const rss = (basliklar) => '<rss><channel>' + basliklar.map((b, i) =>
    `<item><title><![CDATA[${b}]]></title><link>https://ornek.com/${i}</link><description>Açıklama ${i}</description></item>`).join('') + '</channel></rss>';
  const atom = '<feed><entry><title>Atom haberi</title><link href="https://atom.com/1"/><summary>özet</summary></entry></feed>';
  const kaynak = { 'Kaynakları Listele': [{ ad: 'A', url: 'https://a' }, { ad: 'B', url: 'https://b' }], 'Kaynakları Oku': [{}], 'Kaynakları Çıkar': [{}], 'Durumu Oku': [{}] };

  dene('ilk çalışma sessiz (arşiv gönderilmez)', () => {
    const d = { ...kaynak, 'Durumu Çıkar': [{ data: { gorulen: [] } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{ data: rss(['H1', 'H2']) }, { data: atom }] })[0].json;
    esit(r.gonderilecek, false, 'ilk turda bildirim'); esit(r.yazilsin, true);
    esit(r.gorulen.length, 3, 'işaretlenen');
  });
  dene('ikinci turda yalnızca yeni haber gelir', () => {
    const d = { ...kaynak, 'Durumu Çıkar': [{ data: { gorulen: ['https://ornek.com/0'] } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{ data: rss(['H1', 'H2']) }, { data: atom }] })[0].json;
    esit(r.gonderilecek, true);
    esit(r.yeniler.length, 2, 'yeni sayısı');
    if (r.text.includes('H1')) throw new Error('görülen haber tekrar gönderildi');
    if (!r.text.includes('H2') || !r.text.includes('Atom haberi')) throw new Error('yeni haberler eksik');
  });
  dene('bir kaynak hata verirse diğeri işlenir, hatalı kaynak "görüldü" sayılmaz', () => {
    const d = { ...kaynak, 'Durumu Çıkar': [{ data: { gorulen: ['x'] } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{ error: { message: '403 Forbidden' } }, { data: atom }] })[0].json;
    if (!r.text.includes('⚠️ A: 403')) throw new Error('hata bildirilmedi');
    if (!r.text.includes('Atom haberi')) throw new Error('sağlam kaynak işlenmedi');
    esit(r.yazilsin, true);
  });
  const listeKod = kodu(wf('14-rss-haber-ozeti.json'), 'Kaynakları Listele');
  dene('rss-durum.json bozuk → hiç taramaya başlamaz', () => {
    const d = { 'Kaynakları Oku': [{}], 'Kaynakları Çıkar': [{ data: { kaynaklar: [{ ad: 'A', url: 'https://a' }] } }],
                'Durumu Oku': [{}], 'Durumu Çıkar': [{ error: { message: 'Unexpected end of JSON input' } }] };
    let attı = false;
    try { calistir(listeKod, { dugumler: d, girdi: [{}] }); } catch (e) { attı = /rss-durum\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk durumda durmadı');
  });
  dene('kaynak listesi boşsa anlaşılır hata verir', () => {
    const d = { 'Kaynakları Oku': [{}], 'Kaynakları Çıkar': [{ data: { kaynaklar: [] } }],
                'Durumu Oku': [{}], 'Durumu Çıkar': [{ data: { gorulen: [] } }] };
    let attı = false;
    try { calistir(listeKod, { dugumler: d, girdi: [{}] }); } catch (e) { attı = /geçerli kaynak yok/.test(e.message); }
    if (!attı) throw new Error('boş listede uyarmadı');
  });
  dene('dosya hiç yoksa (ENOENT) koruma devreye girmez', () => {
    const yok = { message: 'ENOENT: no such file' };
    const d = { 'Kaynakları Oku': [{}], 'Kaynakları Çıkar': [{ data: { kaynaklar: [{ ad: 'A', url: 'https://a' }] } }],
                'Durumu Oku': [{ error: yok }], 'Durumu Çıkar': [{ error: yok }] };
    const r = calistir(listeKod, { dugumler: d, girdi: [{}] });
    esit(r.length, 1, 'kaynak sayısı');
  });
}

// ═══ 16 — Değişenleri Bul ═══
console.log('16 — Sayfa değişiklik takibi');
{
  const kod = kodu(wf('16-sayfa-degisiklik-takibi.json'), 'Değişenleri Bul');
  const sayfa = (ek) => ({ 'Sayfaları Aç': [{ ad: 'Duyurular', url: 'https://o.com', secici: 'body', ...ek }],
                           'Sayfaları Oku': [{}], 'Sayfaları Çıkar': [{}], 'Sayfayı İndir': [{ data: '<html>' }] });
  dene('ilk kontrol sessiz, parmak izi kaydedilir', () => {
    const r = calistir(kod, { dugumler: sayfa({}), girdi: [{ icerik: 'İlk içerik' }] })[0].json;
    esit(r.gonderilecek, false); esit(r.yazilsin, true);
    if (!r.sayfalar[0].sonIz) throw new Error('parmak izi yazılmadı');
  });
  dene('içerik aynıysa bildirim yok', () => {
    const ilk = calistir(kod, { dugumler: sayfa({}), girdi: [{ icerik: 'Aynı içerik' }] })[0].json.sayfalar[0];
    const r = calistir(kod, { dugumler: sayfa({ sonIz: ilk.sonIz }), girdi: [{ icerik: 'Aynı içerik' }] })[0].json;
    esit(r.gonderilecek, false, 'aynı içerikte bildirim gitti');
  });
  dene('içerik değişince bildirim gider', () => {
    const ilk = calistir(kod, { dugumler: sayfa({}), girdi: [{ icerik: 'Eski duyuru' }] })[0].json.sayfalar[0];
    const r = calistir(kod, { dugumler: sayfa({ sonIz: ilk.sonIz }), girdi: [{ icerik: 'Yeni duyuru geldi' }] })[0].json;
    esit(r.gonderilecek, true, 'değişiklik yakalanmadı');
    if (!r.text.includes('Yeni duyuru geldi')) throw new Error('özet yok');
  });
  dene('sayfa indirilemezse eski parmak izi korunur', () => {
    const d = sayfa({ sonIz: 'abc:10' });
    d['Sayfayı İndir'] = [{ error: { message: '403 Forbidden' } }];
    const r = calistir(kod, { dugumler: d, girdi: [{ error: { message: 'veri yok' } }] })[0].json;
    esit(r.gonderilecek, false);
    esit(r.sayfalar[0].sonIz, 'abc:10', 'parmak izi kaybolmuş');
    if (!r.sayfalar[0].sonHata.includes('403')) throw new Error('hata kaydedilmedi');
  });
  dene('seçici boş dönerse uyarı, iz korunur', () => {
    const r = calistir(kod, { dugumler: sayfa({ sonIz: 'abc:10' }), girdi: [{ icerik: '' }] })[0].json;
    esit(r.sayfalar[0].sonIz, 'abc:10');
    if (!r.sayfalar[0].sonHata.includes('hiçbir metin')) throw new Error('uyarı yok');
  });
}

// ═══ 05 — /ai ve /oku komutları ═══
console.log('05 — Telegram bot komutları');
{
  const kod = kodu(wf('05-telegram-botu.json'), 'Komutları İşle');
  const bot = (metin) => {
    const bos = [{}];
    const d = {
      'Yeni Mesajları Getir': [{ ok: true, result: [{ update_id: 7, message: { chat: { id: 42 }, text: metin } }] }],
      'Görev Dosyasını Oku (Bot)': bos, 'Görevleri Çıkar (Bot)': [{ data: { gorevler: [] } }],
      'Harcamaları Oku (Bot)': bos, 'Harcamaları Çıkar (Bot)': [{ data: { harcamalar: [] } }],
      'Notları Oku (Bot)': bos, 'Notları Çıkar (Bot)': [{ data: { notlar: [] } }],
      'Fiyat Listesini Oku (Bot)': bos, 'Fiyatları Çıkar (Bot)': [{ data: { urunler: [] } }],
      'Offset Dosyasını Oku': bos, 'Offseti Çıkar': [{ data: { offset: 0 } }],
      'Otopilot Komutlarını Oku (Bot)': bos, 'Otopilot Komutlarını Çıkar (Bot)': bos,
      'Otopilot Durumunu Oku (Bot)': bos, 'Otopilot Durumunu Çıkar (Bot)': bos,
    };
    return calistir(kod, { dugumler: d, girdi: [{ data: { gorevler: [] } }], env: {} })[0].json;
  };
  dene('/ai → workflow 12 isteği kuyruğa girer, kullanıcıya bilgi verilir', () => {
    const r = bot('/ai merhaba dünya');
    esit(r.aiIstekleri.length, 1); esit(r.aiIstekleri[0].soru, 'merhaba dünya');
    esit(r.aiIstekleri[0].chat_id, 42); esit(r.yanitlar[0].text, '🤔 Düşünüyorum…');
    esit(r.gorevYazilsin, false, 'yanlışlıkla görev eklendi');
  });
  dene('/ai argümansız → kullanım bilgisi, istek yok', () => {
    const r = bot('/ai');
    esit(r.aiIstekleri.length, 0);
    if (!r.yanitlar[0].text.includes('Kullanım: /ai')) throw new Error('kullanım yok');
  });
  dene('/aisifirla → istek gider, çift mesaj gönderilmez', () => {
    const r = bot('/aisifirla');
    esit(r.aiIstekleri.length, 1); esit(r.aiIstekleri[0].komut, 'sifirla');
    esit(r.yanitlar.length, 0, 'çift onay mesajı');
  });
  dene('/oku <url> → workflow 13 isteği', () => {
    const r = bot('/oku https://ornek.com/yazi');
    esit(r.okumaIstekleri.length, 1); esit(r.okumaIstekleri[0].url, 'https://ornek.com/yazi');
    esit(r.gorevYazilsin, false);
  });
  dene('/oku adressiz → kullanım bilgisi', () => {
    const r = bot('/oku selam');
    esit(r.okumaIstekleri.length, 0);
    if (!r.yanitlar[0].text.includes('Kullanım: /oku')) throw new Error('kullanım yok');
  });
  dene('düz metin hâlâ görev ekliyor (mevcut davranış bozulmadı)', () => {
    const r = bot('markete git');
    esit(r.gorevYazilsin, true); esit(r.gorevler.length, 1);
    esit(r.aiIstekleri.length, 0); esit(r.okumaIstekleri.length, 0);
  });
  dene('/yardim yeni komutları listeliyor', () => {
    const r = bot('/yardim');
    const t = r.yanitlar[0].text;
    if (!t.includes('/ai ') || !t.includes('/oku ')) throw new Error('yardımda yeni komutlar yok');
  });

  // ── Geliştirici komutları (workflow 17–21) ──
  dene('/servis ve /pr ilgili workflow\'a iletilir, bot susar', () => {
    const s = bot('/servis');
    esit(s.servisIstekleri.length, 1); esit(s.servisIstekleri[0].chat_id, 42);
    esit(s.yanitlar.length, 0, 'çift mesaj'); esit(s.gorevYazilsin, false);
    const p = bot('/pr');
    esit(p.githubIstekleri.length, 1); esit(p.yanitlar.length, 0);
  });
  dene('/kod arama, /kodgetir ve /kodkaydet workflow 19\'a gider', () => {
    const ara = bot('/kod docker');
    esit(ara.kodIstekleri.length, 1); esit(ara.kodIstekleri[0].komut, 'ara');
    esit(ara.kodIstekleri[0].metin, 'docker');
    esit(bot('/kod').kodIstekleri[0].komut, 'liste');
    esit(bot('/kodgetir 3').kodIstekleri[0].komut, 'getir');
    esit(bot('/kodsil 3').kodIstekleri[0].komut, 'sil');
  });
  dene('/kodkaydet çok satırlı mesajı bozulmadan iletir', () => {
    const r = bot('/kodkaydet Docker temizlik #docker\ndocker system prune -af');
    esit(r.kodIstekleri.length, 1); esit(r.kodIstekleri[0].komut, 'kaydet');
    esit(r.kodIstekleri[0].metin, 'Docker temizlik #docker\ndocker system prune -af');
  });
  dene('/kodgetir numarasız → kullanım bilgisi, istek yok', () => {
    const r = bot('/kodgetir');
    esit(r.kodIstekleri.length, 0);
    if (!r.yanitlar[0].text.includes('Kullanım: /kodgetir')) throw new Error('kullanım yok');
  });
  dene('/arac işlem ve veriyi workflow 20\'ye iletir', () => {
    const r = bot('/arac cron 0 */4 * * *');
    esit(r.aracIstekleri.length, 1); esit(r.aracIstekleri[0].metin, 'cron 0 */4 * * *');
    esit(bot('/arac').aracIstekleri[0].metin, '', 'argümansız çağrı da iletilmeli (yardım için)');
  });
  dene('/istekler, /istek 3 ve /istektemizle workflow 21\'e gider', () => {
    esit(bot('/istekler').istekIstekleri[0].komut, 'liste');
    const d = bot('/istek 3').istekIstekleri[0];
    esit(d.komut, 'detay'); esit(d.id, 3);
    esit(bot('/istektemizle').istekIstekleri[0].komut, 'temizle');
    const yanlis = bot('/istek');
    esit(yanlis.istekIstekleri.length, 0);
    if (!yanlis.yanitlar[0].text.includes('Kullanım: /istek')) throw new Error('kullanım yok');
  });
  dene('geliştirici komutları görev listesine dokunmaz', () => {
    for (const k of ['/servis', '/pr', '/kod x', '/arac uuid', '/istekler']) {
      const r = bot(k);
      esit(r.gorevYazilsin, false, k + ' görev ekledi');
      esit(r.notYazilsin, false, k + ' not ekledi');
    }
  });
  dene('/yardim geliştirici komutlarını da listeliyor', () => {
    const t = bot('/yardim').yanitlar[0].text;
    for (const k of ['/servis', '/pr ', '/kod ', '/arac ', '/istekler']) {
      if (!t.includes(k)) throw new Error('yardımda eksik: ' + k);
    }
  });

  // ── Kişisel takip komutları (workflow 22–26) ──
  dene('/aliskanlik ve /yaptim workflow 22\'ye iletilir', () => {
    const l = bot('/aliskanlik ekle Su iç');
    esit(l.aliskanlikIstekleri.length, 1); esit(l.aliskanlikIstekleri[0].metin, 'ekle Su iç');
    esit(l.yanitlar.length, 0, 'çift mesaj'); esit(l.gorevYazilsin, false);
    esit(bot('/aliskanlik').aliskanlikIstekleri[0].metin, '');
    esit(bot('/yaptim 2 dün').aliskanlikIstekleri[0].metin, 'yaptim 2 dün');
    const y = bot('/yaptim');
    esit(y.aliskanlikIstekleri.length, 0);
    if (!y.yanitlar[0].text.includes('Kullanım: /yaptim')) throw new Error('kullanım yok');
  });
  dene('/butce workflow 23\'e iletilir', () => {
    const r = bot('/butce limit Market 6000');
    esit(r.butceIstekleri.length, 1); esit(r.butceIstekleri[0].metin, 'limit Market 6000');
    esit(r.yanitlar.length, 0); esit(r.harcamaYazilsin, false);
    esit(bot('/bütçe').butceIstekleri[0].metin, '');
  });
  dene('/abonelik workflow 24\'e iletilir', () => {
    const r = bot('/abonelik ekle Netflix 229,99 15');
    esit(r.abonelikIstekleri.length, 1); esit(r.abonelikIstekleri[0].metin, 'ekle Netflix 229,99 15');
    esit(r.yanitlar.length, 0); esit(r.gorevYazilsin, false);
    esit(bot('/odemeler').abonelikIstekleri.length, 1);
  });
  dene('/tarih ve /tarihler workflow 25\'e iletilir', () => {
    const r = bot('/tarih ekle 14.03.1964 Annemin doğum günü');
    esit(r.tarihIstekleri.length, 1); esit(r.tarihIstekleri[0].metin, 'ekle 14.03.1964 Annemin doğum günü');
    esit(r.yanitlar.length, 0); esit(r.gorevYazilsin, false);
    esit(bot('/tarihler').tarihIstekleri[0].metin, '');
  });
  dene('/hafta workflow 26\'ya iletilir', () => {
    const r = bot('/hafta');
    esit(r.raporIstekleri.length, 1); esit(r.raporIstekleri[0].chat_id, 42);
    esit(r.yanitlar.length, 0); esit(r.gorevYazilsin, false);
  });
  dene('kişisel takip komutları görev/not/harcama dosyalarına dokunmaz; /yardim hepsini listeler', () => {
    for (const k of ['/aliskanlik', '/yaptim 1', '/butce', '/abonelik', '/tarihler', '/hafta']) {
      const r = bot(k);
      esit(r.gorevYazilsin, false, k); esit(r.notYazilsin, false, k); esit(r.harcamaYazilsin, false, k);
    }
    const t = bot('/yardim').yanitlar[0].text;
    for (const k of ['/aliskanlik', '/yaptim', '/butce', '/abonelik', '/tarihler', '/hafta']) {
      if (!t.includes(k)) throw new Error('yardımda eksik: ' + k);
    }
    if (t.length > 3900) throw new Error('yardım metni Telegram sınırını aşıyor: ' + t.length);
  });
}

// ═══ 17 — Servis nöbetçisi ═══
console.log('17 — Servis nöbetçisi');
{
  const d17 = wf('17-servis-nobetcisi.json');
  const listele = kodu(d17, 'Servisleri Listele');
  const degerlendir = kodu(d17, 'Sonuçları Değerlendir');
  const ozet = kodu(d17, 'Durum Özetini Hazırla');

  const servis = (ek) => ({
    ad: 'API', url: 'https://api.ornek.com/health', yontem: 'GET', beklenenKod: 200,
    icerir: '', zamanAsimi: 15000, esik: 2, sonDurum: 'ayakta', sonKod: 200, sonHata: null,
    sonKontrol: null, ardArda: 0, ilkHata: null, uyarildi: false, ...ek,
  });
  const yokla = (servisler, sonuclar) =>
    calistir(degerlendir, { dugumler: { 'Servisleri Listele': servisler }, girdi: sonuclar })[0].json;

  dene('liste okunur, eksik alanlara varsayılan verilir', () => {
    const d = { 'Servisleri Oku': [{}], 'Servisleri Çıkar': [{ data: { servisler: [{ url: 'https://a.com' }] } }] };
    const r = calistir(listele, { dugumler: d, girdi: [{ data: { servisler: [{ url: 'https://a.com' }] } }] });
    esit(r.length, 1); esit(r[0].json.esik, 2); esit(r[0].json.beklenenKod, 200); esit(r[0].json.ad, 'https://a.com');
  });
  dene('servisler.json bozuk → hiç yoklamaya başlamaz', () => {
    const d = { 'Servisleri Oku': [{}], 'Servisleri Çıkar': [{ error: { message: 'Unexpected token }' } }] };
    let attı = false;
    try { calistir(listele, { dugumler: d, girdi: [{}] }); } catch (e) { attı = /servisler\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  dene('dosya yoksa kurulum komutunu söyler', () => {
    const yok = { message: 'ENOENT: no such file or directory' };
    const d = { 'Servisleri Oku': [{ error: yok }], 'Servisleri Çıkar': [{ error: yok }] };
    let mesaj = '';
    try { calistir(listele, { dugumler: d, girdi: [{ error: yok }] }); } catch (e) { mesaj = e.message; }
    if (!mesaj.includes('servisler.ornek.json')) throw new Error('kurulum ipucu yok: ' + mesaj);
  });
  dene('ayakta servis sessiz kalır ama durumu yazılır', () => {
    const r = yokla([servis()], [{ statusCode: 200, body: 'ok' }]);
    esit(r.gonderilecek, false); esit(r.yazilsin, true);
    esit(r.servisler[0].sonDurum, 'ayakta'); esit(r.ayakta, 1);
  });
  dene('tek seferlik hata eşiğin altında: uyarı yok, sayaç artar', () => {
    const r = yokla([servis()], [{ error: { message: 'connect ECONNREFUSED 10.0.0.1:443' } }]);
    esit(r.gonderilecek, false, 'tek hatada uyarı gitti');
    esit(r.servisler[0].ardArda, 1); esit(r.servisler[0].uyarildi, false);
    if (!r.servisler[0].ilkHata) throw new Error('ilk hata zamanı yazılmadı');
  });
  dene('eşiğe ulaşınca bir kez uyarı gider', () => {
    const onceki = servis({ ardArda: 1, sonDurum: 'kapali', ilkHata: new Date(Date.now() - 300000).toISOString() });
    const r = yokla([onceki], [{ error: { message: 'connect ECONNREFUSED 10.0.0.1:443' } }]);
    esit(r.gonderilecek, true); esit(r.dusen, 1);
    if (!r.text.includes('KAPALI')) throw new Error('uyarı metni yok: ' + r.text);
    if (!r.text.includes('bağlantı reddedildi')) throw new Error('hata açıklaması yok: ' + r.text);
    esit(r.servisler[0].uyarildi, true);
  });
  dene('kapalı servis her turda tekrar uyarı göndermez', () => {
    const r = yokla([servis({ ardArda: 7, uyarildi: true, sonDurum: 'kapali' })], [{ error: { message: 'ETIMEDOUT' } }]);
    esit(r.gonderilecek, false, 'ikinci kez uyardı');
    esit(r.servisler[0].ardArda, 8);
  });
  dene('düzelince ne kadar kapalı kaldığını söyler', () => {
    const onceki = servis({ uyarildi: true, ardArda: 4, sonDurum: 'kapali', ilkHata: new Date(Date.now() - 1800000).toISOString() });
    const r = yokla([onceki], [{ statusCode: 200, body: 'ok' }]);
    esit(r.gonderilecek, true); esit(r.duzelen, 1);
    if (!r.text.includes('yeniden ayakta')) throw new Error('düzelme mesajı yok');
    if (!r.text.includes('30 dk')) throw new Error('süre yok: ' + r.text);
    esit(r.servisler[0].uyarildi, false); esit(r.servisler[0].ardArda, 0);
  });
  dene('beklenmeyen HTTP kodu arıza sayılır', () => {
    const r = yokla([servis({ esik: 1 })], [{ statusCode: 502, body: 'Bad Gateway' }]);
    esit(r.gonderilecek, true);
    if (!r.text.includes('HTTP 502')) throw new Error('kod bildirilmedi: ' + r.text);
  });
  dene('beklenen metin yanıtta yoksa arıza sayılır', () => {
    const r = yokla([servis({ esik: 1, icerir: 'ok' })], [{ statusCode: 200, body: 'bakımdayız' }]);
    esit(r.gonderilecek, true);
    if (!r.text.includes('metni yanıtta yok')) throw new Error('içerik denetimi çalışmadı: ' + r.text);
  });
  dene('/servis komutu son durumu özetler', () => {
    const dosya = { data: { servisler: [
      { ad: 'API', sonDurum: 'kapali', sonHata: 'HTTP 502 döndü', ardArda: 2, sonKontrol: new Date().toISOString() },
      { ad: 'Site', sonDurum: 'ayakta', sonKod: 200, sonKontrol: new Date().toISOString() },
    ] } };
    const d = { "Workflow 05'ten Çağrı (Servis)": [{ chat_id: '42' }], 'Servisleri Oku (Durum)': [{}], 'Servisleri Çıkar (Durum)': [dosya] };
    const r = calistir(ozet, { dugumler: d, girdi: [dosya] })[0].json;
    esit(r.chat_id, '42');
    if (!r.text.includes('🔴 API') || !r.text.includes('✅ Site')) throw new Error('özet hatalı: ' + r.text);
  });
  dene('chat_id yoksa mesaj gönderilmez', () => {
    const d = { "Workflow 05'ten Çağrı (Servis)": [{}], 'Servisleri Oku (Durum)': [{}], 'Servisleri Çıkar (Durum)': [{ data: { servisler: [] } }] };
    esit(calistir(ozet, { dugumler: d, girdi: [{}] }).length, 0);
  });
}

// ═══ 18 — GitHub nöbetçisi ═══
console.log('18 — GitHub nöbetçisi');
{
  const d18 = wf('18-github-nobetcisi.json');
  const sorgular = kodu(d18, 'Sorguları Hazırla');
  const yenileri = kodu(d18, 'Yenileri Bul');
  const rapor = kodu(d18, 'Rapor Hazırla (GitHub)');

  const durumDosya = (durum) => ({ data: durum });
  const hazirla = (env, durum = { gorulen: [], sonCalisma: null }, elle = false) => {
    const d = { 'Durumu Oku (GitHub)': [{}], 'Durumu Çıkar (GitHub)': [durumDosya(durum)] };
    if (elle) d['Elle Test Et (GitHub)'] = [{}];
    return calistir(sorgular, { dugumler: d, girdi: [durumDosya(durum)], env });
  };
  const pr = (no, baslik, ek) => ({
    number: no, title: baslik, html_url: 'https://github.com/a/b/pull/' + no,
    repository_url: 'https://api.github.com/repos/a/b', user: { login: 'biri' },
    updated_at: '2026-09-01T00:00:00Z', ...ek,
  });
  const tara = (sonuclar, durum) => {
    const q = hazirla({ GITHUB_TOKEN: 't' }, durum).map((x) => x.json);
    const d = { 'Sorguları Hazırla': q, 'Durumu Çıkar (GitHub)': [durumDosya(durum)] };
    return calistir(yenileri, { dugumler: d, girdi: sonuclar })[0].json;
  };
  const bos = { total_count: 0, items: [] };

  dene('token yoksa zamanlanmış tur sessizce hiçbir şey yapmaz', () => {
    esit(hazirla({}).length, 0);
  });
  dene('token yoksa elle çalıştırmada anlaşılır hata verir', () => {
    let mesaj = '';
    try { hazirla({}, { gorulen: [], sonCalisma: null }, true); } catch (e) { mesaj = e.message; }
    if (!/GITHUB_TOKEN/.test(mesaj)) throw new Error('uyarı yok: ' + mesaj);
  });
  dene('5 sorgu hazırlanır; kullanıcı adı ayarlanabilir', () => {
    const r = hazirla({ GITHUB_TOKEN: 't', GITHUB_KULLANICI: 'yokbi' });
    esit(r.length, 5);
    if (!r[0].json.url.includes('review-requested%3Ayokbi')) throw new Error('kullanıcı adı geçmedi: ' + r[0].json.url);
    if (!r.every((x) => x.json.url.startsWith('https://api.github.com/search/issues?'))) throw new Error('adres hatalı');
  });
  dene('github-durum.json bozuk → taramaya başlamaz', () => {
    const d = { 'Durumu Oku (GitHub)': [{}], 'Durumu Çıkar (GitHub)': [{ error: { message: 'Unexpected end of JSON input' } }] };
    let attı = false;
    try { calistir(sorgular, { dugumler: d, girdi: [{}], env: { GITHUB_TOKEN: 't' } }); }
    catch (e) { attı = /github-durum\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  dene('ilk tarama sessizdir (eski kayıtlar bildirilmez)', () => {
    const r = tara([{ total_count: 1, items: [pr(1, 'Eski PR')] }, bos, bos, bos, bos], { gorulen: [], sonCalisma: null });
    esit(r.gonderilecek, false, 'ilk turda bildirim gitti');
    esit(r.gorulen.length, 1); esit(r.yazilsin, true);
  });
  dene('ikinci turda yalnızca yeni kayıt bildirilir', () => {
    const durum = { gorulen: ['inceleme|https://github.com/a/b/pull/1'], sonCalisma: '2026-09-01T00:00:00Z' };
    const r = tara([{ total_count: 2, items: [pr(1, 'Eski PR'), pr(2, 'Yeni PR')] }, bos, bos, bos, bos], durum);
    esit(r.gonderilecek, true); esit(r.yeniSayisi, 1);
    if (r.text.includes('Eski PR')) throw new Error('görülen kayıt tekrar bildirildi');
    if (!r.text.includes('Yeni PR')) throw new Error('yeni kayıt yok: ' + r.text);
  });
  dene('taslak PR CI kategorisinde bildirilmez', () => {
    const durum = { gorulen: [], sonCalisma: '2026-09-01T00:00:00Z' };
    const r = tara([bos, { total_count: 1, items: [pr(9, 'Yarım iş', { draft: true })] }, bos, bos, bos], durum);
    esit(r.gonderilecek, false, 'taslak bildirildi');
    esit(r.gorulen.length, 1, 'taslak yine de işaretlenmeli');
  });
  dene('geçersiz token bir kez uyarır, sonra susar', () => {
    const durum = { gorulen: [], sonCalisma: '2026-09-01T00:00:00Z' };
    const hata = [{ error: { message: '401 - {"message":"Bad credentials"}' } }, bos, bos, bos, bos];
    const ilk = tara(hata, durum);
    esit(ilk.gonderilecek, true);
    if (!ilk.text.includes('GITHUB_TOKEN geçersiz')) throw new Error('uyarı metni yok: ' + ilk.text);
    const ikinci = tara(hata, { gorulen: ilk.gorulen, sonCalisma: '2026-09-02T00:00:00Z' });
    esit(ikinci.gonderilecek, false, 'aynı uyarı tekrar gitti');
  });
  dene('sorgu hata verirse o kategorinin işaretleri KORUNUR', () => {
    const anahtar = 'inceleme|https://github.com/a/b/pull/1';
    const durum = { gorulen: [anahtar], sonCalisma: '2026-09-01T00:00:00Z' };
    const r = tara([{ error: { message: 'API rate limit exceeded' } }, bos, bos, bos, bos], durum);
    if (!r.gorulen.includes(anahtar)) throw new Error('işaret kayboldu → sorun geçince tekrar bildirilirdi');
  });
  dene('/pr raporu son taramayı özetler', () => {
    const durum = { gorulen: [], sonCalisma: new Date().toISOString(), ozet: {
      inceleme: { ad: 'İncelemeni bekleyen PR', ikon: '🔍', kayitlar: [{ repo: 'a/b', no: 5, baslik: 'Şunu düzelt', url: 'u' }] },
    } };
    const d = { "Workflow 05'ten Çağrı (GitHub)": [{ chat_id: '42' }], 'Durumu Oku (Rapor)': [{}], 'Durumu Çıkar (Rapor)': [durumDosya(durum)] };
    const r = calistir(rapor, { dugumler: d, girdi: [durumDosya(durum)] })[0].json;
    if (!r.text.includes('a/b#5')) throw new Error('rapor eksik: ' + r.text);
    if (!r.text.includes('az önce')) throw new Error('tarama zamanı yok: ' + r.text);
  });
  dene('/pr bekleyen iş yoksa bunu söyler', () => {
    const durum = { gorulen: [], sonCalisma: new Date().toISOString(), ozet: {} };
    const d = { "Workflow 05'ten Çağrı (GitHub)": [{ chat_id: '42' }], 'Durumu Oku (Rapor)': [{}], 'Durumu Çıkar (Rapor)': [durumDosya(durum)] };
    const r = calistir(rapor, { dugumler: d, girdi: [durumDosya(durum)] })[0].json;
    if (!r.text.includes('bekleyen bir şey yok')) throw new Error('boş rapor hatalı: ' + r.text);
  });
}

// ═══ 19 — Kod parçacığı kasası ═══
console.log('19 — Kod parçacığı kasası');
{
  const d19 = wf('19-kod-parcacik-kasasi.json');
  const alKod = kodu(d19, 'İsteği Al (Kod)');
  const uygula = kodu(d19, 'İşlemi Uygula');
  const suz = kodu(d19, 'Listeyi Süz (Kod)');

  const kasa = (liste) => ({ data: { parcacikalar: liste || [] } });
  const cagir = (girdi, liste) => {
    const istek = calistir(alKod, { girdi: [girdi] })[0].json;
    const d = { 'İsteği Al (Kod)': [istek], 'Parçacıkları Oku': [{}], 'Parçacıkları Çıkar': [kasa(liste)] };
    return calistir(uygula, { dugumler: d, girdi: [kasa(liste)] })[0].json;
  };
  const ornek = [
    { id: 1, baslik: 'Docker temizlik', dil: 'bash', etiketler: ['docker'], kod: 'docker system prune -af', kullanim: 0 },
    { id: 2, baslik: 'Git geri al', dil: 'bash', etiketler: ['git'], kod: 'git reset --soft HEAD~1', kullanim: 5 },
  ];

  dene('webhook ile kaydedilir', () => {
    const r = cagir({ body: { baslik: 'Portu dinleyeni bul', dil: 'bash', etiket: 'ağ,port', kod: 'lsof -i :5678' } });
    esit(r.yazilsin, true); esit(r.parcacikalar.length, 1);
    esit(r.parcacikalar[0].etiketler.join(','), 'ağ,port');
    esit(r.webhooktan, true);
  });
  dene('Telegram\'dan çok satırlı kayıt: ilk satır başlık, gerisi kod', () => {
    const r = cagir({ komut: 'kaydet', chat_id: '42', metin: 'Docker temizlik #docker #bash\ndocker system prune -af\ndocker volume ls' }, []);
    const p = r.parcacikalar[0];
    esit(p.baslik, 'Docker temizlik');
    esit(p.etiketler.join(','), 'docker,bash');
    esit(p.kod, 'docker system prune -af\ndocker volume ls');
    esit(r.webhooktan, false); esit(r.chat_id, '42');
  });
  dene('başlıksız/kodsuz kayıt reddedilir, dosyaya yazılmaz', () => {
    const r = cagir({ komut: 'kaydet', chat_id: '42', metin: 'sadece başlık' }, []);
    esit(r.yazilsin, false); esit(r.hata, true);
  });
  dene('arama: başlık eşleşmesi kod içi eşleşmeden önce gelir', () => {
    const liste = [
      { id: 1, baslik: 'Rastgele not', dil: '', etiketler: [], kod: 'echo docker', kullanim: 0 },
      { id: 2, baslik: 'Docker temizlik', dil: 'bash', etiketler: ['docker'], kod: 'prune', kullanim: 0 },
    ];
    const r = cagir({ komut: 'ara', metin: 'docker', chat_id: '42' }, liste);
    esit(r.sonuc[0].id, 2, 'sıralama hatalı');
    esit(r.sonuc.length, 2);
    esit(r.yazilsin, false);
  });
  dene('getir: kodu kod bloğu olarak verir ve kullanım sayacını artırır', () => {
    const r = cagir({ komut: 'getir', metin: '1', chat_id: '42' }, ornek);
    esit(r.yazilsin, true);
    esit(r.parcacikalar[0].kullanim, 1);
    if (!r.telegramText.includes('<pre><code>')) throw new Error('kod bloğu yok: ' + r.telegramText);
    if (!r.mesaj.includes('docker system prune -af')) throw new Error('kod yok');
  });
  dene('getir: HTML işaretleri kaçırılır (mesaj bozulmaz)', () => {
    const liste = [{ id: 1, baslik: 'XML', dil: 'xml', etiketler: [], kod: '<a href="x">&y</a>', kullanim: 0 }];
    const r = cagir({ komut: 'getir', metin: '1' }, liste);
    if (r.telegramText.includes('<a href')) throw new Error('ham HTML sızdı');
    if (!r.telegramText.includes('&lt;a href=')) throw new Error('kaçırma yapılmadı: ' + r.telegramText);
  });
  dene('olmayan numara: hata verir, kasaya dokunmaz', () => {
    const r = cagir({ komut: 'getir', metin: '99' }, ornek);
    esit(r.hata, true); esit(r.yazilsin, false); esit(r.parcacikalar.length, 2);
  });
  dene('sil: kayıt gider, liste yazılır', () => {
    const r = cagir({ komut: 'sil', metin: '2' }, ornek);
    esit(r.yazilsin, true); esit(r.parcacikalar.length, 1); esit(r.parcacikalar[0].id, 1);
  });
  dene('liste: en çok kullanılan önce', () => {
    const r = cagir({ komut: 'liste' }, ornek);
    const satirlar = r.mesaj.split('\n');
    if (!satirlar[1].includes('#2')) throw new Error('sıralama hatalı: ' + r.mesaj);
  });
  dene('parcacikalar.json bozuk → durur (kasayı silmez)', () => {
    const istek = calistir(alKod, { girdi: [{ komut: 'liste' }] })[0].json;
    const d = { 'İsteği Al (Kod)': [istek], 'Parçacıkları Oku': [{}], 'Parçacıkları Çıkar': [{ error: { message: 'Unexpected token' } }] };
    let attı = false;
    try { calistir(uygula, { dugumler: d, girdi: [{}] }); } catch (e) { attı = /parcacikalar\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  dene('GET /webhook/kodlar?id=1&sade=1 yalnızca kodu döndürür', () => {
    const d = { 'Parçacık Listesi (Webhook GET)': [{ query: { id: '1', sade: '1' } }],
                'Parçacıkları Oku (Liste)': [{}], 'Parçacıkları Çıkar (Liste)': [kasa(ornek)] };
    const r = calistir(suz, { dugumler: d, girdi: [kasa(ornek)] })[0].json;
    esit(r.sade, true); esit(r.govde, 'docker system prune -af');
  });
  dene('GET /webhook/kodlar?ara=git süzer', () => {
    const d = { 'Parçacık Listesi (Webhook GET)': [{ query: { ara: 'git' } }],
                'Parçacıkları Oku (Liste)': [{}], 'Parçacıkları Çıkar (Liste)': [kasa(ornek)] };
    const r = calistir(suz, { dugumler: d, girdi: [kasa(ornek)] })[0].json;
    esit(r.govde.length, 1); esit(r.govde[0].id, 2);
  });
}

// ═══ 20 — Geliştirici araç kutusu ═══
console.log('20 — Geliştirici araç kutusu');
{
  const d20 = wf('20-gelistirici-arac-kutusu.json');
  const alArac = kodu(d20, 'İsteği Al (Araç)');
  const calistirArac = kodu(d20, 'Aracı Çalıştır');
  const arac = (girdi) => {
    const istek = calistir(alArac, { girdi: [girdi] })[0].json;
    return calistir(calistirArac, { girdi: [istek] })[0].json;
  };
  const telegram = (metin) => arac({ metin, chat_id: '42' });

  dene('SHA-256 bilinen değerle uyuşuyor', () => {
    esit(telegram('sha256 abc').sonuc, 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
  });
  dene('base64 Türkçe karakterlerle gidip geliyor', () => {
    const kodlu = telegram('b64kodla merhaba dünya').sonuc;
    esit(kodlu, 'bWVyaGFiYSBkw7xueWE=');
    esit(telegram('b64coz ' + kodlu).sonuc, 'merhaba dünya');
    if (!telegram('b64 ' + kodlu).sonuc.includes('merhaba dünya')) throw new Error('otomatik çözme çalışmadı');
  });
  dene('JWT açılır ve süresi geçmişse söylenir', () => {
    const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
    const token = b64({ alg: 'HS256' }) + '.' + b64({ sub: '1', exp: Math.floor(Date.now() / 1000) - 60 }) + '.imza';
    const r = telegram('jwt ' + token);
    esit(r.basarili, true);
    if (!r.sonuc.includes('⛔ Süresi GEÇMİŞ')) throw new Error('süre denetimi yok: ' + r.sonuc);
    if (!r.sonuc.includes('imza doğrulanmadı')) throw new Error('imza uyarısı yok');
  });
  dene('JWT olmayan girdi anlaşılır hata verir', () => {
    const r = telegram('jwt selam');
    esit(r.basarili, false);
    if (!r.sonuc.includes('JWT değil')) throw new Error('hata metni: ' + r.sonuc);
  });
  dene('cron Türkçe açıklanır ve sonraki çalışmalar hesaplanır', () => {
    const r = telegram('cron 0 */4 * * *');
    if (!r.sonuc.includes('her 4 saatte bir')) throw new Error('açıklama: ' + r.sonuc);
    esit(r.sonuc.split('•').length - 1, 3, 'sonraki çalışma sayısı');
    const haftaici = telegram('cron 30 9 * * 1-5').sonuc;
    if (!haftaici.includes('09:30') || !haftaici.includes('Pazartesi-Cuma')) throw new Error('hafta içi: ' + haftaici);
  });
  dene('geçersiz cron alanı reddedilir', () => {
    const r = telegram('cron 99 * * * *');
    esit(r.basarili, false);
    if (!r.sonuc.includes('0-59')) throw new Error('aralık uyarısı yok: ' + r.sonuc);
    esit(telegram('cron 0 9 * *').basarili, false, '4 alanlı ifade kabul edildi');
  });
  dene('bozuk JSON satır ve sütun bildirir', () => {
    const r = telegram('json {"a":1,}');
    esit(r.basarili, false);
    if (!r.sonuc.includes('Satır 1')) throw new Error('konum yok: ' + r.sonuc);
  });
  dene('geçerli JSON biçimlendirilir', () => {
    const r = telegram('json {"a":[1,2]}');
    esit(r.basarili, true);
    if (!r.sonuc.includes('"a": [')) throw new Error('biçimlendirme yok');
  });
  dene('zaman: epoch → ISO ve yerel saat', () => {
    const r = telegram('zaman 1735689600');
    if (!r.sonuc.includes('2025-01-01T00:00:00.000Z')) throw new Error('ISO yok: ' + r.sonuc);
    if (!r.sonuc.includes('epoch (ms): 1735689600000')) throw new Error('ms yok');
  });
  dene('slug Türkçe karakterleri çevirir', () => {
    esit(telegram('slug Çağrı Günlüğü — İlk Adım!').sonuc, 'cagri-gunlugu-ilk-adim');
  });
  dene('uuid v4 biçiminde üretilir', () => {
    const uuid = telegram('uuid').sonuc.split('\n')[0];
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(uuid)) {
      throw new Error('biçim hatalı: ' + uuid);
    }
  });
  dene('parola istenen uzunlukta üretilir', () => {
    esit(telegram('parola 24').sonuc.split('\n')[0].length, 24);
  });
  dene('bilinmeyen işlem yardım listesi döndürür', () => {
    const r = telegram('şapşal');
    esit(r.basarili, false);
    if (!r.sonuc.includes('kullanılabilir işlemler')) throw new Error('yardım yok');
  });
  dene('webhook isteği (body/query) de çalışır', () => {
    esit(arac({ body: { islem: 'sha256', veri: 'abc' } }).webhooktan, true);
    const q = arac({ query: { islem: 'slug', veri: 'Merhaba Dünya' }, body: {} });
    esit(q.sonuc, 'merhaba-dunya'); esit(q.webhooktan, true);
  });
  dene('Telegram yanıtı kod bloğu olarak kaçırılır', () => {
    const r = telegram('json {"a":"<b>"}');
    if (!r.telegramText.startsWith('<pre>')) throw new Error('kod bloğu yok');
    if (r.telegramText.includes('"<b>"')) throw new Error('ham HTML sızdı: ' + r.telegramText);
  });
}

// ═══ 21 — Webhook yakalayıcı ═══
console.log('21 — Webhook yakalayıcı');
{
  const d21 = wf('21-webhook-yakalayici.json');
  const gelen = kodu(d21, 'Gelen İsteği Al');
  const kaydet = kodu(d21, 'İsteği Kaydet');
  const rapor = kodu(d21, 'İstek Raporu');
  const suz = kodu(d21, 'Listeyi Süz (İstek)');

  const istekDosya = (liste) => ({ data: { istekler: liste || [] } });
  const yakala = (girdi, getMi) => {
    const dugumler = getMi ? { 'İstek Yakala (GET)': [{}] } : {};
    return calistir(gelen, { dugumler, girdi: [girdi] })[0].json;
  };
  const kaydetIstek = (g, liste) => {
    const d = { 'Gelen İsteği Al': [g], 'Yakalananları Oku': [{}], 'Yakalananları Çıkar': [istekDosya(liste)] };
    return calistir(kaydet, { dugumler: d, girdi: [istekDosya(liste)] })[0].json;
  };

  dene('POST isteği çözülür, gövde JSON olarak saklanır', () => {
    const g = yakala({ headers: { 'content-type': 'application/json' }, query: { etiket: 'stripe' }, body: { olay: 'odeme' } });
    esit(g.yontem, 'POST'); esit(g.etiket, 'stripe'); esit(g.govdeTipi, 'json');
    if (!g.govde.includes('"olay": "odeme"')) throw new Error('gövde yok: ' + g.govde);
  });
  dene('GET webhook\'u tetiklerse yöntem GET olur', () => {
    esit(yakala({ headers: {}, query: {}, body: {} }, true).yontem, 'GET');
  });
  dene('gizli başlıklar maskelenir (telefona düşen metinde anahtar olmaz)', () => {
    const g = yakala({ headers: {
      authorization: 'Bearer sk_live_1234567890abcdef',
      'x-api-key': 'gizli-anahtar-degeri',
      'x-stripe-signature': 't=1,v1=abcdef1234567890',
      'user-agent': 'curl/8.0',
    }, query: {}, body: {} });
    if (JSON.stringify(g.basliklar).includes('sk_live_1234567890abcdef')) throw new Error('token sızdı');
    if (JSON.stringify(g.basliklar).includes('gizli-anahtar-degeri')) throw new Error('api anahtarı sızdı');
    if (JSON.stringify(g.basliklar).includes('v1=abcdef1234567890')) throw new Error('imza sızdı');
    esit(g.basliklar['user-agent'], 'curl/8.0', 'zararsız başlık maskelenmiş');
  });
  dene('yanıt kodu ?kod= ile seçilir ve sınırlanır', () => {
    esit(yakala({ headers: {}, query: { kod: '500' }, body: {} }).kod, 500);
    esit(yakala({ headers: {}, query: { kod: '9999' }, body: {} }).kod, 599);
    esit(yakala({ headers: {}, query: {}, body: {} }).kod, 200);
  });
  dene('uzun gövde kırpılır ama boyutu kaydedilir', () => {
    const g = yakala({ headers: {}, query: {}, body: 'x'.repeat(5000) });
    esit(g.boyut, 5000);
    if (g.govde.length > 4100) throw new Error('kırpılmadı');
    if (!g.govde.includes('kırpıldı')) throw new Error('kırpma bildirilmedi');
  });
  dene('istek listeye eklenir, numara verilir', () => {
    const r = kaydetIstek(yakala({ headers: {}, query: {}, body: { a: 1 } }), []);
    esit(r.id, 1); esit(r.istekler.length, 1); esit(r.yazilsin, true);
  });
  dene('yalnızca son 50 istek tutulur', () => {
    const eski = Array.from({ length: 50 }, (_, i) => ({ id: i + 1, zaman: '2026-01-01T00:00:00Z', yontem: 'POST', boyut: 0 }));
    const r = kaydetIstek(yakala({ headers: {}, query: {}, body: {} }), eski);
    esit(r.istekler.length, 50);
    esit(r.istekler[0].id, 2, 'en eski kayıt düşmedi');
    esit(r.id, 51);
  });
  dene('yakalanan-istekler.json bozuk → yazmaz, durur', () => {
    const d = { 'Gelen İsteği Al': [yakala({ headers: {}, query: {}, body: {} })], 'Yakalananları Oku': [{}],
                'Yakalananları Çıkar': [{ error: { message: 'Unexpected token' } }] };
    let attı = false;
    try { calistir(kaydet, { dugumler: d, girdi: [{}] }); } catch (e) { attı = /yakalanan-istekler\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  const kayitlar = [
    { id: 1, zaman: new Date().toISOString(), yontem: 'POST', etiket: 'stripe', sorgu: { etiket: 'stripe' },
      basliklar: { 'content-type': 'application/json' }, govdeTipi: 'json', boyut: 20, govde: '{"a":1}' },
    { id: 2, zaman: new Date().toISOString(), yontem: 'GET', etiket: '', sorgu: {}, basliklar: {}, govdeTipi: 'yok', boyut: 0, govde: '' },
  ];
  const raporla = (cagri, liste) => {
    const d = { "Workflow 05'ten Çağrı (İstek)": [cagri], 'Yakalananları Oku (Rapor)': [{}],
                'Yakalananları Çıkar (Rapor)': [istekDosya(liste)] };
    const r = calistir(rapor, { dugumler: d, girdi: [istekDosya(liste)] });
    return r.length ? r[0].json : null;
  };
  dene('/istekler son istekleri özetler (yeni en üstte)', () => {
    const r = raporla({ chat_id: '42', komut: 'liste' }, kayitlar);
    if (!r.text.includes('#2')) throw new Error('liste yok: ' + r.text);
    if (r.text.indexOf('#2') > r.text.indexOf('#1')) throw new Error('sıralama ters');
    esit(r.yazilsin, false);
  });
  dene('/istek 1 ayrıntıyı kod bloğunda verir', () => {
    const r = raporla({ chat_id: '42', komut: 'detay', id: 1 }, kayitlar);
    if (!r.text.includes('<pre>')) throw new Error('kod bloğu yok');
    if (!r.text.includes('content-type')) throw new Error('başlıklar yok');
    esit(r.yazilsin, false);
  });
  dene('/istektemizle listeyi boşaltır ve dosyaya yazar', () => {
    const r = raporla({ chat_id: '42', komut: 'temizle' }, kayitlar);
    esit(r.yazilsin, true); esit(r.istekler.length, 0);
    if (!r.text.includes('2 kayıt silindi')) throw new Error('mesaj: ' + r.text);
  });
  dene('chat_id yoksa mesaj gönderilmez', () => {
    esit(raporla({ komut: 'liste' }, kayitlar), null);
  });
  dene('GET /webhook/istekler süzme ve adet çalışır', () => {
    const d = { 'İstek Listesi (Webhook GET)': [{ query: { etiket: 'stripe' } }], 'Yakalananları Oku (Liste)': [{}],
                'Yakalananları Çıkar (Liste)': [istekDosya(kayitlar)] };
    const r = calistir(suz, { dugumler: d, girdi: [istekDosya(kayitlar)] })[0].json;
    esit(r.govde.length, 1); esit(r.govde[0].id, 1);
  });
}

// ═══ 12 — Yerel AI sohbet ═══
console.log('12 — Yerel AI sohbet');
{
  const d12 = wf('12-yerel-ai-sohbet.json');
  const al = kodu(d12, 'İsteği Al'), hazirla = kodu(d12, 'Soruyu Hazırla'), isle = kodu(d12, 'Cevabı İşle');
  const gecmis = { data: { oturumlar: { '42': [{ rol: 'ben', metin: 'selam' }, { rol: 'ai', metin: 'merhaba' }] } } };
  const kur = (girdi, sohbet = gecmis) => {
    const istek = calistir(al, { girdi: [girdi] })[0].json;
    const dug = { 'İsteği Al': [istek], 'Sohbeti Oku': [{}], 'Sohbeti Çıkar': [sohbet] };
    const h = calistir(hazirla, { dugumler: dug, girdi: [sohbet] })[0].json;
    return { istek, h, dug: { ...dug, 'Soruyu Hazırla': [h] } };
  };
  dene('webhook isteği (body içinde) çözülür', () => {
    const { istek } = kur({ body: { soru: 'n8n nedir?' } });
    esit(istek.soru, 'n8n nedir?'); esit(istek.webhooktan, true);
  });
  dene("workflow 05 çağrısı (body'siz) çözülür", () => {
    const { istek } = kur({ soru: 'merhaba', chat_id: '42', oturum: '42' });
    esit(istek.webhooktan, false); esit(istek.chat_id, '42'); esit(istek.oturum, '42');
  });
  dene('geçmiş modele gönderilir (sistem + 2 tur + soru)', () => {
    const { h } = kur({ soru: 'devam', chat_id: '42', oturum: '42' });
    esit(h.mesajlar.length, 4); esit(h.mesajlar[0].role, 'system');
    esit(h.mesajlar[1].content, 'selam'); esit(h.mesajlar[2].role, 'assistant');
    esit(h.mesajlar[3].content, 'devam'); esit(h.atla, false);
  });
  dene('cevap geçmişe eklenir', () => {
    const { dug } = kur({ soru: 'devam', chat_id: '42', oturum: '42' });
    const r = calistir(isle, { dugumler: dug, girdi: [{ message: { content: '  Cevabım  ' } }] })[0].json;
    esit(r.cevap, 'Cevabım'); esit(r.yazilsin, true);
    esit(r.oturumlar['42'].length, 4, 'geçmiş uzunluğu');
  });
  dene('Ollama kapalıysa geçmiş BOZULMAZ ve anlaşılır uyarı gelir', () => {
    const { dug } = kur({ soru: 'devam', chat_id: '42', oturum: '42' });
    const r = calistir(isle, { dugumler: dug, girdi: [{ error: { message: 'connect ECONNREFUSED 172.18.0.3:11434' } }] })[0].json;
    esit(r.yazilsin, false, 'hatada dosyaya yazılıyor');
    if (!r.cevap.includes('--profile ai up -d')) throw new Error('yönlendirme yok: ' + r.cevap);
    esit(r.oturumlar['42'].length, 2, 'geçmiş değişmiş');
  });
  dene('model yoksa pull komutu önerilir', () => {
    const { dug } = kur({ soru: 'x', chat_id: '42' });
    const r = calistir(isle, { dugumler: dug, girdi: [{ error: { message: '404 model not found' } }] })[0].json;
    if (!r.cevap.includes('ollama pull')) throw new Error('pull önerisi yok: ' + r.cevap);
  });
  dene('/sifirla modele gitmeden geçmişi siler', () => {
    const { h } = kur({ komut: 'sifirla', chat_id: '42', oturum: '42' });
    esit(h.atla, true); esit(h.yazilsin, true); esit(h.oturumlar['42'].length, 0);
  });
  dene('sohbet.json bozuksa durur', () => {
    let attı = false;
    try { kur({ soru: 'x' }, { error: { message: 'Unexpected token' } }); }
    catch (e) { attı = /sohbet\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
}

// ═══ 13 — Link özetleyici ═══
console.log('13 — Link özetleyici');
{
  const d13 = wf('13-link-ozetleyici.json');
  const al = kodu(d13, 'İsteği Al (Link)'), dogrula = kodu(d13, 'Bağlantıyı Doğrula');
  const ayikla = kodu(d13, 'Metni Ayıkla'), kaydet = kodu(d13, 'Özeti Kaydet');
  const liste = { data: { baglantilar: [] } };
  const kur = (girdi, l = liste) => {
    const istek = calistir(al, { girdi: [girdi] })[0].json;
    const dug = { 'İsteği Al (Link)': [istek], 'Okunacakları Oku': [{}], 'Okunacakları Çıkar': [l] };
    const dg = calistir(dogrula, { dugumler: dug, girdi: [l] })[0].json;
    return { dg, dug: { ...dug, 'Bağlantıyı Doğrula': [dg] } };
  };
  dene("metin içindeki adres ayıklanır (/oku '<url>' için)", () => {
    const { dg } = kur({ text: 'şuna bak https://ornek.com/yazi. teşekkürler' });
    esit(dg.gecerli, true); esit(dg.url, 'https://ornek.com/yazi');
  });
  dene('adres yoksa reddedilir', () => {
    const { dg } = kur({ url: 'merhaba' });
    esit(dg.gecerli, false); esit(dg.yazilsin, false);
  });
  dene('aynı adres ikinci kez → yeniden indirilmez', () => {
    const { dg } = kur({ url: 'https://ornek.com/a' },
      { data: { baglantilar: [{ id: 1, url: 'https://ornek.com/a', baslik: 'Eski', ozet: 'özet' }] } });
    esit(dg.gecerli, false);
    if (!dg.mesaj.includes('zaten listede')) throw new Error('uyarı yok');
  });
  dene('HTML sadeleştirilir, başlık ve açıklama okunur', () => {
    const { dug, dg } = kur({ url: 'https://ornek.com/y' });
    const html = '<html><head><title>Sayfa Başlığı</title><meta name="description" content="Kısa açıklama">' +
      '</head><body><script>var a=1;</script><style>p{}</style><p>Gövde metni</p>' + 'x'.repeat(400) + '</body></html>';
    const r = calistir(ayikla, { dugumler: dug, girdi: [{ data: html }] })[0].json;
    esit(r.baslik, 'Sayfa Başlığı'); esit(r.aciklama, 'Kısa açıklama'); esit(r.yeterli, true);
    if (r.metin.includes('var a=1') || r.metin.includes('p{}')) throw new Error('script/style sızdı');
    if (!r.metin.includes('Gövde metni')) throw new Error('gövde kaybolmuş');
  });
  dene('JS ile yüklenen sayfa (metin kısa) → model çağrılmaz', () => {
    const { dug } = kur({ url: 'https://ornek.com/y' });
    const r = calistir(ayikla, { dugumler: dug, girdi: [{ data: '<html><body><div id="root"></div></body></html>' }] })[0].json;
    esit(r.yeterli, false);
  });
  dene('özet üretilince listeye kaydedilir', () => {
    const { dug } = kur({ url: 'https://ornek.com/y', chat_id: '42' });
    const ay = calistir(ayikla, { dugumler: dug, girdi: [{ data: '<title>T</title><body>' + 'a'.repeat(400) + '</body>' }] })[0].json;
    const r = calistir(kaydet, { dugumler: { ...dug, 'Metni Ayıkla': [ay] } , girdi: [{ response: '• madde bir' }] })[0].json;
    esit(r.yazilsin, true); esit(r.baglantilar.length, 1); esit(r.baglantilar[0].ozet, '• madde bir');
    esit(r.chatId, '42');
  });
  dene('Ollama kapalıyken bağlantı YİNE kaydedilir', () => {
    const { dug } = kur({ url: 'https://ornek.com/y' });
    const ay = calistir(ayikla, { dugumler: dug, girdi: [{ data: '<title>T</title><body>' + 'a'.repeat(400) + '</body>' }] })[0].json;
    const r = calistir(kaydet, { dugumler: { ...dug, 'Metni Ayıkla': [ay] }, girdi: [{ error: { message: 'ECONNREFUSED' } }] })[0].json;
    esit(r.yazilsin, true); esit(r.baglantilar.length, 1);
    if (!r.mesaj.includes('Ollama kapalı')) throw new Error('uyarı yok: ' + r.mesaj);
  });
  dene('sayfa indirilemezse bağlantı yine kaydedilir', () => {
    const { dug } = kur({ url: 'https://ornek.com/y' });
    const ay = calistir(ayikla, { dugumler: dug, girdi: [{ error: { message: '403 Forbidden' } }] })[0].json;
    const r = calistir(kaydet, { dugumler: { ...dug, 'Metni Ayıkla': [ay] }, girdi: [{ ...ay, ozet: '' }] })[0].json;
    esit(r.yazilsin, true);
    if (!r.mesaj.includes('indirilemedi')) throw new Error('uyarı yok: ' + r.mesaj);
  });
}

// ═══ 11 — Hata nöbetçisi ═══
console.log('11 — Hata nöbetçisi');
{
  const kod = kodu(wf('11-hata-nobetcisi.json'), 'Hata Mesajını Hazırla');
  const olay = { workflow: { id: 'abc', name: '06 — Fiyat Takibi' },
                 execution: { id: 99, lastNodeExecuted: 'Sayfayı İndir', error: { message: '403 Forbidden\nyığın izi' } } };
  dene('hata mesajı kurulur ve geçmişe yazılır', () => {
    const d = { 'Hata Yakalandı': [olay], 'Hataları Oku': [{}], 'Hataları Çıkar': [{ data: { hatalar: [] } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{}] })[0].json;
    if (!r.text.includes('06 — Fiyat Takibi')) throw new Error('workflow adı yok');
    if (!r.text.includes('Sayfayı İndir')) throw new Error('düğüm adı yok');
    if (r.text.includes('yığın izi')) throw new Error('yığın izi sızdı');
    esit(r.yazilsin, true); esit(r.hatalar.length, 1);
  });
  dene('aynı gün tekrar → "🔁 Bugün 2. kez"', () => {
    const d = { 'Hata Yakalandı': [olay], 'Hataları Oku': [{}],
      'Hataları Çıkar': [{ data: { hatalar: [{ tarih: new Date().toISOString(), workflow: '06 — Fiyat Takibi', mesaj: 'x' }] } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{}] })[0].json;
    if (!r.text.includes('Bugün 2. kez')) throw new Error('tekrar sayacı yok');
  });
  dene('hatalar.json bozuk olsa bile BİLDİRİM GİDER (nöbetçi susmaz)', () => {
    const d = { 'Hata Yakalandı': [olay], 'Hataları Oku': [{}],
                'Hataları Çıkar': [{ error: { message: 'Unexpected token' } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{}] })[0].json;
    esit(r.yazilsin, false, 'bozuk dosyaya yazmaya çalışıyor');
    if (!r.text.includes('06 — Fiyat Takibi')) throw new Error('bildirim kayboldu');
    if (!r.text.includes('hatalar.json okunamadı')) throw new Error('uyarı yok');
  });
  dene('geçmiş 200 kayıtla sınırlanır', () => {
    const eski = Array.from({ length: 205 }, (_, i) => ({ tarih: '2020-01-01T00:00:00Z', workflow: 'x', mesaj: String(i) }));
    const d = { 'Hata Yakalandı': [olay], 'Hataları Oku': [{}], 'Hataları Çıkar': [{ data: { hatalar: eski } }] };
    const r = calistir(kod, { dugumler: d, girdi: [{}] })[0].json;
    esit(r.hatalar.length, 200);
  });
}

// ═══ 22 — Alışkanlık takibi ═══
console.log('22 — Alışkanlık takibi');
{
  const d22 = wf('22-aliskanlik-takibi.json');
  const istekKod = kodu(d22, 'İsteği Al (Alışkanlık)');
  const islemKod = kodu(d22, 'İşlemi Uygula (Alışkanlık)');
  const aksamKod = kodu(d22, 'Eksikleri Bul');
  const iki = (n) => String(n).padStart(2, '0');
  const gun = (fark) => { const d = new Date(); d.setDate(d.getDate() + fark); return d.getFullYear() + '-' + iki(d.getMonth() + 1) + '-' + iki(d.getDate()); };
  const istek = (govde) => calistir(istekKod, { girdi: [govde] })[0].json;
  const islem = (metin, aliskanliklar, ek = {}) => {
    const d = {
      'İsteği Al (Alışkanlık)': [istek({ chat_id: 42, metin })],
      'Alışkanlıkları Oku': [ek.okuHata ? { error: ek.okuHata } : {}],
      'Alışkanlıkları Çıkar': [ek.cikarHata ? { error: ek.cikarHata } : {}],
    };
    return calistir(islemKod, { dugumler: d, girdi: [{ data: { aliskanliklar, sonHatirlatma: 'x' } }] })[0].json;
  };

  dene('istek: "yaptim 2 dün" → işlem, numara ve dün ayrışır', () => {
    const r = istek({ chat_id: 1, metin: 'yaptim 2 dün' });
    esit(r.islem, 'yaptim'); esit(r.arg, '2'); esit(r.dun, true); esit(r.webhooktan, false);
  });
  dene('istek: webhook boş gövde → liste; yapılandırılmış alanlar da olur', () => {
    esit(istek({ body: {} }).islem, 'liste');
    const r = istek({ body: { islem: 'yaptim', id: 2, gun: 'dun' } });
    esit(r.islem, 'yaptim'); esit(r.arg, '2'); esit(r.dun, true); esit(r.webhooktan, true);
  });
  dene('dosya yokken ekle → #1 oluşur, yazılır', () => {
    const r = islem('ekle Su iç', [], { okuHata: { message: 'ENOENT: no such file' } });
    esit(r.yazilsin, true); esit(r.aliskanliklar.length, 1);
    esit(r.aliskanliklar[0].id, 1); esit(r.aliskanliklar[0].ad, 'Su iç');
  });
  dene('aliskanliklar.json BOZUK → durur (üzerine yazmaz)', () => {
    let attı = false;
    try { islem('ekle x', [], { cikarHata: { message: 'Unexpected token' } }); }
    catch (e) { attı = /aliskanliklar\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  dene('yaptim → bugün işaretlenir, seri dünden devam eder', () => {
    const r = islem('yaptim 1', [{ id: 1, ad: 'Kitap', gunler: [gun(-2), gun(-1)] }]);
    esit(r.yazilsin, true);
    if (!r.aliskanliklar[0].gunler.includes(gun(0))) throw new Error('bugün işaretlenmedi');
    esit(r.sonuc[0].seri, 3);
    if (!r.mesaj.includes('Seri: 3 gün')) throw new Error('mesaj: ' + r.mesaj);
  });
  dene('bugün işaretsizken seri dünden sayılır (gün bitmeden bozulmaz)', () => {
    const r = islem('', [{ id: 1, ad: 'Kitap', gunler: [gun(-3), gun(-2), gun(-1)] }]);
    esit(r.sonuc[0].seri, 3); esit(r.sonuc[0].bugun, false); esit(r.yazilsin, false);
    if (!r.mesaj.includes('⬜ #1 Kitap')) throw new Error('liste: ' + r.mesaj);
  });
  dene('arada boşluk varsa seri kırılır, rekor korunur', () => {
    const r = islem('', [{ id: 1, ad: 'Kitap', gunler: [gun(-6), gun(-5), gun(-4), gun(-3), gun(-1)] }]);
    esit(r.sonuc[0].seri, 1); esit(r.sonuc[0].rekor, 4); esit(r.sonuc[0].son7, '●●●●○●○');
  });
  dene('"yaptim su dün" adla bulur ve dünü işaretler', () => {
    const r = islem('yaptim su dün', [{ id: 1, ad: 'Kitap', gunler: [] }, { id: 2, ad: 'Su iç', gunler: [] }]);
    esit(r.aliskanliklar[1].gunler.join(), gun(-1)); esit(r.aliskanliklar[0].gunler.length, 0);
  });
  dene('aynı gün iki kez yaptim → dosyaya yazılmaz', () => {
    const r = islem('yaptim 1', [{ id: 1, ad: 'Kitap', gunler: [gun(0)] }]);
    esit(r.yazilsin, false);
    if (!r.mesaj.includes('zaten işaretli')) throw new Error(r.mesaj);
  });
  dene('geri ve sil', () => {
    const g = islem('geri 1', [{ id: 1, ad: 'Kitap', gunler: [gun(-1), gun(0)] }]);
    esit(g.aliskanliklar[0].gunler.join(), gun(-1)); esit(g.yazilsin, true);
    const s = islem('sil 1', [{ id: 1, ad: 'Kitap', gunler: [] }]);
    esit(s.aliskanliklar.length, 0); esit(s.yazilsin, true);
  });
  dene('bulunamayan alışkanlık → hata, yazma yok', () => {
    const r = islem('yaptim 9', [{ id: 1, ad: 'Kitap', gunler: [] }]);
    esit(r.hata, true); esit(r.yazilsin, false);
  });
  dene('en fazla 400 gün tutulur', () => {
    const cok = Array.from({ length: 450 }, (_, i) => gun(-450 + i));
    const r = islem('yaptim 1', [{ id: 1, ad: 'Kitap', gunler: cok }]);
    esit(r.aliskanliklar[0].gunler.length, 400);
    esit(r.aliskanliklar[0].gunler[399], gun(0));
  });

  const aksam = (aliskanliklar, sonHatirlatma, elle) => {
    const d = { 'Alışkanlıkları Oku (Akşam)': [{}], 'Alışkanlıkları Çıkar (Akşam)': [{}] };
    if (elle) d['Elle Test Et (Alışkanlık)'] = [{}];
    return calistir(aksamKod, { dugumler: d, girdi: [{ data: { aliskanliklar, sonHatirlatma } }] })[0].json;
  };
  dene('akşam: eksik varsa hatırlatır, seriyi söyler, günü işaretler', () => {
    const r = aksam([{ id: 1, ad: 'Kitap', gunler: [gun(-2), gun(-1)] }, { id: 2, ad: 'Su', gunler: [gun(0)] }], null);
    esit(r.gonderilecek, true); esit(r.yazilsin, true);
    if (!r.text.includes('#1 Kitap — 🔥 2 günlük seri')) throw new Error(r.text);
    if (r.text.includes('#2 Su')) throw new Error('yapılan alışkanlık listelendi');
    esit(r.govde.sonHatirlatma, gun(0));
  });
  dene('akşam: hepsi tamamsa sessiz', () => {
    esit(aksam([{ id: 1, ad: 'Kitap', gunler: [gun(0)] }], null).gonderilecek, false);
    esit(aksam([], null).gonderilecek, false);
  });
  dene('akşam: aynı gün ikinci kez göndermez, elle testte gönderir', () => {
    const l = [{ id: 1, ad: 'Kitap', gunler: [] }];
    esit(aksam(l, gun(0)).gonderilecek, false);
    esit(aksam(l, gun(0), true).gonderilecek, true);
  });
}

// ═══ 23 — Bütçe nöbetçisi ═══
console.log('23 — Bütçe nöbetçisi');
{
  const d23 = wf('23-butce-nobetcisi.json');
  const istekKod = kodu(d23, 'İsteği Al (Bütçe)');
  const islemKod = kodu(d23, 'İşlemi Uygula (Bütçe)');
  const esikKod = kodu(d23, 'Eşikleri Kontrol Et');
  // Bu ayın ortasından bir an: ay başı/sonu kaymalarından etkilenmesin.
  const buAy = (gun = 1) => { const d = new Date(); d.setDate(gun); d.setHours(12, 0, 0, 0); return d.toISOString(); };
  const gecenAy = () => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1); d.setHours(12); return d.toISOString(); };
  const iki = (n) => String(n).padStart(2, '0');
  const ay = (() => { const d = new Date(); return d.getFullYear() + '-' + iki(d.getMonth() + 1); })();
  const H = (tutar, konu, kimden = 'Elle (Telegram)', tarih = buAy()) => ({ tarih, tutar, konu, kimden, paraBirimi: 'TL' });
  const kat = [{ ad: 'Market', limit: 1000, anahtarlar: ['migros', 'a101'] }, { ad: 'Yeme içme', limit: null, anahtarlar: ['kafe'] }];

  const istek = (govde) => calistir(istekKod, { girdi: [govde] })[0].json;
  const islem = (metin, butce, harcamalar, ek = {}) => {
    const d = {
      'İsteği Al (Bütçe)': [istek({ chat_id: 42, metin })],
      'Bütçeyi Oku': [ek.butceYok ? { error: { message: 'ENOENT' } } : {}],
      'Bütçeyi Çıkar': [ek.butceBozuk ? { error: { message: 'Unexpected token' } } : { data: butce }],
      'Harcamaları Oku (Bütçe)': [{}],
      'Harcamaları Çıkar (Bütçe)': [ek.harcamaBozuk ? { error: { message: 'Unexpected end' } } : { data: { harcamalar } }],
    };
    return calistir(islemKod, { dugumler: d, girdi: [{}] })[0].json;
  };
  const esik = (butce, harcamalar, elle) => {
    const d = {
      'Bütçeyi Oku (Akşam)': [{}], 'Bütçeyi Çıkar (Akşam)': [{ data: butce }],
      'Harcamaları Oku (Akşam)': [{}], 'Harcamaları Çıkar (Akşam)': [{ data: { harcamalar } }],
    };
    if (elle) d['Elle Test Et (Bütçe)'] = [{}];
    return calistir(esikKod, { dugumler: d, girdi: [{}] })[0].json;
  };

  dene('istek: GET (gövdesiz) → durum; POST metin → alt komut', () => {
    const g = istek({ query: {}, body: {} });
    esit(g.islem, 'durum'); esit(g.webhooktan, true);
    const p = istek({ body: { metin: 'limit Market 6000' } });
    esit(p.islem, 'limit'); esit(p.arg, 'Market 6000');
  });
  dene('durum: kategoriye göre toplar, eşleşmeyen "Diğer"e düşer, geçen ay sayılmaz', () => {
    const r = islem('', { aylikLimit: 5000, kategoriler: kat },
      [H(300, 'Migros alışveriş'), H(200, 'x', 'A101 Mağazacılık'), H(150, 'kafe'), H(400, 'kitap'), H(999, 'Migros', 'x', gecenAy()),
       { tarih: buAy(), tutar: null, konu: 'tutarsız' }]);
    const m = r.durum.kategoriler.find((k) => k.ad === 'Market');
    esit(m.harcanan, 500); esit(m.oran, 50);
    esit(r.durum.kategoriler.find((k) => k.ad === 'Yeme içme').harcanan, 150);
    esit(r.durum.diger, 400); esit(r.durum.genel.harcanan, 1050); esit(r.durum.genel.kalan, 3950);
    esit(r.yazilsin, false);
    if (!r.mesaj.includes('Market ▓▓▓▓▓░░░░░ %50')) throw new Error(r.mesaj);
  });
  dene('limit: genel ve yeni kategori; 0 limiti kaldırır', () => {
    const g = islem('limit 20.000', { kategoriler: [] }, []);
    esit(g.butce.aylikLimit, 20000); esit(g.yazilsin, true);
    const k = islem('limit Kira 15000', { kategoriler: [] }, []);
    esit(k.butce.kategoriler[0].ad, 'Kira'); esit(k.butce.kategoriler[0].limit, 15000);
    esit(k.butce.kategoriler[0].anahtarlar.join(), 'kira');
    esit(islem('limit 0', { aylikLimit: 5 }, []).butce.aylikLimit, null);
  });
  dene('anahtar: çok kelimeli kategori adı ve virgüllü liste', () => {
    const r = islem('anahtar Yeme içme yemeksepeti, restoran', { kategoriler: kat }, []);
    esit(r.butce.kategoriler[1].anahtarlar.join(), 'kafe,yemeksepeti,restoran'); esit(r.yazilsin, true);
    esit(islem('anahtar Yok x', { kategoriler: kat }, []).hata, true);
  });
  dene('sil kategori; bilinmeyen komut yazmaz', () => {
    const r = islem('sil market', { kategoriler: kat }, []);
    esit(r.butce.kategoriler.length, 1); esit(r.yazilsin, true);
    const b = islem('zzz', { kategoriler: kat }, []);
    esit(b.hata, true); esit(b.yazilsin, false);
  });
  dene('butce.json BOZUK → durur; harcamalar bozuksa yalnızca uyarır', () => {
    let attı = false;
    try { islem('limit 5', {}, [], { butceBozuk: true }); } catch (e) { attı = /butce\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk bütçede durmadı');
    const r = islem('', { aylikLimit: 100 }, [], { harcamaBozuk: true });
    if (!r.mesaj.includes('harcamalar.json okunamadı')) throw new Error('uyarı yok');
  });
  dene('eşik: %80 ve %100 bir kez; aynı ay tekrar gönderilmez', () => {
    const b = { aylikLimit: 1000, kategoriler: [], uyarilar: { ay: null, gonderilen: [] } };
    const r = esik(b, [H(850, 'x')]);
    esit(r.gonderilecek, true); esit(r.govde.uyarilar.ay, ay);
    esit(r.govde.uyarilar.gonderilen.join(), 'genel-80');
    if (!r.text.includes('🟠 Genel: %85 doldu')) throw new Error(r.text);
    const r2 = esik({ ...b, uyarilar: r.govde.uyarilar }, [H(850, 'x')]);
    esit(r2.gonderilecek, false); esit(r2.yazilsin, false);
    const r3 = esik({ ...b, uyarilar: r.govde.uyarilar }, [H(1200, 'x')]);
    esit(r3.gonderilecek, true);
    if (!r3.text.includes('🔴 Genel: limit aşıldı')) throw new Error(r3.text);
    esit(r3.govde.uyarilar.gonderilen.join(), 'genel-80,genel-100');
  });
  dene('eşik: ay değişince işaretler sıfırlanır', () => {
    const b = { aylikLimit: 1000, uyarilar: { ay: '2000-01', gonderilen: ['genel-80', 'genel-100'] } };
    const r = esik(b, [H(900, 'x')]);
    esit(r.gonderilecek, true); esit(r.govde.uyarilar.gonderilen.join(), 'genel-80');
    const sessiz = esik(b, [H(10, 'x')]);
    esit(sessiz.gonderilecek, false); esit(sessiz.yazilsin, true, 'eski ayın işaretleri silinmeli');
    esit(sessiz.govde.uyarilar.gonderilen.length, 0);
  });
  dene('eşik: kategori limiti ayrı izlenir; birden %100\'e çıkınca tek satır', () => {
    const r = esik({ kategoriler: kat }, [H(1500, 'migros')]);
    const satirlar = r.text.split('\n').filter((s) => s.includes('Market:'));
    esit(satirlar.length, 1); esit(r.govde.uyarilar.gonderilen.join(), 'kat:market-80,kat:market-100');
  });
  dene('eşik: dosya yoksa sessiz, dosya oluşturmaz; elle testte tam durum', () => {
    const d = { 'Bütçeyi Oku (Akşam)': [{ error: { message: 'ENOENT' } }], 'Bütçeyi Çıkar (Akşam)': [{}],
                'Harcamaları Oku (Akşam)': [{}], 'Harcamaları Çıkar (Akşam)': [{ data: { harcamalar: [] } }] };
    const r = calistir(esikKod, { dugumler: d, girdi: [{}] })[0].json;
    esit(r.gonderilecek, false); esit(r.yazilsin, false);
    const e = esik({ aylikLimit: 1000, uyarilar: { ay, gonderilen: [] } }, [H(10, 'x')], true);
    esit(e.gonderilecek, true);
    if (!e.text.startsWith('🎯 Bütçe —')) throw new Error(e.text);
  });
}

// ═══ 24 — Abonelik ve düzenli ödemeler ═══
console.log('24 — Abonelik ve düzenli ödemeler');
{
  const d24 = wf('24-abonelik-takibi.json');
  const istekKod = kodu(d24, 'İsteği Al (Abonelik)');
  const islemKod = kodu(d24, 'İşlemi Uygula (Abonelik)');
  const sabahKod = kodu(d24, 'Yaklaşan Ödemeleri Bul');
  const islem = (metin, abonelikler, ek = {}) => {
    const d = {
      'İsteği Al (Abonelik)': [calistir(istekKod, { girdi: [{ chat_id: 42, metin }] })[0].json],
      'Abonelikleri Oku': [ek.yok ? { error: { message: 'ENOENT: no such file' } } : {}],
      'Abonelikleri Çıkar': [ek.bozuk ? { error: { message: 'Unexpected token' } } : {}],
    };
    return calistir(islemKod, { dugumler: d, girdi: [{ data: { abonelikler } }] })[0].json;
  };
  const sabah = (abonelikler, elle) => {
    const d = { 'Abonelikleri Oku (Sabah)': [{}], 'Abonelikleri Çıkar (Sabah)': [{}] };
    if (elle) d['Elle Test Et (Abonelik)'] = [{}];
    return calistir(sabahKod, { dugumler: d, girdi: [{ data: { abonelikler } }] })[0].json;
  };
  const A = (id, gun, ek = {}) => ({ id, ad: 'Abonelik ' + id, tutar: 100, periyot: 'aylik', gun, ...ek });

  dene('ekle: aylık, yıllık, adında sayı olan, "TL" yazılan', () => {
    const a = islem('ekle Netflix 229,99 15', []).abonelikler[0];
    esit(a.ad, 'Netflix'); esit(a.tutar, 229.99); esit(a.periyot, 'aylik'); esit(a.gun, 15);
    const y = islem('ekle Alan adı 450 yillik 14.03', []).abonelikler[0];
    esit(y.ad, 'Alan adı'); esit(y.periyot, 'yillik'); esit(y.gun, 14); esit(y.ay, 3);
    esit(islem('ekle Netflix 4K 229 15', []).abonelikler[0].ad, 'Netflix 4K');
    esit(islem('ekle Kira 15.000 TL 1', []).abonelikler[0].tutar, 15000);
  });
  dene('ekle: hatalı biçim → kullanım, yazma yok', () => {
    for (const m of ['ekle Netflix', 'ekle Netflix abc 15', 'ekle X 100 32', 'ekle X 100 yillik 31.13']) {
      const r = islem(m, []);
      esit(r.hata, true, m); esit(r.yazilsin, false, m);
    }
  });
  dene('dosya yokken ekle → #1; BOZUK dosyada durur', () => {
    const r = islem('ekle Spotify 59,99 1', [], { yok: true });
    esit(r.abonelikler.length, 1); esit(r.abonelikler[0].id, 1); esit(r.yazilsin, true);
    let attı = false;
    try { islem('ekle x 1 1', [], { bozuk: true }); } catch (e) { attı = /abonelikler\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  dene('ayın 31\'i: Şubat\'ta 28, artık yılda 29, ayın 31\'inde bugün', () => {
    sabitZaman('2026-02-10T09:00:00', () => {
      const s = islem('', [A(1, 31)]).sonuc[0];
      esit(s.sonrakiOdeme, '2026-02-28'); esit(s.kalanGun, 18);
    });
    sabitZaman('2028-02-10T09:00:00', () => esit(islem('', [A(1, 31)]).sonuc[0].sonrakiOdeme, '2028-02-29'));
    sabitZaman('2026-01-31T23:00:00', () => esit(islem('', [A(1, 31)]).sonuc[0].kalanGun, 0));
  });
  dene('günü geçen ödeme sonraki aya / sonraki yıla kayar', () => {
    sabitZaman('2026-09-23T09:00:00', () => {
      const r = islem('', [A(1, 15), A(2, 14, { periyot: 'yillik', ay: 3 }), A(3, 1, { periyot: 'yillik', ay: 12 })]);
      esit(r.sonuc[0].sonrakiOdeme, '2026-10-15');
      esit(r.sonuc[1].sonrakiOdeme, '2027-03-14');
      esit(r.sonuc[2].sonrakiOdeme, '2026-12-01');
    });
    sabitZaman('2026-12-20T09:00:00', () => esit(islem('', [A(1, 5)]).sonuc[0].sonrakiOdeme, '2027-01-05'));
  });
  dene('aylık yük: yıllıkların 1/12\'si eklenir, pasifler sayılmaz', () => {
    const r = islem('', [A(1, 1), A(2, 1, { tutar: 1200, periyot: 'yillik', ay: 5 }), A(3, 1, { aktif: false })]);
    esit(r.aylikYuk, 200);
    if (!r.mesaj.includes('aylık yük 200 TL (yıllık 2.400 TL)')) throw new Error(r.mesaj);
  });
  dene('sil', () => {
    const r = islem('sil 2', [A(1, 1), A(2, 1)]);
    esit(r.abonelikler.map((a) => a.id).join(), '1'); esit(r.yazilsin, true);
    esit(islem('sil 9', [A(1, 1)]).hata, true);
  });
  dene('sabah: "onceden" penceresindekiler bir kez; bugün olan öne', () => {
    sabitZaman('2026-09-13T09:30:00', () => {
      const liste = [A(1, 15), A(2, 13), A(3, 20), A(4, 14, { aktif: false })];
      const r = sabah(liste);
      esit(r.gonderilecek, true);
      const satirlar = r.text.split('\n');
      if (!satirlar[1].startsWith('💳 Bugün: Abonelik 2')) throw new Error(r.text);
      if (!r.text.includes('⏰ 2 gün sonra (15 Eylül): Abonelik 1')) throw new Error(r.text);
      if (r.text.includes('Abonelik 3') || r.text.includes('Abonelik 4')) throw new Error('pencere dışı/pasif gönderildi');
      if (!r.text.includes('Toplam: 200 TL')) throw new Error(r.text);
      const isaretli = r.govde.abonelikler;
      esit(isaretli[0].sonHatirlatilan, '2026-09-15'); esit(isaretli[1].sonHatirlatilan, '2026-09-13');
      esit(sabah(isaretli).gonderilecek, false, 'ikinci kez gönderildi');
      esit(sabah(isaretli, true).gonderilecek, true, 'elle test göndermeli');
    });
  });
  dene('sabah: gelecek ayın ödemesi için yeniden hatırlatılır', () => {
    const r = sabitZaman('2026-10-13T09:30:00', () => sabah([A(1, 15, { sonHatirlatilan: '2026-09-15' })]));
    esit(r.gonderilecek, true); esit(r.govde.abonelikler[0].sonHatirlatilan, '2026-10-15');
  });
}

// ═══ 25 — Önemli tarihler ═══
console.log('25 — Önemli tarihler');
{
  const d25 = wf('25-onemli-tarihler.json');
  const istekKod = kodu(d25, 'İsteği Al (Tarih)');
  const islemKod = kodu(d25, 'İşlemi Uygula (Tarih)');
  const sabahKod = kodu(d25, 'Yaklaşan Tarihleri Bul');
  const islem = (metin, tarihler, ek = {}) => {
    const d = {
      'İsteği Al (Tarih)': [calistir(istekKod, { girdi: [{ chat_id: 42, metin }] })[0].json],
      'Tarihleri Oku': [ek.yok ? { error: { message: 'ENOENT: no such file' } } : {}],
      'Tarihleri Çıkar': [ek.bozuk ? { error: { message: 'Unexpected token' } } : {}],
    };
    return calistir(islemKod, { dugumler: d, girdi: [{ data: { tarihler } }] })[0].json;
  };
  const sabah = (tarihler, elle) => {
    const d = { 'Tarihleri Oku (Sabah)': [{}], 'Tarihleri Çıkar (Sabah)': [{}] };
    if (elle) d['Elle Test Et (Tarih)'] = [{}];
    return calistir(sabahKod, { dugumler: d, girdi: [{ data: { tarihler } }] })[0].json;
  };
  const T = (id, tarih, ad, tur = 'dogumgunu', ek = {}) => ({ id, ad, tarih, tur, ...ek });

  dene('ekle: yıllı doğum günü → tür ve yaş; yılsız yıl dönümü', () => {
    sabitZaman('2026-09-23T10:00:00', () => {
      const r = islem('ekle 14.03.1964 Annemin doğum günü', [], { yok: true });
      const t = r.tarihler[0];
      esit(t.tarih, '1964-03-14'); esit(t.tur, 'dogumgunu'); esit(t.id, 1); esit(r.yazilsin, true);
      if (!r.mesaj.includes('63 yaşına giriyor')) throw new Error(r.mesaj);
      const y = islem('ekle 02.06 Evlilik yıl dönümü', []).tarihler[0];
      esit(y.tarih, '--06-02'); esit(y.tur, 'yildonumu');
      esit(islem('ekle 1.1 Sınav', []).tarihler[0].tur, 'diger');
    });
  });
  dene('ekle: geçersiz tarih ve gelecek yıl reddedilir', () => {
    for (const m of ['ekle 31.02 x', 'ekle 29.02.1990 x', 'ekle 10.13 x', 'ekle 14.03', 'ekle 01.01.2999 x']) {
      const r = islem(m, []);
      esit(r.hata, true, m); esit(r.yazilsin, false, m);
    }
    esit(islem('ekle 29.02 Artık gün', []).hata, false, 'yılsız 29 Şubat geçerli olmalı');
  });
  dene('tarihler.json BOZUK → durur', () => {
    let attı = false;
    try { islem('ekle 1.1 x', [], { bozuk: true }); } catch (e) { attı = /tarihler\.json okunamadı/.test(e.message); }
    if (!attı) throw new Error('bozuk dosyada durmadı');
  });
  dene('liste: yakından uzağa sıralı, geçen tarih gelecek yıla kayar', () => {
    sabitZaman('2026-09-23T10:00:00', () => {
      const r = islem('', [T(1, '1964-03-14', 'Annem'), T(2, '--09-30', 'Yıl dönümü', 'yildonumu'), T(3, '2020-09-23', 'Kızım')]);
      const s = r.mesaj.split('\n');
      if (!s[1].includes('#3 Kızım') || !s[1].includes('bugün, 6 yaşına giriyor')) throw new Error(r.mesaj);
      if (!s[2].includes('#2 Yıl dönümü — 30 Eylül (7 gün)')) throw new Error(r.mesaj);
      if (!s[3].includes('14 Mart (172 gün, 63 yaşına giriyor)')) throw new Error(r.mesaj);
      esit(r.sonuc[0].siradaki, '2027-03-14');
    });
  });
  dene('29 Şubat: artık olmayan yılda 28 Şubat', () => {
    sabitZaman('2027-02-20T10:00:00', () => esit(islem('', [T(1, '2000-02-29', 'Artık')]).sonuc[0].siradaki, '2027-02-28'));
    sabitZaman('2028-02-20T10:00:00', () => esit(islem('', [T(1, '2000-02-29', 'Artık')]).sonuc[0].siradaki, '2028-02-29'));
  });
  dene('sil', () => {
    const r = islem('sil 1', [T(1, '--01-01', 'a'), T(2, '--01-02', 'b')]);
    esit(r.tarihler.length, 1); esit(r.yazilsin, true);
    esit(islem('sil 7', [T(1, '--01-01', 'a')]).hata, true);
  });
  dene('sabah: gününde, 7 ve 1 gün önce; arada sessiz', () => {
    sabitZaman('2026-09-23T08:30:00', () => {
      const r = sabah([T(1, '1964-09-23', 'Annemin doğum günü'), T(2, '--09-30', 'Evlilik yıl dönümü', 'yildonumu'),
                       T(3, '--09-24', 'Sınav', 'diger'), T(4, '--09-26', 'Arada')]);
      esit(r.gonderilecek, true);
      const s = r.text.split('\n');
      esit(s[0], '🎂 Bugün: Annemin doğum günü — 62 yaşına giriyor!');
      esit(s[1], '📅 Yarın: Sınav');
      esit(s[2], '💍 7 gün sonra (30 Eylül): Evlilik yıl dönümü');
      if (r.text.includes('Arada')) throw new Error('3 gün kala bildirilmemeli');
      esit(r.govde.tarihler[0].sonBildirim, '2026-09-23|0');
      esit(sabah(r.govde.tarihler).gonderilecek, false, 'aynı gün ikinci kez');
      esit(sabah(r.govde.tarihler, true).gonderilecek, true, 'elle test');
    });
  });
  dene('sabah: kişiye özel "onceden" listesi', () => {
    sabitZaman('2026-09-23T08:30:00', () => {
      esit(sabah([T(1, '--10-07', 'x', 'diger', { onceden: [14] })]).gonderilecek, true);
      esit(sabah([T(1, '--09-30', 'x', 'diger', { onceden: [14] })]).gonderilecek, false);
    });
  });
}

// ═══ 26 — Haftalık rapor ═══
console.log('26 — Haftalık rapor');
{
  const d26 = wf('26-haftalik-rapor.json');
  const kaynakKod = kodu(d26, 'Kaynağı Belirle');
  const raporKod = kodu(d26, 'Raporu Hazırla');
  const ADLAR = { gorevler: 'Görevleri', harcamalar: 'Harcamaları', butce: 'Bütçeyi', aliskanliklar: 'Alışkanlıkları',
                  notlar: 'Notları', abonelikler: 'Abonelikleri', tarihler: 'Tarihleri', servisler: 'Servisleri' };
  // veriler: { gorevler: {...dosya içeriği} | 'yok' | 'bozuk' } — verilmeyen dosya "yok" sayılır.
  const rapor = (veriler, kaynak = { kaynak: 'zaman', chat_id: '' }) => {
    const d = { 'Kaynağı Belirle': [kaynak] };
    for (const [dosya, ad] of Object.entries(ADLAR)) {
      const v = dosya in veriler ? veriler[dosya] : 'yok';
      d[ad + ' Oku (Rapor)'] = [v === 'yok' ? { error: { message: 'ENOENT: no such file' } } : {}];
      d[ad + ' Çıkar (Rapor)'] = [v === 'bozuk' ? { error: { message: 'Unexpected token' } } : v === 'yok' ? {} : { data: v }];
    }
    return calistir(raporKod, { dugumler: d, girdi: [{}] })[0].json;
  };
  const once = (gun) => new Date(Date.now() - gun * 86400000).toISOString();

  dene('kaynak: webhook, bot ve zamanlama ayırt edilir', () => {
    esit(calistir(kaynakKod, { girdi: [{ query: {}, headers: {} }] })[0].json.kaynak, 'webhook');
    const b = calistir(kaynakKod, { girdi: [{ chat_id: 42 }] })[0].json;
    esit(b.kaynak, 'bot'); esit(b.chat_id, '42');
    esit(calistir(kaynakKod, { girdi: [{}] })[0].json.kaynak, 'zaman');
  });
  dene('hiç dosya yok → "raporlanacak veri yok", hata yok', () => {
    const r = rapor({});
    if (!r.text.includes('Raporlanacak veri yok')) throw new Error(r.text);
    esit(r.bolumler.length, 0);
  });
  dene('görevler: bu hafta biten/eklenen, eski bitenler sayılmaz', () => {
    const r = rapor({ gorevler: { gorevler: [
      { id: 1, baslik: 'Rapor yaz', durum: 'tamam', tamamlanma: once(2), olusturulma: once(3) },
      { id: 2, baslik: 'Eski iş', durum: 'tamam', tamamlanma: once(20), olusturulma: once(30) },
      { id: 3, baslik: 'Açık iş', durum: 'acik', olusturulma: once(1) }] } });
    const g = r.bolumler.find((b) => b.baslik === '✅ Görevler');
    esit(g.satirlar[0], '1 tamamlandı · 2 eklendi · 1 açık');
    esit(g.satirlar[1], '✓ Rapor yaz');
  });
  dene('harcama: toplam, geçen haftaya göre değişim, en büyük 3', () => {
    const H = (t, g, konu) => ({ tarih: once(g), tutar: t, konu, paraBirimi: 'TL' });
    const r = rapor({ harcamalar: { harcamalar: [H(100, 1, 'a'), H(500, 2, 'b'), H(50, 3, 'c'), H(10, 4, 'd'), H(400, 10, 'eski')] } });
    const h = r.bolumler.find((b) => b.baslik === '💸 Harcama').satirlar;
    esit(h[0], '660 TL, 4 kayıt (geçen hafta 400 TL, ▲ %65)');
    esit(h[1], '• 500 TL — b'); esit(h.length, 4);
  });
  dene('bütçe: bu ayın limit yüzdesi', () => {
    const r = rapor({ harcamalar: { harcamalar: [{ tarih: new Date().toISOString(), tutar: 850 }] }, butce: { aylikLimit: 1000 } });
    const b = r.bolumler.find((x) => x.baslik === '🎯 Bütçe');
    if (!b.satirlar[0].startsWith('🟠 Bu ay %85 — 850 TL / 1.000 TL')) throw new Error(b.satirlar[0]);
  });
  dene('alışkanlık: 7 günde kaç gün ve seri', () => {
    const iki = (n) => String(n).padStart(2, '0');
    const gun = (f) => { const d = new Date(); d.setDate(d.getDate() - f); return d.getFullYear() + '-' + iki(d.getMonth() + 1) + '-' + iki(d.getDate()); };
    const r = rapor({ aliskanliklar: { aliskanliklar: [
      { id: 1, ad: 'Su', gunler: [0, 1, 2, 3, 4, 5, 6].map(gun) },
      { id: 2, ad: 'Kitap', gunler: [1, 2, 5].map(gun) }] } });
    const a = r.bolumler.find((x) => x.baslik === '🔥 Alışkanlık').satirlar;
    esit(a[0], '🏆 Su: 7/7 · 🔥7'); esit(a[1], '• Kitap: 3/7 · 🔥2');
  });
  dene('önümüzdeki 7 gün: hatırlatma, ödeme, doğum günü tarih sırasıyla', () => {
    sabitZaman('2026-09-20T20:00:00', () => {
      const r = rapor({
        notlar: { notlar: [{ id: 1, metin: 'Dişçi', hatirlat: '2026-09-22T10:00:00', durum: 'acik' },
                           { id: 2, metin: 'Gitti', hatirlat: '2026-09-21T10:00:00', durum: 'gonderildi' },
                           { id: 3, metin: 'Uzak', hatirlat: '2026-10-20T10:00:00', durum: 'acik' }] },
        abonelikler: { abonelikler: [{ id: 1, ad: 'Kira', tutar: 15000, periyot: 'aylik', gun: 1 },
                                     { id: 2, ad: 'Netflix', tutar: 230, periyot: 'aylik', gun: 25 }] },
        tarihler: { tarihler: [{ id: 1, ad: 'Annem', tarih: '1964-09-21', tur: 'dogumgunu' }] },
      });
      const y = r.bolumler.find((x) => x.baslik === '📅 Önümüzdeki 7 gün').satirlar;
      esit(y.length, 3, JSON.stringify(y));
      if (!y[0].includes('🎂 Annem (62 yaş)')) throw new Error(y[0]);
      if (!y[1].includes('⏰ Dişçi')) throw new Error(y[1]);
      if (!y[2].includes('💳 Netflix — 230 TL')) throw new Error(y[2]);
    });
  });
  dene('bozuk dosya raporu durdurmaz, bölümde uyarı olur; kapalı servis listelenir', () => {
    const r = rapor({ gorevler: 'bozuk', servisler: { servisler: [{ ad: 'API', sonDurum: 'kapali', sonHata: 'HTTP 500' }, { ad: 'Site', sonDurum: 'ayakta' }] } });
    const g = r.bolumler.find((x) => x.baslik === '✅ Görevler');
    if (!g.satirlar[0].includes('gorevler.json okunamadı')) throw new Error(g.satirlar[0]);
    const s = r.bolumler.find((x) => x.baslik === '🩺 Servisler').satirlar;
    esit(s.join(), '🔴 API — HTTP 500');
  });
}

// ═══ 27 — Canlı hata analisti ═══
console.log('27 — Canlı hata analisti');
{
  const d27 = wf('27-canli-hata-analisti.json');
  const cevir = kodu(d27, 'Webhook Olayını Çevir');
  const esleKod = kodu(d27, 'Olayları Eşle');
  const analizKod = kodu(d27, 'Analiz Edilecekler');
  const isleKod = kodu(d27, 'Analizi İşle');
  const komutKod = kodu(d27, 'Olay Komutunu İşle');
  const apiKod = kodu(d27, 'API Yanıtını Hazırla');
  const sentryKod = kodu(d27, "Sentry'yi Olaya Çevir");

  const gelen = (body, env = {}, headers = {}) =>
    calistir(cevir, { girdi: [{ body, headers, query: {} }], env })[0].json;
  // Webhook → Eşle → (AI) → İşle zincirini tek çağrıda çalıştırır.
  const tur = (girdi, kayit, { ai = null, env = {} } = {}) => {
    const okuma = kayit === undefined
      ? { 'Olayları Oku': [{ error: { message: 'ENOENT: no such file' } }], 'Olayları Çıkar': [{ error: { message: 'ENOENT' } }] }
      : { 'Olayları Oku': [{}], 'Olayları Çıkar': [{ data: kayit }] };
    const es = calistir(esleKod, { dugumler: { 'Gelenleri Topla': [girdi], ...okuma }, girdi: [okuma['Olayları Çıkar'][0]], env })[0].json;
    const istekler = calistir(analizKod, { girdi: [es], env }).map((x) => x.json);
    const yanitlar = istekler[0].bos ? [istekler[0]] : istekler.map((x) => (ai ? ai(x) : { error: { message: 'connect ECONNREFUSED' } }));
    const son = calistir(isleKod, { dugumler: { 'Olayları Eşle': [es], 'Analiz Edilecekler': istekler }, girdi: yanitlar, env })[0].json;
    return { es, istekler, son };
  };
  const aiCevap = (o) => () => ({ message: { content: JSON.stringify(o) } });
  const yigin = 'TypeError: Cannot read properties of undefined (reading \'id\')\n' +
    '    at getUser (/app/src/api/user.js:42:17)\n' +
    '    at Layer.handle (/app/node_modules/express/lib/router/layer.js:95:5)\n' +
    '    at next (node:internal/process/task_queues:95:5)';

  dene('kendi biçimimiz: alanlar okunur, kütüphane satırları ayıklanır', () => {
    const g = gelen({ proje: 'web', ortam: 'prod', mesaj: 'TypeError: x', yigin });
    esit(g.olaylar.length, 1); esit(g.olaylar[0].proje, 'web');
    const { es } = tur(g);
    const o = es.durum.olaylar[0];
    esit(o.id, 1); esit(o.seviye, 'hata');
    if (o.yigin.includes('node_modules') || o.yigin.includes('node:internal')) throw new Error('gürültü kalmış: ' + o.yigin);
    if (!o.yigin.includes('user.js:42')) throw new Error('uygulama satırı yok');
    esit(es.bildirimler.length, 1); esit(es.bildirimler[0].tur, 'yeni');
    esit(es.analizler.join(), '1'); esit(es.yazilsin, true);
  });
  dene('İngilizce alanlar, error nesnesi ve dizi gövde', () => {
    const g = gelen([{ project: 'api', level: 'fatal', error: { name: 'DbError', message: 'conn lost', stack: 'DbError: conn lost\n  at q (/srv/db.py:3)' } }, { message: '' }]);
    esit(g.olaylar.length, 1, 'boş kayıt atılmalı');
    esit(g.olaylar[0].baslik, 'DbError'); esit(g.olaylar[0].mesaj, 'conn lost');
    const { es } = tur(g);
    esit(es.durum.olaylar[0].seviye, 'kritik');
  });
  dene('aynı hata farklı sayılarla → tek kayıt, sayaç artar, ikinci bildirim yok', () => {
    const ilk = tur(gelen({ proje: 'web', mesaj: 'User 12 not found', yigin: 'E\n  at f (/a.js:1:2)' }));
    const ikinci = tur(gelen({ proje: 'web', mesaj: 'User 98 not found', yigin: 'E\n  at f (/a.js:7:9)' }), ilk.son.durum);
    esit(ikinci.es.durum.olaylar.length, 1); esit(ikinci.es.durum.olaylar[0].sayi, 2);
    esit(ikinci.es.bildirimler.length, 0); esit(ikinci.son.gonderilecek, false);
  });
  dene('10. tekrarda 📈 bir kez, 11.de sessiz', () => {
    let k = tur(gelen({ proje: 'web', mesaj: 'boom' })).son.durum;
    let son;
    for (let i = 2; i <= 11; i++) {
      son = tur(gelen({ proje: 'web', mesaj: 'boom' }), k);
      k = son.son.durum;
      if (i === 10) { esit(son.es.bildirimler.length, 1, '10'); esit(son.es.bildirimler[0].tur, 'artis'); }
      if (i === 11) esit(son.es.bildirimler.length, 0, '11');
    }
  });
  dene('yerel AI analizi bildirime ve olaya işlenir, istem saklanır', () => {
    const r = tur(gelen({ proje: 'web', mesaj: 'TypeError: x', yigin }), undefined,
      { ai: aiCevap({ ciddiyet: 'yuksek', ozet: 'Kullanıcı yokken id okunuyor', neden: 'null kontrolü yok', oneri: 'user.js:42' }) });
    esit(r.istekler[0].mesajlar[0].role, 'system');
    const o = r.son.durum.olaylar[0];
    esit(o.analiz.ciddiyet, 'yüksek'); esit(o.analizBekliyor, false);
    if (!Array.isArray(o.istem) || o.istem.length !== 2) throw new Error('istem saklanmadı');
    const t = r.son.text;
    if (!t.includes('🚨 Yeni hata · web · #1')) throw new Error(t);
    if (!t.includes('🤖 [yüksek] Kullanıcı yokken id okunuyor')) throw new Error(t);
    if (!t.includes('📍') || !t.includes('/olaykapat 1')) throw new Error(t);
  });
  dene('Ollama kapalı → bildirim yine gider, ikinci denemeden sonra kuyruktan çıkar', () => {
    const r1 = tur(gelen({ proje: 'web', mesaj: 'boom' }));
    esit(r1.son.gonderilecek, true);
    if (!r1.son.text.includes('Analiz sırada') || !r1.son.text.includes('ulaşılamadı')) throw new Error(r1.son.text);
    esit(r1.son.durum.olaylar[0].analizBekliyor, true);
    const r2 = tur({ webhooktan: false, olaylar: [] }, r1.son.durum);
    esit(r2.es.analizler.join(), '1', 'ikinci deneme');
    esit(r2.son.durum.olaylar[0].analizBekliyor, false);
    esit(r2.son.gonderilecek, false, 'ikinci denemede tekrar bildirim');
  });
  dene('AI\'nın bozuk JSON\'u analiz sayılmaz', () => {
    const r = tur(gelen({ proje: 'web', mesaj: 'boom' }), undefined, { ai: () => ({ message: { content: 'üzgünüm' } }) });
    esit(r.son.durum.olaylar[0].analiz, null);
  });
  dene('OLAY_AI=0 → analiz yok, bildirim var', () => {
    const r = tur(gelen({ proje: 'web', mesaj: 'boom' }), undefined, { env: { OLAY_AI: '0' } });
    esit(r.istekler[0].bos, true); esit(r.son.gonderilecek, true);
    esit(r.son.durum.olaylar[0].analizBekliyor, false);
  });
  dene('WEBHOOK_ANAHTARI yanlış → 401, dosyaya yazılmaz', () => {
    const g = gelen({ mesaj: 'x' }, { WEBHOOK_ANAHTARI: 'gizli' }, { 'x-webhook-anahtari': 'yanlis' });
    esit(g.yetkisiz, true);
    const { es } = tur(g, { olaylar: [] }, { env: { WEBHOOK_ANAHTARI: 'gizli' } });
    esit(es.yanitKodu, 401); esit(es.yazilsin, false);
    esit(gelen({ mesaj: 'x' }, { WEBHOOK_ANAHTARI: 'gizli' }, { 'x-webhook-anahtari': 'gizli' }).yetkisiz, false);
  });
  dene('n8n 2.x: dosya yok (boş okuma + "binary yok") → boş listeyle devam', () => {
    const es = calistir(esleKod, { dugumler: { 'Gelenleri Topla': [gelen({ proje: 'web', mesaj: 'x' })], 'Olayları Oku': [{}],
      'Olayları Çıkar': [{ error: "This operation expects the node's input data to contain a binary file 'data', but none was found [item 0]" }] }, girdi: [{}] })[0].json;
    esit(es.durum.olaylar.length, 1); esit(es.yazilsin, true);
  });
  dene('olaylar.json bozuk → durur (üzerine yazmaz)', () => {
    let atti = false;
    try {
      calistir(esleKod, { dugumler: { 'Gelenleri Topla': [gelen({ mesaj: 'x' })], 'Olayları Oku': [{}],
        'Olayları Çıkar': [{ error: { message: 'Unexpected token' } }] }, girdi: [{}] });
    } catch (e) { atti = /olaylar\.json okunamadı/.test(e.message); }
    if (!atti) throw new Error('durmadı');
  });
  dene('Alertmanager: firing → yeni, resolved → ✅ kapalı, tekrar firing → 🔁', () => {
    const uyari = (status) => ({ receiver: 'n8n', alerts: [{ status, fingerprint: 'abc', labels: { alertname: 'HighLatency', severity: 'critical', job: 'api' }, annotations: { summary: 'p99 > 2s' } }] });
    const a = tur(gelen(uyari('firing')));
    esit(a.es.durum.olaylar[0].iz, 'alert:abc'); esit(a.es.durum.olaylar[0].seviye, 'kritik');
    const b = tur(gelen(uyari('resolved')), a.son.durum);
    esit(b.es.durum.olaylar[0].durum, 'kapali'); esit(b.es.bildirimler[0].tur, 'cozuldu');
    if (!b.son.text.includes('✅ Çözüldü')) throw new Error(b.son.text);
    const c = tur(gelen(uyari('firing')), b.son.durum);
    esit(c.es.durum.olaylar[0].durum, 'acik'); esit(c.es.bildirimler[0].tur, 'geri');
  });
  dene('Sentry webhook (issue ve eski eklenti) tanınır', () => {
    const i = gelen({ action: 'created', data: { issue: { id: '77', title: 'ZeroDivisionError', level: 'error', project: { slug: 'odeme' }, metadata: { type: 'ZeroDivisionError', value: 'division by zero' }, culprit: 'hesapla in fiyat.py', web_url: 'https://sentry.io/i/77' } } });
    esit(i.olaylar[0].iz, 'sentry:77'); esit(i.olaylar[0].proje, 'odeme');
    const e = gelen({ id: '88', project_slug: 'web', url: 'https://s/88', event: { level: 'error', title: 'KeyError', exception: { values: [{ type: 'KeyError', value: "'x'", stacktrace: { frames: [
      { filename: 'django/core.py', function: 'run', lineno: 1, in_app: false }, { filename: 'app/views.py', function: 'liste', lineno: 12, in_app: true }] } }] } } });
    esit(e.olaylar[0].iz, 'sentry:88');
    if (!e.olaylar[0].yigin.includes('liste (app/views.py:12)') || e.olaylar[0].yigin.includes('django')) throw new Error(e.olaylar[0].yigin);
  });
  dene('Sentry yoklaması: ilk tur sessiz, sonra yalnızca yeni/artan sorun bildirilir', () => {
    const kaynak = [{ ad: 'web', org: 'o', proje: 'web', adres: 'https://sentry.io', sorgu: 'q' }];
    const sorun = (id, count) => ({ id, title: 'Err ' + id, level: 'error', count: String(count), permalink: 'https://s/' + id, metadata: {} });
    const yokla = (body) => calistir(sentryKod, { dugumler: { 'Sentry Kaynaklarını Listele': kaynak }, girdi: [{ statusCode: 200, body }] })[0].json;
    const t1 = tur(yokla([sorun('1', 50), sorun('2', 3)]));
    esit(t1.es.durum.olaylar.length, 2); esit(t1.es.bildirimler.length, 0, 'ilk tur');
    esit(t1.es.durum.tanisilanKaynaklar.join(), 'sentry:web');
    const t2 = tur(yokla([sorun('1', 50), sorun('2', 3), sorun('3', 1)]), t1.son.durum);
    esit(t2.es.bildirimler.map((b) => b.tur + b.id).join(), 'yeni3');
    esit(t2.es.durum.olaylar.find((o) => o.id === 1).sayi, 50, 'değişmeyen sorun');
    const t3 = tur(yokla([sorun('1', 120)]), t2.son.durum);
    esit(t3.es.bildirimler.map((b) => b.tur + b.id).join(), 'artis1');
  });
  dene('Sentry kaynağı 401 → bir kez uyarı, düzelince bir kez haber', () => {
    const kaynak = [{ ad: 'web', org: 'o', proje: 'web', adres: 'https://sentry.io', sorgu: 'q' }];
    const yokla = (r) => calistir(sentryKod, { dugumler: { 'Sentry Kaynaklarını Listele': kaynak }, girdi: [r] })[0].json;
    const a = tur(yokla({ statusCode: 401, body: { detail: 'x' } }));
    esit(a.es.bildirimler[0].tur, 'kaynakHatasi');
    if (!a.son.text.includes('SENTRY_TOKEN')) throw new Error(a.son.text);
    const b = tur(yokla({ statusCode: 401, body: {} }), a.son.durum);
    esit(b.es.bildirimler.length, 0, 'tekrar uyarı');
    const c = tur(yokla({ statusCode: 200, body: [] }), b.son.durum);
    esit(c.es.bildirimler[0].tur, 'kaynakDuzeldi');
  });

  // Komutlar
  const komut = (metin, kayit, egitim) => calistir(komutKod, { dugumler: {
    "Workflow 05'ten Çağrı (Olay)": [{ chat_id: 42, metin }],
    'Olayları Oku (Komut)': [{}], 'Olayları Çıkar (Komut)': [{ data: kayit }],
    'Eğitimi Oku': [egitim ? {} : { error: { message: 'ENOENT' } }], 'Eğitimi Çıkar': [egitim ? { data: egitim } : { error: { message: 'ENOENT' } }],
  }, girdi: [egitim ? { data: egitim } : {}] })[0].json;
  const analizli = tur(gelen({ proje: 'web', ortam: 'prod', mesaj: 'TypeError: x', yigin }), undefined,
    { ai: aiCevap({ ciddiyet: 'kritik', ozet: 'id okunuyor', neden: 'null', oneri: 'kontrol ekle' }) }).son.durum;

  dene('/olaylar listeler, /olay 1 kartı verir (yığın + ön analiz + istenen)', () => {
    const l = komut('', analizli);
    if (!l.mesajlar[0].includes('#1 web')) throw new Error(l.mesajlar[0]);
    const k = komut('1', analizli).mesajlar[0];
    for (const parca of ['# Canlı hata #1', 'user.js:42', 'ön analizi (doğrulanmadı)', '## İstenen']) {
      if (!k.includes(parca)) throw new Error('kartta yok: ' + parca);
    }
    if (k.length > 3000) throw new Error('kart çok uzun: ' + k.length);
  });
  dene('API kartı Telegram kartıyla aynı', () => {
    const a = calistir(apiKod, { dugumler: { 'Olaylar (Webhook GET)': [{ query: { id: '1' }, headers: {} }],
      'Olayları Oku (API)': [{}], 'Olayları Çıkar (API)': [{ data: analizli }] }, girdi: [{ data: analizli }] })[0].json;
    esit(a.kod, 200); esit(a.yanit.kart, komut('1', analizli).mesajlar[0]);
    const l = calistir(apiKod, { dugumler: { 'Olaylar (Webhook GET)': [{ query: {}, headers: {} }],
      'Olayları Oku (API)': [{}], 'Olayları Çıkar (API)': [{ data: analizli }] }, girdi: [{ data: analizli }] })[0].json;
    esit(l.yanit.olaylar.length, 1);
  });
  dene('/olaykapat notla → kapalı + eğitim örneği (veri_hazirla biçimi)', () => {
    const r = komut('kapat 1 neden: oturum süresi dolmuş; çözüm: yenileme eklendi', analizli, { ornekler: [] });
    esit(r.durum.olaylar[0].durum, 'kapali'); esit(r.yazilsin, true); esit(r.egitimYazilsin, true);
    const ornek = r.egitim.ornekler[0];
    esit(ornek.messages.length, 3); esit(ornek.messages[2].role, 'assistant');
    const a = JSON.parse(ornek.messages[2].content);
    esit(a.neden, 'oturum süresi dolmuş'); esit(a.oneri, 'yenileme eklendi'); esit(a.ciddiyet, 'kritik');
    if (!r.mesajlar[0].includes('🎓')) throw new Error(r.mesajlar[0]);
  });
  dene('/olaykapat notsuz → eğitim verisi yazılmaz, ipucu verilir', () => {
    const r = komut('kapat 1', analizli);
    esit(r.egitimYazilsin, false);
    if (!r.mesajlar[0].includes('neden: …')) throw new Error(r.mesajlar[0]);
  });
  dene('/olaysessiz → sessiz olay sayılır ama bildirilmez', () => {
    const r = komut('sessiz 1', analizli);
    esit(r.durum.olaylar[0].durum, 'sessiz');
    const t = tur(gelen({ proje: 'web', ortam: 'prod', mesaj: 'TypeError: x', yigin }), r.durum);
    esit(t.es.durum.olaylar[0].sayi, 2); esit(t.es.bildirimler.length, 0);
  });
  dene('/olaykuyruk → workflow 28\'e kart gider; olmayan numara uyarı', () => {
    const r = komut('kuyruk 1', analizli);
    esit(r.kuyruga.islem, 'ekle'); esit(r.kuyruga.proje, 'web'); esit(r.kuyruga.kaynak, 'olay#1');
    if (!r.kuyruga.kart.includes('# Canlı hata #1')) throw new Error('kart yok');
    if (!komut('kapat 9', analizli).mesajlar[0].includes('#9 numaralı olay yok')) throw new Error('uyarı yok');
  });
  dene('eğitim dosyası bozuk → durur', () => {
    let atti = false;
    try {
      calistir(komutKod, { dugumler: { "Workflow 05'ten Çağrı (Olay)": [{ chat_id: 1, metin: 'kapat 1 x' }],
        'Olayları Oku (Komut)': [{}], 'Olayları Çıkar (Komut)': [{ data: analizli }],
        'Eğitimi Oku': [{}], 'Eğitimi Çıkar': [{ error: { message: 'Unexpected token' } }] }, girdi: [{}] });
    } catch (e) { atti = /egitim-verisi\.json okunamadı/.test(e.message); }
    if (!atti) throw new Error('durmadı');
  });
}

// ═══ 28 — İş kuyruğu ═══
console.log('28 — İş kuyruğu');
{
  const d28 = wf('28-is-kuyrugu.json');
  const alKod = kodu(d28, 'İsteği Al (Kuyruk)');
  const yapKod = kodu(d28, 'İşlemi Yap');
  const planKod = kodu(d28, 'Planlanacak mı?');
  const isleKod = kodu(d28, 'Planı İşle');
  const tgKod = kodu(d28, "Telegram'a mı? (Kuyruk)");
  // turler: Türleri Çıkar düğümünün çıktısı ({data: {kurallar}} ya da {error}); verilmezse dosya yok.
  const calis = (giris, kayit, { ai = null, env = {}, turler } = {}) => {
    const ist = calistir(alKod, { girdi: [giris], env })[0].json;
    const okuma = kayit === undefined
      ? { 'Kuyruğu Oku': [{ error: { message: 'ENOENT' } }], 'Kuyruğu Çıkar': [{ error: { message: 'ENOENT' } }] }
      : { 'Kuyruğu Oku': [{}], 'Kuyruğu Çıkar': [{ data: kayit }] };
    const turDugum = { 'Türleri Oku': [{}],
      'Türleri Çıkar': [turler || { error: { message: "This operation expects the node's input data to contain a binary file" } }] };
    const yap = calistir(yapKod, { dugumler: { 'İsteği Al (Kuyruk)': [ist], ...okuma }, girdi: [turDugum['Türleri Çıkar'][0]], env })[0].json;
    const plan = calistir(planKod, { girdi: [yap], env })[0].json;
    const yanit = plan.bos ? plan : (ai ? ai(plan) : { error: { message: 'ECONNREFUSED' } });
    const son = calistir(isleKod, { dugumler: { 'İşlemi Yap': [yap], ...turDugum }, girdi: [yanit], env })[0].json;
    const tg = calistir(tgKod, { girdi: [son], env: { TELEGRAM_BOT_TOKEN: 't', TELEGRAM_CHAT_ID: '42', ...env } });
    return { ist, yap, plan, son, tg };
  };
  const webhook = (body, headers = {}) => ({ body, headers, query: {} });
  const plan = { baslik: 'Şifremi unuttum bağlantısı', maddeler: ['Giriş sayfasına bağlantı ekle', 'belirsiz: mail şablonu hangisi?'], kabul: ['Bağlantı görünür'] };

  dene('/is proje: metin → AI maddeleri ayrı maddeler olarak plana girer', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'web-app: giriş sayfasına şifremi unuttum ekle' }, undefined,
      { ai: () => ({ message: { content: JSON.stringify(plan) } }) });
    esit(r.plan.mesajlar[1].content, 'giriş sayfasına şifremi unuttum ekle');
    const is = r.son.durum.isler[0];
    esit(is.id, 1); esit(is.proje, 'web-app'); esit(is.durum, 'bekliyor'); esit(r.son.yazilsin, true);
    esit(is.maddeler.length, 2); esit(is.maddeler[1].no, 2); esit(is.maddeler[1].durum, 'bekliyor');
    esit(r.tg.length, 1);
    if (!r.tg[0].json.text.includes('📥 İş #1 [web-app]') || !r.tg[0].json.text.includes('ayrı ve kısa')) throw new Error(r.tg[0].json.text);
  });
  dene('AI yoksa istek olduğu gibi tek madde olarak plana girer', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'README düzelt' });
    esit(r.son.durum.isler[0].maddeler.map((m) => m.metin).join(), 'README düzelt');
    if (!r.son.mesaj.includes('ulaşılamadı')) throw new Error(r.son.mesaj);
  });
  const planli = () => calis({ chat_id: '42', islem: 'is', metin: 'web: üç adım' }, undefined,
    { ai: () => ({ message: { content: JSON.stringify({ baslik: 'Üç adım', maddeler: ['Birinci', 'İkinci', 'Üçüncü'], kabul: ['Testler geçer'] }) } }) }).son.durum;
  dene('madde madde: al yalnızca 1. maddeyi verir; kartta sonraki maddeler "YAPMA" altında', () => {
    const a = calis(webhook({ islem: 'al' }), planli());
    const is = a.son.yanit.is;
    esit(is.id, 1); esit(is.madde, 1); esit(is.toplam, 3);
    if (!is.kart.includes('## Bu oturumda yapılacak TEK madde\n1. Birinci')) throw new Error(is.kart);
    if (!is.kart.includes('## Sonraki maddeler (bu oturumda YAPMA)\n2. İkinci\n3. Üçüncü')) throw new Error(is.kart);
    if (is.kart.includes('Önceki maddeler')) throw new Error('ilk maddede önceki olmamalı');
    const ikinci = calis(webhook({ islem: 'al' }), a.son.durum);
    esit(ikinci.son.yanit.is, null, 'aynı plandan iki madde aynı anda verilmemeli');
  });
  dene('madde bitince özet sonraki maddenin kartına girer; son madde 🏁 ve toplam maliyet', () => {
    let d = planli();
    let tg;
    for (const no of [1, 2, 3]) {
      const a = calis(webhook({ islem: 'al' }), d);
      esit(a.son.yanit.is.madde, no);
      if (no === 2 && !a.son.yanit.is.kart.includes('1. Birinci → login.js değişti')) throw new Error(a.son.yanit.is.kart);
      const s = calis(webhook({ islem: 'sonuc', id: 1, madde: no, basarili: true, ozet: no === 1 ? 'login.js değişti' : 'tamam', maliyet: 0.1, tur: 3 }), a.son.durum);
      d = s.son.durum; tg = s.tg;
      esit(tg.length, 1); esit(tg[0].json.chat_id, '42');
      if (!tg[0].json.text.includes('· ' + no + '/3')) throw new Error(tg[0].json.text);
    }
    esit(d.isler[0].durum, 'bitti'); esit(d.isler[0].maliyet, 0.3);
    if (!tg[0].json.text.includes('🏁 İş #1 tamamlandı (3 madde, toplam 0.30 $)')) throw new Error(tg[0].json.text);
    esit(calis(webhook({ islem: 'al' }), d).son.yanit.is, null);
  });
  dene('limit doldu → madde geri sıraya, aynı madde tekrar verilir', () => {
    const a = calis(webhook({ islem: 'al' }), planli());
    const l = calis(webhook({ islem: 'sonuc', id: 1, madde: 1, basarili: false, limit: true, ozet: 'usage limit' }), a.son.durum);
    esit(l.son.durum.isler[0].maddeler[0].durum, 'bekliyor'); esit(l.son.durum.isler[0].durum, 'bekliyor');
    if (!l.tg[0].json.text.includes('⏸')) throw new Error(l.tg[0].json.text);
    esit(calis(webhook({ islem: 'al' }), l.son.durum).son.yanit.is.madde, 1);
  });
  dene('madde başarısız → plan durur, /isdevam aynı maddeden sürdürür', () => {
    const a = calis(webhook({ islem: 'al' }), planli());
    const f = calis(webhook({ islem: 'sonuc', id: 1, madde: 1, basarili: false, ozet: 'test kırıldı' }), a.son.durum);
    esit(f.son.durum.isler[0].durum, 'durdu');
    if (!f.tg[0].json.text.includes('/isdevam 1')) throw new Error(f.tg[0].json.text);
    esit(calis(webhook({ islem: 'al' }), f.son.durum).son.yanit.is, null, 'durmuş plan verilmemeli');
    const d = calis({ islem: 'devam', chat_id: '42', id: 1 }, f.son.durum);
    esit(d.son.durum.isler[0].durum, 'bekliyor');
    esit(calis(webhook({ islem: 'al' }), d.son.durum).son.yanit.is.madde, 1);
  });
  dene('al → proje süzgeci; hazır kart (ekle) tek oturumda; sonuc → bitti', () => {
    const kayit = { sonId: 2, isler: [
      { id: 1, durum: 'bekliyor', baslik: 'A', proje: 'web', kart: 'K1', chat_id: '42' },
      { id: 2, durum: 'bekliyor', baslik: 'B', proje: 'api', kart: 'K2' }] };
    const a = calis(webhook({ islem: 'al' }), kayit);
    esit(a.son.yanit.is.id, 1); esit(a.son.yanit.is.kart, 'K1'); esit(a.son.durum.isler[0].durum, 'calisiyor'); esit(a.tg.length, 0, 'al bildirmez');
    const p = calis(webhook({ islem: 'al', proje: 'api' }), a.son.durum);
    esit(p.son.yanit.is.id, 2, 'proje süzgeci');
    const s = calis(webhook({ islem: 'sonuc', id: 1, basarili: true, ozet: 'tamam', maliyet: 0.123, tur: 7 }), p.son.durum);
    esit(s.son.durum.isler[0].durum, 'bitti'); esit(s.son.durum.isler[0].maliyet, 0.123);
    if (!s.tg[0].json.text.includes('✅ #1 [web] A') || !s.tg[0].json.text.includes('0.12 $')) throw new Error(s.tg[0].json.text);
  });
  dene('3 saattir çalışan iş tekrar verilmez, hata sayılır', () => {
    const eski = new Date(Date.now() - 4 * 3600 * 1000).toISOString();
    const r = calis(webhook({ islem: 'al' }), { isler: [{ id: 1, durum: 'calisiyor', baslama: eski, baslik: 'A', kart: 'K' }] });
    esit(r.son.durum.isler[0].durum, 'hata'); esit(r.son.yanit.is, null);
  });
  dene('ekle (workflow 27) ve iptal; çalışan iş iptal edilemez', () => {
    const e = calis({ islem: 'ekle', chat_id: '42', baslik: 'Hata #3', proje: 'web', kart: '# Canlı hata #3', kaynak: 'olay#3' });
    esit(e.son.durum.isler[0].kaynak, 'olay#3'); if (!e.tg[0].json.text.includes('📥 Kuyruğa eklendi: #1')) throw new Error(e.tg[0].json.text);
    const i = calis({ islem: 'iptal', chat_id: '42', id: 1 }, e.son.durum);
    esit(i.son.durum.isler[0].durum, 'iptal');
    const c = calis({ islem: 'iptal', chat_id: '42', id: 1 }, { isler: [{ id: 1, durum: 'calisiyor' }] });
    esit(c.son.yazilsin, false);
  });
  dene('WEBHOOK_ANAHTARI: yanlış anahtar 401, Telegram komutu anahtarsız geçer', () => {
    const env = { WEBHOOK_ANAHTARI: 'k' };
    const w = calis(webhook({ islem: 'al' }, { 'x-webhook-anahtari': 'x' }), { isler: [{ id: 1, durum: 'bekliyor', kart: 'K' }] }, { env });
    esit(w.son.yanitKodu, 401); esit(w.son.yazilsin, false);
    const t = calis({ islem: 'liste', chat_id: '42' }, { isler: [] }, { env });
    esit(t.son.yanitKodu, 200);
  });
  dene('is-kuyrugu.json bozuk → durur', () => {
    let atti = false;
    try {
      calistir(yapKod, { dugumler: { 'İsteği Al (Kuyruk)': [{ islem: 'liste' }], 'Kuyruğu Oku': [{}],
        'Kuyruğu Çıkar': [{ error: { message: 'Unexpected token' } }] }, girdi: [{}] });
    } catch (e) { atti = /is-kuyrugu\.json okunamadı/.test(e.message); }
    if (!atti) throw new Error('durmadı');
  });

  // ── İş türü (tur) ve çok ajanlı çalıştırıcı ──
  const ornekTurler = { data: JSON.parse(fs.readFileSync('local-files/turler.ornek.json', 'utf8')) };
  const aiCevap = (o) => () => ({ message: { content: JSON.stringify(o) } });
  const turlu = { baslik: 'Kurulum', maddeler: [
    { metin: "README'ye kurulum bölümü ekle", tur: 'kod' },
    { metin: 'Giriş akışının yapısını belirle', tur: 'plan' },
    { metin: 'Bağlantıyı ekle', tur: 'uydurma' }], kabul: ['README güncel'] };
  dene('tur: /is tur=kucuk-kod proje: … → açık tür model ve kuraldan önce gelir', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'tur=kucuk-kod web-app: README ve giriş' }, undefined,
      { ai: aiCevap(turlu), turler: ornekTurler });
    const is = r.son.durum.isler[0];
    esit(is.proje, 'web-app'); esit(r.plan.mesajlar[1].content, 'README ve giriş');
    esit(is.maddeler.map((m) => m.tur).join(), 'kucuk-kod,kucuk-kod,kucuk-kod');
    esit(is.maddeler[0].tur_kaynagi, 'acik'); esit(is.tur, 'kucuk-kod');
    if (!r.son.mesaj.includes('1. [kucuk-kod] README')) throw new Error(r.son.mesaj);
    esit(r.son.yanit.turler.join(), 'kucuk-kod,kucuk-kod,kucuk-kod');
    esit(calis({ chat_id: '42', islem: 'is', metin: 'tür=plan api: x' }, undefined).son.durum.isler[0].maddeler[0].tur, 'plan', '"tür=" de olmalı');
  });
  dene('tur: geçersiz açık tür → kod + uyarı', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'tur=buyuk web: bir şey yap' }, undefined, { ai: aiCevap(turlu), turler: ornekTurler });
    esit(r.son.durum.isler[0].proje, 'web');
    esit(r.son.durum.isler[0].maddeler.map((m) => m.tur).join(), 'kod,kod,kod');
    if (!r.son.mesaj.includes('Bilinmeyen tür "buyuk"')) throw new Error(r.son.mesaj);
  });
  dene('tur: kural (turler.json) > model > geçersiz → kod', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'web: kurulum' }, undefined, { ai: aiCevap(turlu), turler: ornekTurler });
    const m = r.son.durum.isler[0].maddeler;
    esit(m.map((x) => x.tur).join(), 'kucuk-kod,plan,kod');
    esit(m.map((x) => x.tur_kaynagi).join(), 'kural,model,varsayilan');
    esit(r.son.durum.isler[0].tur, undefined, 'açık tür yoksa plan düzeyinde tür yazılmaz');
  });
  dene('tur: anahtar kelimeler Türkçe karakter / büyük harf bağımsız, sözcük başında', () => {
    const kurallar = { data: { kurallar: [{ tur: 'ozet', kelimeler: ['özetle', 'logs'] }, { tur: 'magaza', kelimeler: ['GOOGLE PLAY'] },
      { tur: 'gecersiz', kelimeler: ['ekle'] }] } };
    const maddeler = ['LOGLARI ÖZETLE', 'Google Play yorumlarına cevap yaz', 'login sayfasını düzelt', 'yeni buton ekle'];
    const r = calis({ chat_id: '42', islem: 'is', metin: 'web: x' }, undefined, { ai: aiCevap({ baslik: 'b', maddeler }), turler: kurallar });
    esit(r.son.durum.isler[0].maddeler.map((x) => x.tur).join(), 'ozet,magaza,kod,kod', '"logs" login\'i, geçersiz kural "ekle"yi tutmamalı');
    const o = calis({ chat_id: '42', islem: 'is', metin: 'web: x' }, undefined, { ai: aiCevap({ baslik: 'b', maddeler: ['Logları özetle'] }), turler: ornekTurler });
    esit(o.son.durum.isler[0].maddeler[0].tur, 'ozet');
  });
  dene('tur: model tür yazmadıysa (eski düz metin) → kod; "turler" dizisi de okunur; AI yoksa kural yine uygulanır', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'web: x' }, undefined, { ai: aiCevap(plan) });
    esit(r.son.durum.isler[0].maddeler.map((m) => m.tur).join(), 'kod,kod');
    const d = calis({ chat_id: '42', islem: 'is', metin: 'web: x' }, undefined, { ai: aiCevap({ baslik: 'b', maddeler: ['A', 'B'], turler: ['arastirma', 'xx'] }) });
    esit(d.son.durum.isler[0].maddeler.map((m) => m.tur).join(), 'arastirma,kod');
    const y = calis({ chat_id: '42', islem: 'is', metin: "web: README'deki yazım hatasını düzelt" }, undefined, { turler: ornekTurler });
    esit(y.son.durum.isler[0].maddeler[0].tur, 'kucuk-kod');
    if (!r.plan.mesajlar[0].content.includes('"kucuk-kod"') || !r.plan.mesajlar[0].content.includes('"magaza"')) throw new Error('istemde türler yok');
  });
  dene('tur: turler.json bozuk → kurallar atlanır, uyarı; iş yine eklenir', () => {
    const r = calis({ chat_id: '42', islem: 'is', metin: 'web: README düzelt' }, undefined, { turler: { error: { message: 'Unexpected token } in JSON' } } });
    esit(r.son.durum.isler[0].maddeler[0].tur, 'kod');
    if (!r.son.mesaj.includes('turler.json okunamadı')) throw new Error(r.son.mesaj);
  });
  dene('al: tur ve kabul döner; eski kayıtlar (tur yok / tur sayısı) kod sayılır', () => {
    const a = calis(webhook({ islem: 'al' }), planli());
    esit(a.son.yanit.is.tur, 'kod'); esit(a.son.yanit.is.kabul.join(), 'Testler geçer');
    if (!a.son.yanit.is.kart.includes('Tür: kod')) throw new Error(a.son.yanit.is.kart);
    const eski = { sonId: 2, isler: [
      { id: 1, durum: 'bitti', baslik: 'Eski', maddeler: [{ no: 1, metin: 'X', durum: 'bitti', tur: 3 }] },
      { id: 2, durum: 'bekliyor', baslik: 'Kart', kart: 'K' }] };
    const k = calis(webhook({ islem: 'al' }), eski);
    esit(k.son.yanit.is.id, 2); esit(k.son.yanit.is.tur, 'kod'); esit(k.son.yanit.is.kabul, undefined, 'kartta kabul yok');
    const l = calis({ islem: 'liste', chat_id: '42' }, eski);
    esit(l.son.yanit.isler.map((x) => x.tur).join(), 'kod,kod');
    const p = calis({ chat_id: '42', islem: 'is', metin: 'tur=ozet web: loglar' }, undefined).son.durum;
    esit(calis(webhook({ islem: 'al' }), p).son.yanit.is.tur, 'ozet');
  });
  const tamSonuc = (ek) => ({ islem: 'sonuc', id: 1, madde: 1, basarili: true, ozet: 'README güncellendi', tur: 'kod', ajan: 'codex',
    yedege_gecildi: true, dal: 'oto/is-1', test: { durum: 'gecti', ozet: '12 test' },
    inceleme: { karar: 'onay', ozet: 'Temiz değişiklik', notlar: [], inceleyen: 'claude', kismi: false }, kullanici_incelemesi: false, ...ek });
  const kucukPlan = () => calis({ chat_id: '42', islem: 'is', metin: 'tur=kucuk-kod web: iki adım' }, undefined,
    { ai: aiCevap({ baslik: 'İki adım', maddeler: ['Birinci', 'İkinci'] }) }).son.durum;
  dene('sonuc: yeni alanlar maddede saklanır; kartta tür, ajan, yedek, test, inceleme, dal, yükseltme', () => {
    const a = calis(webhook({ islem: 'al' }), kucukPlan());
    const s = calis(webhook(tamSonuc()), a.son.durum);
    const m = s.son.durum.isler[0].maddeler[0];
    esit(m.durum, 'bitti'); esit(m.tur, 'kod'); esit(m.ajan, 'codex'); esit(m.yedege_gecildi, true); esit(m.dal, 'oto/is-1');
    esit(m.test.durum, 'gecti'); esit(m.inceleme.inceleyen, 'claude'); esit(s.son.durum.isler[0].dal, 'oto/is-1');
    const t = s.tg[0].json.text;
    for (const p of ['Tür: kod', 'Ajan: codex (yedek ajana geçildi)', 'Test: ✅ geçti', 'İnceleme: 👍 onay (claude) — Temiz değişiklik',
      'Dal: oto/is-1', '🔼 Tür değişti: kucuk-kod → kod']) if (!t.includes(p)) throw new Error(p + ' yok: ' + t);
    esit(s.son.durum.isler[0].maddeler[1].tur, 'kucuk-kod', 'sonraki maddenin türü değişmez');
    const l = calis({ islem: 'liste', chat_id: '42' }, s.son.durum);
    if (!l.son.mesaj.includes('· kucuk-kod · son ajan: codex')) throw new Error(l.son.mesaj);
    esit(l.son.yanit.isler[0].ajan, 'codex');
  });
  dene('sonuc: eski çalıştırıcının sayısal "tur"u tur sayısıdır, türü bozmaz', () => {
    const a = calis(webhook({ islem: 'al' }), kucukPlan());
    const s = calis(webhook({ islem: 'sonuc', id: 1, madde: 1, basarili: true, ozet: 'ok', tur: 7 }), a.son.durum);
    const m = s.son.durum.isler[0].maddeler[0];
    esit(m.tur, 'kucuk-kod'); esit(m.tur_sayisi, 7);
    if (!s.tg[0].json.text.includes('· 7 tur') || s.tg[0].json.text.includes('Ajan:')) throw new Error(s.tg[0].json.text);
  });
  const incelemede = () => {
    const a = calis(webhook({ islem: 'al' }), kucukPlan());
    return calis(webhook(tamSonuc({ basarili: false, kullanici_incelemesi: true,
      inceleme: { karar: 'duzelt', ozet: 'Eksik test', notlar: ['a.js:3 — test yok'], inceleyen: 'claude', kismi: true } })), a.son.durum);
  };
  dene('sonuc kullanici_incelemesi → madde "inceleme", plan durur, Telegram karar sorar', () => {
    const r = incelemede();
    const is = r.son.durum.isler[0];
    esit(is.maddeler[0].durum, 'inceleme'); esit(is.durum, 'inceleme');
    const t = r.tg[0].json.text;
    for (const p of ['🔍', 'kararınızı bekliyor', '/incele 1 onay', '/incele 1 reddet', '/incele 1 duzelt <not>', 'a.js:3 — test yok', 'kısmi inceleme'])
      if (!t.includes(p)) throw new Error(p + ' yok: ' + t);
    esit(calis(webhook({ islem: 'al' }), r.son.durum).son.yanit.is, null, 'incelemedeki plan verilmemeli');
    const l = calis({ islem: 'liste', chat_id: '42' }, r.son.durum);
    if (!l.son.mesaj.includes('🔍 #1') || !l.son.mesaj.includes('/incele <no>')) throw new Error(l.son.mesaj);
    const d = calis({ islem: 'devam', chat_id: '42', id: 1 }, r.son.durum);
    esit(d.son.yanitKodu, 409); if (!d.son.mesaj.includes('/incele 1 onay')) throw new Error(d.son.mesaj);
  });
  dene('incele onay → madde biter, plan sıradaki maddeyle sürer', () => {
    const o = calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'onay' }, incelemede().son.durum);
    const is = o.son.durum.isler[0];
    esit(is.maddeler[0].durum, 'bitti'); esit(is.durum, 'bekliyor'); esit(is.maddeler[0].kullanici_karari.karar, 'onay');
    if (!o.tg[0].json.text.includes('👍')) throw new Error(o.tg[0].json.text);
    esit(calis(webhook({ islem: 'al' }), o.son.durum).son.yanit.is.madde, 2);
  });
  dene('incele reddet → madde başarısız, plan durur; /isdevam aynı maddeden sürdürür', () => {
    const r = calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'reddet', not: 'yanlış yaklaşım' }, incelemede().son.durum);
    const is = r.son.durum.isler[0];
    esit(is.maddeler[0].durum, 'hata'); esit(is.durum, 'durdu');
    if (!r.tg[0].json.text.includes('/isdevam 1') || !r.tg[0].json.text.includes('dal korunuyor: oto/is-1')) throw new Error(r.tg[0].json.text);
    const d = calis({ islem: 'devam', chat_id: '42', id: 1 }, r.son.durum);
    esit(calis(webhook({ islem: 'al' }), d.son.durum).son.yanit.is.madde, 1);
  });
  dene('incele duzelt → madde notla yeniden sıraya, kartta "Kullanıcı notu"', () => {
    const r = calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'düzelt', not: 'hata mesajını Türkçe yap' }, incelemede().son.durum);
    esit(r.son.durum.isler[0].maddeler[0].durum, 'bekliyor'); esit(r.son.durum.isler[0].durum, 'bekliyor');
    const a = calis(webhook({ islem: 'al' }), r.son.durum).son.yanit.is;
    esit(a.madde, 1);
    for (const p of ['Kullanıcı notu: hata mesajını Türkçe yap', 'İnceleme notu: a.js:3 — test yok', 'Önceki deneme:'])
      if (!a.kart.includes(p)) throw new Error(p + ' yok: ' + a.kart);
    // Hazır kart (ekle) için not kartın sonuna eklenir.
    const kart = { sonId: 1, isler: [{ id: 1, durum: 'inceleme', baslik: 'K', kart: '# Kart', chat_id: '42' }] };
    const k = calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'duzelt', not: 'logu da ekle' }, kart);
    esit(k.son.durum.isler[0].kart, '# Kart\n\nKullanıcı notu: logu da ekle'); esit(k.son.durum.isler[0].durum, 'bekliyor');
  });
  dene('incele: incelemede olmayan iş 409, yanlış karar / notsuz duzelt 400, olmayan iş 404', () => {
    esit(calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'onay' }, kucukPlan()).son.yanitKodu, 409);
    const d = incelemede().son.durum;
    esit(calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'belki' }, d).son.yanitKodu, 400);
    const n = calis({ islem: 'incele', chat_id: '42', id: 1, karar: 'duzelt' }, d);
    esit(n.son.yanitKodu, 400); esit(n.son.yazilsin, false);
    esit(calis({ islem: 'incele', chat_id: '42', id: 9, karar: 'onay' }, d).son.yanitKodu, 404);
  });
  dene('pr: yalnızca dalı olan iş; komut kuyruğa bir kez girer', () => {
    const y = calis({ islem: 'pr', chat_id: '42', id: 1 }, kucukPlan());
    esit(y.son.yanitKodu, 409); esit(y.son.yazilsin, false);
    if (!y.tg[0].json.text.includes('dal yok')) throw new Error(y.tg[0].json.text);
    const a = calis(webhook({ islem: 'al' }), kucukPlan());
    const s = calis(webhook(tamSonuc()), a.son.durum);
    if (!s.tg[0].json.text.includes('Dal: oto/is-1')) throw new Error(s.tg[0].json.text);
    const p = calis({ islem: 'pr', chat_id: '42', id: 1 }, s.son.durum);
    esit(p.son.yazilsin, true);
    esit(p.son.durum.komutlar.length, 1); esit(p.son.durum.komutlar[0].tip, 'pr'); esit(p.son.durum.komutlar[0].id, 1);
    esit(p.son.durum.komutlar[0].dal, 'oto/is-1');
    if (!p.tg[0].json.text.includes('📤 #1')) throw new Error(p.tg[0].json.text);
    esit(calis({ islem: 'pr', chat_id: '42', id: 1 }, p.son.durum).son.durum.komutlar.length, 1, 'aynı PR iki kez kuyruğa girmemeli');
    esit(calis({ islem: 'pr', chat_id: '42', id: 5 }, p.son.durum).son.yanitKodu, 404);
  });
  dene('komutlar: bekleyenleri döndürür ve siler (bir kez); boşsa dosya yazılmaz', () => {
    const d = { sonId: 1, isler: [{ id: 1, durum: 'bitti', baslik: 'A', kart: 'K', dal: 'oto/is-1' }], komutlar: [{ tip: 'pr', id: 1 }] };
    const k = calis(webhook({ islem: 'komutlar' }), d);
    esit(JSON.stringify(k.son.yanit.komutlar.map((x) => ({ tip: x.tip, id: x.id }))), '[{"tip":"pr","id":1}]');
    esit(k.son.yazilsin, true); esit(k.son.durum.komutlar.length, 0); esit(k.tg.length, 0);
    const iki = calis(webhook({ islem: 'komutlar' }), k.son.durum);
    esit(iki.son.yanit.komutlar.length, 0); esit(iki.son.yazilsin, false);
    esit(calis(webhook({ islem: 'komutlar' }, { 'x-webhook-anahtari': 'x' }), d, { env: { WEBHOOK_ANAHTARI: 'k' } }).son.yanitKodu, 401);
  });
  dene('pr_sonuc: bağlantı ya da hata işi açan sohbete gider', () => {
    const d = { sonId: 1, isler: [{ id: 7, durum: 'bitti', baslik: 'Kurulum', proje: 'web', kart: 'K', chat_id: '42', dal: 'oto/is-7' }] };
    const u = calis(webhook({ islem: 'pr_sonuc', id: 7, url: 'https://github.com/x/web/pull/3' }), d);
    esit(u.tg.length, 1); esit(u.tg[0].json.chat_id, '42'); esit(u.son.durum.isler[0].pr, 'https://github.com/x/web/pull/3');
    if (!u.tg[0].json.text.includes('🔗 #7 [web] Kurulum') || !u.tg[0].json.text.includes('https://github.com/x/web/pull/3')) throw new Error(u.tg[0].json.text);
    const h = calis(webhook({ islem: 'pr_sonuc', id: 7, hata: 'gh: not logged in' }), d);
    if (!h.tg[0].json.text.includes('❌ #7 [web] Kurulum için PR açılamadı: gh: not logged in')) throw new Error(h.tg[0].json.text);
    esit(calis(webhook({ islem: 'pr_sonuc', id: 99, hata: 'x' }), d).tg[0].json.chat_id, '42', 'iş yoksa TELEGRAM_CHAT_ID');
  });
  dene('ekle → tür kod (ya da verilen); bilinmeyen işlem 400 ve listede yeni işlemler', () => {
    const e = calis({ islem: 'ekle', chat_id: '42', baslik: 'Hata', kart: '# Hata' });
    esit(e.son.durum.isler[0].tur, 'kod');
    esit(calis({ islem: 'ekle', chat_id: '42', baslik: 'Ö', kart: '# Ö', tur: 'ozet' }).son.durum.isler[0].tur, 'ozet');
    const b = calis(webhook({ islem: 'uydurma' }), { isler: [] });
    esit(b.son.yanitKodu, 400); if (!b.son.yanit.hata.includes('komutlar, pr_sonuc')) throw new Error(b.son.yanit.hata);
  });
  dene('incelemedeki iş iptal edilebilir', () => {
    const i = calis({ islem: 'iptal', chat_id: '42', id: 1 }, incelemede().son.durum);
    esit(i.son.durum.isler[0].durum, 'iptal');
  });
}

// ═══ 05 — canlı hata ve iş kuyruğu komutları ═══
console.log('05 — /olay ve /is komutları');
{
  const kod = kodu(wf('05-telegram-botu.json'), 'Komutları İşle');
  const bos = [{}];
  const bot = (metin) => calistir(kod, { dugumler: {
    'Yeni Mesajları Getir': [{ ok: true, result: [{ update_id: 7, message: { chat: { id: 42 }, text: metin } }] }],
    'Görev Dosyasını Oku (Bot)': bos, 'Görevleri Çıkar (Bot)': [{ data: { gorevler: [] } }],
    'Harcamaları Oku (Bot)': bos, 'Harcamaları Çıkar (Bot)': [{ data: { harcamalar: [] } }],
    'Notları Oku (Bot)': bos, 'Notları Çıkar (Bot)': [{ data: { notlar: [] } }],
    'Fiyat Listesini Oku (Bot)': bos, 'Fiyatları Çıkar (Bot)': [{ data: { urunler: [] } }],
    'Offset Dosyasını Oku': bos, 'Offseti Çıkar': [{ data: { offset: 0 } }],
    'Otopilot Komutlarını Oku (Bot)': bos, 'Otopilot Komutlarını Çıkar (Bot)': bos,
    'Otopilot Durumunu Oku (Bot)': bos, 'Otopilot Durumunu Çıkar (Bot)': bos,
  }, girdi: [{}], env: {} })[0].json;
  dene('/olaylar, /olay 7, /olaykapat 7 not → workflow 27', () => {
    esit(bot('/olaylar').olayIstekleri[0].metin, '');
    esit(bot('/olay 7').olayIstekleri[0].metin, '7');
    esit(bot('/olaykapat 7 neden: x').olayIstekleri[0].metin, 'kapat 7 neden: x');
    esit(bot('/olayaç 3').olayIstekleri[0].metin, 'ac 3');
    const r = bot('/olaykuyruk');
    esit(r.olayIstekleri.length, 0); if (!r.yanitlar[0].text.includes('Kullanım: /olaykuyruk')) throw new Error(r.yanitlar[0].text);
  });
  dene('/is çok satırlı metin, /kuyruk, /isiptal → workflow 28; görev eklenmez', () => {
    const r = bot('/is web: şunu yap\nve bunu');
    esit(r.kuyrukIstekleri[0].islem, 'is'); esit(r.kuyrukIstekleri[0].metin, 'web: şunu yap\nve bunu');
    esit(r.gorevYazilsin, false);
    esit(bot('/kuyruk').kuyrukIstekleri[0].islem, 'liste');
    esit(bot('/isiptal 4').kuyrukIstekleri[0].id, 4);
    esit(bot('/isdevam 4').kuyrukIstekleri[0].islem, 'devam');
    esit(bot('/isiptal x').kuyrukIstekleri.length, 0);
    if (!bot('/is').yanitlar[0].text.includes('Kullanım: /is')) throw new Error('kullanım yok');
    const y = bot('/yardim').yanitlar[0].text;
    if (!y.includes('/olaylar') || !y.includes('/kuyruk')) throw new Error('yardımda yok');
  });
}

// ═══ 05 — orkestratör: /ajanlar, /pr <no>, /incele, yerelai köprüsü ═══
console.log('05 — /ajanlar, /pr, /incele, /y (yerelai)');
{
  const d05 = wf('05-telegram-botu.json');
  const kod = kodu(d05, 'Komutları İşle');
  const bos = [{}];
  const YOK = { error: { message: "This operation expects the node's input data to contain a binary file" } };
  const ENV = { YERELAI_URL: 'http://host.docker.internal:8790/', YERELAI_ANAHTARI: 'gizli' };
  const bot = (metin, { env = ENV, ajan = YOK, ajanDugumu = true, chat = 42 } = {}) => calistir(kod, { dugumler: {
    'Yeni Mesajları Getir': [{ ok: true, result: [{ update_id: 7, message: { chat: { id: chat }, text: metin } }] }],
    'Görev Dosyasını Oku (Bot)': bos, 'Görevleri Çıkar (Bot)': [{ data: { gorevler: [] } }],
    'Harcamaları Oku (Bot)': bos, 'Harcamaları Çıkar (Bot)': [{ data: { harcamalar: [] } }],
    'Notları Oku (Bot)': bos, 'Notları Çıkar (Bot)': [{ data: { notlar: [] } }],
    'Fiyat Listesini Oku (Bot)': bos, 'Fiyatları Çıkar (Bot)': [{ data: { urunler: [] } }],
    'Offset Dosyasını Oku': bos, 'Offseti Çıkar': [{ data: { offset: 0 } }],
    'Otopilot Komutlarını Oku (Bot)': bos, 'Otopilot Komutlarını Çıkar (Bot)': bos,
    'Otopilot Durumunu Oku (Bot)': bos, 'Otopilot Durumunu Çıkar (Bot)': bos,
    ...(ajanDugumu ? { 'Ajan Durumunu Oku (Bot)': bos, 'Ajan Durumunu Çıkar (Bot)': [ajan] } : {}),
  }, girdi: [{}], env })[0].json;

  dene('/pr <no> → workflow 28 (pr); /pr tek başına hâlâ workflow 18', () => {
    const r = bot('/pr 7');
    esit(r.kuyrukIstekleri.length, 1); esit(r.kuyrukIstekleri[0].islem, 'pr'); esit(r.kuyrukIstekleri[0].id, 7);
    esit(r.githubIstekleri.length, 0); esit(r.yanitlar.length, 0, 'cevabı workflow 28 verir');
    esit(bot('/pr #8').kuyrukIstekleri[0].id, 8);
    const g = bot('/pr');
    esit(g.githubIstekleri.length, 1); esit(g.kuyrukIstekleri.length, 0);
  });
  dene('/incele <no> onay|reddet|duzelt <not> → workflow 28; eksikse kullanım', () => {
    const o = bot('/incele 4 onay').kuyrukIstekleri[0];
    esit(o.islem, 'incele'); esit(o.id, 4); esit(o.karar, 'onay'); esit(o.not, ''); esit(o.chat_id, 42);
    esit(bot('/incele 4 reddet yanlış dosya').kuyrukIstekleri[0].not, 'yanlış dosya');
    const d = bot('/incele #4 Düzelt hata mesajları\nTürkçe olsun').kuyrukIstekleri[0];
    esit(d.karar, 'duzelt'); esit(d.not, 'hata mesajları\nTürkçe olsun');
    for (const k of ['/incele', '/incele 4', '/incele 4 belki', '/incele x onay', '/incele 4 duzelt']) {
      const r = bot(k);
      esit(r.kuyrukIstekleri.length, 0, k);
      if (!r.yanitlar[0].text.includes('Kullanım: /incele')) throw new Error(k + ': ' + r.yanitlar[0].text);
    }
  });
  dene('/ajanlar: dosya yok (ya da düğüm çalışmadı) → "henüz veri yok"; bozuk → okunamadı', () => {
    if (!bot('/ajanlar').yanitlar[0].text.includes('henüz veri yok')) throw new Error('dosya yok');
    if (!bot('/ajanlar', { ajanDugumu: false }).yanitlar[0].text.includes('henüz veri yok')) throw new Error('düğüm yok');
    if (!bot('/ajanlar', { ajan: { data: {} } }).yanitlar[0].text.includes('henüz veri yok')) throw new Error('boş dosya');
    const b = bot('/ajanlar', { ajan: { error: { message: 'Unexpected token } in JSON at position 3' } } }).yanitlar[0].text;
    if (!b.includes('ajan-durum.json okunamadı')) throw new Error(b);
  });
  dene('/ajanlar: limitteki ajan ve açılış saati (Europe/Istanbul), süresi geçen limit kullanılabilir', () => {
    const t = sabitZaman('2026-11-07T10:00:00Z', () => bot('/ajanlar', { ajan: { data: {
      codex: { limit_bitis: '2026-11-07T09:00:00Z', son_hata: null, son_kullanim: '2026-11-07T08:05:00Z' },
      claude: { limit_bitis: '2026-11-07T12:30:00Z', son_hata: 'usage limit reached', son_kullanim: '2026-11-07T09:58:00Z' },
      antigravity: { limit_bitis: Date.parse('2026-11-08T06:00:00Z') / 1000 },
      opencode: {},
    } } }).yanitlar[0].text);
    for (const p of ['2 tanesi limitte', '⏸ claude — limitte, açılış: bugün 15:30 (2 sa 30 dk sonra)', '⚠️ son hata: usage limit reached',
      '⏸ antigravity — limitte, açılış: yarın 09:00', '✅ codex — kullanılabilir', 'son kullanım: bugün 11:05', '✅ opencode — kullanılabilir'])
      if (!t.includes(p)) throw new Error(p + ' yok:\n' + t);
    if (t.indexOf('claude') > t.indexOf('codex')) throw new Error('limittekiler önce gelmeli');
    const h = sabitZaman('2026-11-07T10:00:00Z', () => bot('/ajanlar', { ajan: { data: { ajanlar: { claude: { limit_bitis: null } } } } }).yanitlar[0].text);
    if (!h.includes('şu an limitte ajan yok') || !h.includes('✅ claude')) throw new Error(h);
  });
  dene('/y ve mağaza/GitHub komutları → yerelai isteği (metin /y öneki olmadan); bot susar', () => {
    const r = bot('/y /durum ayrıntılı');
    esit(r.yerelaiIstekleri.length, 1); esit(r.yerelaiIstekleri[0].metin, '/durum ayrıntılı'); esit(r.yerelaiIstekleri[0].chat_id, 42);
    esit(r.yanitlar.length, 0); esit(r.gorevYazilsin, false);
    esit(bot('/yorumlar 5').yerelaiIstekleri[0].metin, '/yorumlar 5');
    esit(bot('/Mağaza').yerelaiIstekleri[0].metin, '/magaza');
    esit(bot('/brifing').yerelaiIstekleri[0].metin, '/brifing');
    const g = bot('/github');
    esit(g.yerelaiIstekleri[0].metin, '/github'); esit(g.githubIstekleri.length, 0, '/github artık yerelai\'ye gider');
    const k = bot('/y');
    esit(k.yerelaiIstekleri.length, 0); if (!k.yanitlar[0].text.includes('Kullanım: /y')) throw new Error(k.yanitlar[0].text);
  });
  dene('yerelai ayarlı değil → "yerelai bağlantısı ayarlı değil", istek gitmez', () => {
    for (const env of [{}, { YERELAI_URL: 'http://x:8790' }, { YERELAI_ANAHTARI: 'k' }]) {
      const r = bot('/yorumlar', { env });
      esit(r.yerelaiIstekleri.length, 0);
      if (!r.yanitlar[0].text.includes('yerelai bağlantısı ayarlı değil')) throw new Error(r.yanitlar[0].text);
    }
  });
  dene('yerelai HTTP isteğinin biçimi: POST YERELAI_URL/v1/komut, x-komut-anahtari, gövde {metin}', () => {
    const h = d05.nodes.find((n) => n.name === "Yerelai'ye İlet");
    const p = h.parameters;
    esit(p.method, 'POST'); esit(h.onError, 'continueRegularOutput');
    esit(p.options.response.response.fullResponse, true); esit(p.options.response.response.neverError, true);
    const ifade = (s, $json) => new Function('$env', '$json', 'return (' + s.replace(/^=\{\{/, '').replace(/\}\}$/, '') + ');')(ENV, $json);
    esit(ifade(p.url, {}), 'http://host.docker.internal:8790/v1/komut');
    const bas = p.headerParameters.parameters;
    esit(bas.length, 1); esit(bas[0].name, 'x-komut-anahtari'); esit(ifade(bas[0].value, {}), 'gizli');
    esit(ifade(p.jsonBody, { chat_id: 42, metin: '/yorumlar' }), '{"metin":"/yorumlar"}');
    const ara = calistir(kodu(d05, 'Yerelai İsteği Var mı?'), { girdi: [bot('/yorumlar')] });
    esit(ara.length, 1); esit(ara[0].json.metin, '/yorumlar');
    esit(calistir(kodu(d05, 'Yerelai İsteği Var mı?'), { girdi: [bot('/liste')] }).length, 0);
  });
  dene('yerelai cevabı: cevap, bağlantı hatası, 401/403, 429, 500, boş', () => {
    const hk = kodu(d05, 'Yerelai Cevabını Hazırla');
    const istek = [{ chat_id: 42, metin: '/yorumlar' }, { chat_id: 43, metin: '/magaza' }];
    const cevap = (...girdi) => calistir(hk, { dugumler: { 'Yerelai İsteği Var mı?': istek }, girdi, env: { TELEGRAM_CHAT_ID: '42' } }).map((x) => x.json);
    const ok = cevap({ statusCode: 200, body: { cevap: '3 yeni yorum' } }, { statusCode: 200, body: '{"cevap":"Mağaza: 4.6★"}' });
    esit(ok[0].text, '3 yeni yorum'); esit(ok[0].chat_id, 42); esit(ok[1].text, 'Mağaza: 4.6★'); esit(ok[1].chat_id, 43);
    const tek = (j) => cevap(j)[0].text;
    if (!tek({ error: { message: 'connect ECONNREFUSED 172.17.0.1:8790' } }).includes("yerelai'ye ulaşılamadı")) throw new Error('bağlantı');
    for (const k of [401, 403]) {
      const t = tek({ statusCode: k, body: { hata: 'yetkisiz' } });
      if (!t.includes('komut anahtarını kabul etmedi (HTTP ' + k + ')') || !t.includes('YERELAI_ANAHTARI')) throw new Error(t);
    }
    if (!tek({ statusCode: 429, body: {} }).includes('istek sınırı')) throw new Error('429');
    esit(tek({ statusCode: 500, body: { hata: 'model kapalı' } }), '⚠️ yerelai hata verdi (HTTP 500): model kapalı');
    esit(tek({ statusCode: 200, body: { cevap: '  ' } }), 'yerelai boş cevap döndü.');
  });
  dene('yetki: yabancı sohbetten /y, /ajanlar, /incele, /pr yok sayılır', () => {
    const env = { ...ENV, TELEGRAM_CHAT_ID: '42' };
    for (const k of ['/y /durum', '/ajanlar', '/incele 1 onay', '/pr 1', '/yorumlar']) {
      const r = bot(k, { env, chat: 999 });
      esit(r.yanitlar.length + r.yerelaiIstekleri.length + r.kuyrukIstekleri.length, 0, k);
    }
  });
  dene('yapı: ajan-durum okuma zinciri ve yerelai dalı bağlı (HTTP ile; İlet düğümü değil)', () => {
    const c = d05.connections;
    esit(c['Otopilot Durumunu Çıkar (Bot)'].main[0][0].node, 'Ajan Durumunu Oku (Bot)');
    esit(c['Ajan Durumunu Oku (Bot)'].main[0][0].node, 'Ajan Durumunu Çıkar (Bot)');
    esit(c['Ajan Durumunu Çıkar (Bot)'].main[0][0].node, 'Komutları İşle');
    if (!c['Komutları İşle'].main[0].some((x) => x.node === 'Yerelai İsteği Var mı?')) throw new Error('yerelai dalı bağlı değil');
    esit(c["Yerelai'ye İlet"].main[0][0].node, 'Yerelai Cevabını Hazırla');
    esit(c['Yerelai Cevabını Hazırla'].main[0][0].node, 'Yerelai Cevabını Gönder');
    const oku = d05.nodes.find((n) => n.name === 'Ajan Durumunu Oku (Bot)');
    esit(oku.alwaysOutputData, true); esit(oku.onError, 'continueRegularOutput'); esit(oku.parameters.fileSelector, '/files/ajan-durum.json');
    esit(d05.nodes.filter((n) => n.type === 'n8n-nodes-base.executeWorkflow').length, 15, 'İlet düğümü sayısı (12–13, 17–29) README §13.6 tablosuyla aynı olmalı');
    const ids = d05.nodes.map((n) => n.id);
    esit(new Set(ids).size, ids.length, 'tekrarlanan düğüm id');
    const d28 = wf('28-is-kuyrugu.json');
    esit(d28.connections['Kuyruğu Çıkar'].main[0][0].node, 'Türleri Oku');
    esit(d28.connections['Türleri Çıkar'].main[0][0].node, 'İşlemi Yap');
    const ids28 = d28.nodes.map((n) => n.id);
    esit(new Set(ids28).size, ids28.length, '28: tekrarlanan düğüm id');
  });
  dene('/yardim yeni komutları listeler ve Telegram sınırında kalır', () => {
    const t = bot('/yardim').yanitlar[0].text;
    for (const k of ['/ajanlar', '/incele 4', '/pr 4', '/y <komut>', '/yorumlar', '/magaza', '/github', '/brifing', 'tur=kucuk-kod'])
      if (!t.includes(k)) throw new Error('yardımda eksik: ' + k);
    if (t.length > 3900) throw new Error('yardım metni çok uzun: ' + t.length);
  });
}

// ═══ 05 — otopilot komutları ═══
console.log('05 — /oto komutları (otopilot)');
{
  const kod = kodu(wf('05-telegram-botu.json'), 'Komutları İşle');
  const bos = [{}];
  const calis = (guncellemeler, { komutlar = [], nabiz = new Date().toISOString(), komutDosyasi, env = {} } = {}) =>
    calistir(kod, { dugumler: {
      'Yeni Mesajları Getir': [{ ok: true, result: guncellemeler }],
      'Görev Dosyasını Oku (Bot)': bos, 'Görevleri Çıkar (Bot)': [{ data: { gorevler: [] } }],
      'Harcamaları Oku (Bot)': bos, 'Harcamaları Çıkar (Bot)': [{ data: { harcamalar: [] } }],
      'Notları Oku (Bot)': bos, 'Notları Çıkar (Bot)': [{ data: { notlar: [] } }],
      'Fiyat Listesini Oku (Bot)': bos, 'Fiyatları Çıkar (Bot)': [{ data: { urunler: [] } }],
      'Offset Dosyasını Oku': bos, 'Offseti Çıkar': [{ data: { offset: 0 } }],
      'Otopilot Komutlarını Oku (Bot)': bos,
      'Otopilot Komutlarını Çıkar (Bot)': komutDosyasi || [{ data: { komutlar } }],
      'Otopilot Durumunu Oku (Bot)': bos, 'Otopilot Durumunu Çıkar (Bot)': [{ data: nabiz ? { nabiz } : {} }],
    }, girdi: [{}], env })[0].json;
  const mesaj = (id, metin) => ({ update_id: id, message: { chat: { id: 42 }, text: metin } });
  const dokunus = (id, data, chat = 42) => ({ update_id: id, callback_query: { id: 'cb' + id, data, message: { chat: { id: chat } } } });

  dene('/oto, /oto web-app, /otodur, /otodurum → komut dosyasına; görev eklenmez, bot susar', () => {
    const r = calis([mesaj(10, '/oto'), mesaj(11, '/oto web-app'), mesaj(12, '/otodur'), mesaj(13, '/otodurum')]);
    esit(r.otopilotYazilsin, true); esit(r.gorevYazilsin, false);
    esit(r.otopilotKomutlari.map((k) => k.komut + ':' + k.arg).join(','), 'menu:,menu:web-app,dur:,durum:');
    esit(r.otopilotKomutlari[1].id, 11); esit(r.otopilotKomutlari[1].chat_id, 42);
    esit(r.yanitlar.length, 0, 'çalıştırıcı açıkken cevabı o yazar');
  });
  dene('depo düğmesine dokunuş → "sec" komutu, callback kimliğiyle', () => {
    const r = calis([dokunus(20, 'oto:3:7'), dokunus(21, 'oto:dur'), dokunus(22, 'baska:1')]);
    esit(r.otopilotKomutlari.length, 2, 'oto: olmayan düğme yok sayılmalı');
    esit(r.otopilotKomutlari[0].komut, 'sec'); esit(r.otopilotKomutlari[0].arg, '3:7');
    esit(r.otopilotKomutlari[0].callback_id, 'cb20'); esit(r.otopilotKomutlari[1].arg, 'dur');
    esit(r.yeniOffset, 23, 'dokunuşlar da offset ilerletmeli');
  });
  dene('yabancı sohbetin dokunuşu yok sayılır', () => {
    const r = calis([dokunus(30, 'oto:0:1', 999)], { env: { TELEGRAM_CHAT_ID: '42' } });
    esit(r.otopilotKomutlari.length, 0); esit(r.otopilotYazilsin, false);
  });
  dene('/otoekle çok satırlı metni korur; argümansız → kullanım', () => {
    const r = calis([mesaj(40, '/otoekle Giriş sayfası\nşifremi unuttum ekle')]);
    esit(r.otopilotKomutlari[0].komut, 'ekle'); esit(r.otopilotKomutlari[0].arg, 'Giriş sayfası\nşifremi unuttum ekle');
    const k = calis([mesaj(41, '/otoekle')]);
    esit(k.otopilotKomutlari.length, 0); if (!k.yanitlar[0].text.includes('Kullanım: /otoekle')) throw new Error(k.yanitlar[0].text);
  });
  dene('eski komutlar korunur, liste en fazla 50 kayıt', () => {
    const eski = Array.from({ length: 60 }, (_, i) => ({ id: i + 1, komut: 'durum' }));
    const r = calis([mesaj(100, '/oto')], { komutlar: eski });
    esit(r.otopilotKomutlari.length, 50); esit(r.otopilotKomutlari[49].id, 100); esit(r.otopilotKomutlari[0].id, 12);
    esit(calis([mesaj(101, 'süt al')], { komutlar: eski }).otopilotYazilsin, false, 'ilgisiz mesajda dosya yazılmamalı');
  });
  dene('çalıştırıcı kapalıysa (nabız yok/eski) uyarı verilir, komut yine saklanır', () => {
    const r = calis([mesaj(50, '/oto'), dokunus(51, 'oto:0:1')], { nabiz: null });
    esit(r.otopilotKomutlari.length, 2);
    esit(r.yanitlar.length, 1, 'uyarı çalışma başına bir kez');
    if (!r.yanitlar[0].text.includes('otopilot.py --kur')) throw new Error(r.yanitlar[0].text);
    const eski = new Date(Date.now() - 10 * 60 * 1000).toISOString();
    esit(calis([mesaj(51, '/otodurum')], { nabiz: eski }).yanitlar.length, 1);
  });
  dene('otopilot-komutlar.json BOZUK → durur (üzerine yazmaz)', () => {
    let atti = false;
    try { calis([mesaj(60, '/oto')], { komutDosyasi: [{ error: { message: 'Unexpected token in JSON' } }] }); }
    catch (e) { atti = /otopilot-komutlar\.json okunamadı/.test(e.message); }
    if (!atti) throw new Error('bozuk dosyada durmadı');
  });
  dene('/yardim otopilotu listeliyor', () => {
    if (!calis([mesaj(70, '/yardim')]).yanitlar[0].text.includes('/otoekle')) throw new Error('yardımda yok');
  });
}

// ═══ 01–28 — n8n 2.x "dosya yok" davranışı ═══
// n8n 2.x'te dosya yoksa okuma düğümü hata vermez, boş öğe döner; çıkarma düğümü "binary yok" der.
// Okuma/çıkarma düğümleri boş öğeyle de devam etmeli (alwaysOutputData) ve kod bunu "bozuk" değil "yok" saymalı.
console.log('01–28 — dosya yok (n8n 2.x boş okuma)');
{
  const BINARY_YOK = { message: "This operation expects the node's input data to contain a binary file 'data', but none was found [item 0]" };
  dene('yapı: her okuma/JSON çıkarma düğümünde alwaysOutputData + continueRegularOutput', () => {
    for (const dosya of fs.readdirSync('workflows').filter((f) => f.endsWith('.json')).sort()) {
      for (const n of wf(dosya).nodes) {
        const okuma = (n.type === 'n8n-nodes-base.readWriteFile' && (n.parameters.operation || 'read') === 'read') ||
          (n.type === 'n8n-nodes-base.extractFromFile' && n.parameters.operation === 'fromJson');
        if (!okuma) continue;
        if (n.alwaysOutputData !== true) throw new Error(dosya + ' / ' + n.name + ': alwaysOutputData yok');
        if (n.onError !== 'continueRegularOutput') throw new Error(dosya + ' / ' + n.name + ': onError ' + n.onError);
      }
    }
  });
  dene('yapı: ENOENT\'e bakan her Code düğümü "binary yok" durumunu da tanır', () => {
    for (const dosya of fs.readdirSync('workflows').filter((f) => f.endsWith('.json')).sort()) {
      for (const n of wf(dosya).nodes) {
        const k = n.parameters.jsCode || '';
        if (/ENOENT/.test(k) && !/binary/.test(k)) throw new Error(dosya + ' / ' + n.name);
      }
    }
  });
  dene('03: dosya yok (boş okuma) → ilk görev eklenir; bozuk → durur', () => {
    const kod = kodu(wf('03-gorev-takibi.json'), 'Görev Listesini Güncelle');
    const d = (cikar) => ({ 'Görev Webhook (POST)': [{ body: { baslik: 'Süt al' } }], 'Görev Dosyasını Oku': [{}], 'Dosyadan Çıkar': [cikar] });
    const r = calistir(kod, { dugumler: d({ error: BINARY_YOK }), girdi: [{ error: BINARY_YOK }] })[0].json;
    if (!JSON.stringify(r).includes('Süt al')) throw new Error('görev eklenmedi: ' + JSON.stringify(r));
    let atti = false;
    try { calistir(kod, { dugumler: d({ error: { message: 'Unexpected token' } }), girdi: [{}] }); }
    catch (e) { atti = /gorevler\.json okunamadı/.test(e.message); }
    if (!atti) throw new Error('bozuk dosyada durmadı');
  });
  dene('17: dosya yok (boş okuma) → kurulum komutu, "okunamadı" değil', () => {
    const kod = kodu(wf('17-servis-nobetcisi.json'), 'Servisleri Listele');
    let mesaj = '';
    try { calistir(kod, { dugumler: { 'Servisleri Oku': [{}], 'Servisleri Çıkar': [{ error: BINARY_YOK }] }, girdi: [{ error: BINARY_YOK }] }); }
    catch (e) { mesaj = e.message; }
    if (!mesaj.includes('servisler.ornek.json')) throw new Error('kurulum ipucu yok: ' + mesaj);
  });
  dene('22: dosya yok (boş okuma) → akşam hatırlatması sessiz', () => {
    const kod = kodu(wf('22-aliskanlik-takibi.json'), 'Eksikleri Bul');
    const r = calistir(kod, { dugumler: { 'Alışkanlıkları Oku (Akşam)': [{}], 'Alışkanlıkları Çıkar (Akşam)': [{ error: BINARY_YOK }] }, girdi: [{}] })[0].json;
    esit(r.gonderilecek, false); esit(r.yazilsin, false);
  });
  dene('26: dosya yok (boş okuma) → "yok" sayılır, "bozuk" değil', () => {
    const kod = kodu(wf('26-haftalik-rapor.json'), 'Raporu Hazırla');
    const dugumler = { 'Kaynağı Belirle': [{}] };
    for (const ad of ['Görevleri', 'Harcamaları', 'Bütçeyi', 'Alışkanlıkları', 'Notları', 'Abonelikleri', 'Tarihleri', 'Servisleri']) {
      dugumler[ad + ' Oku (Rapor)'] = [{}]; dugumler[ad + ' Çıkar (Rapor)'] = [{ error: BINARY_YOK }];
    }
    const r = JSON.stringify(calistir(kod, { dugumler, girdi: [{}] }));
    if (/okunamad|bozuk/i.test(r)) throw new Error('bozuk sanıldı: ' + r.slice(0, 300));
  });
  dene('15: hiç dosya eşleşmedi (binary\'siz boş öğe) → kopyalama adımını söyler', () => {
    const kod = kodu(wf('15-otomatik-yedekleme.json'), 'Hedef Yolu Hesapla');
    let mesaj = '';
    try { calistir(kod, { girdi: [{}] }); } catch (e) { mesaj = e.message; }
    if (!mesaj.includes('bulunamadı')) throw new Error('uyarı yok: ' + mesaj);
  });
}

// ═══ 22–26 — Telegram'sız kullanım: Telegram yoksa mail, ikisi de yoksa hata ═══
console.log("22–26 — Telegram'sız kullanım (mail yedeği)");
{
  const BILDIRIM = [
    ['22-aliskanlik-takibi.json', 'Alışkanlık', 'Telegram Kurulu mu? (Alışkanlık)', 'Hatırlatmayı Mail At (SMTP)', 'Alışkanlık Gövdesi (Akşam)'],
    ['23-butce-nobetcisi.json', 'Bütçe', 'Telegram Kurulu mu? (Bütçe)', 'Bütçe Uyarısını Mail At (SMTP)', 'Bütçe Gövdesi (Akşam)'],
    ['24-abonelik-takibi.json', 'Abonelik', 'Telegram Kurulu mu? (Abonelik)', 'Ödeme Hatırlatmasını Mail At (SMTP)', 'Abonelik Gövdesi (Sabah)'],
    ['25-onemli-tarihler.json', 'Tarih', 'Telegram Kurulu mu? (Tarih)', 'Tarih Hatırlatmasını Mail At (SMTP)', 'Tarih Gövdesi (Sabah)'],
    ['26-haftalik-rapor.json', 'Rapor', 'Hedef Sohbet (Rapor)', 'Raporu Mail At (SMTP)', null],
  ];
  const TG = { TELEGRAM_BOT_TOKEN: '123:abc', TELEGRAM_CHAT_ID: '42' };
  const MAIL = { BILDIRIM_MAIL: 'ben@ornek.com' };
  const hataMesaji = (fn) => { try { fn(); } catch (e) { return e.message; } return ''; };
  for (const [dosya, etiket, tgAd, mailAd, govdeAd] of BILDIRIM) {
    const d = wf(dosya);
    const no = dosya.slice(0, 2);
    const mailKod = kodu(d, 'Telegram Yoksa Mail (' + etiket + ')');
    const tgKod = kodu(d, tgAd);
    const rapor = no === '26';
    // Zamanlanmış bildirim öğesi (22–25: gonderilecek; 26: kaynak=zaman).
    const oge = rapor
      ? { kaynak: 'zaman', chat_id: '', text: 'Rapor', konu: 'Haftalık rapor', html: '<p>Rapor</p>' }
      : { gonderilecek: true, text: 'Hatırlatma', konu: 'Konu', html: '<p>Gövde</p>' };
    const calis = (kod, env) => calistir(kod, { girdi: [oge], env });

    dene(no + ': Telegram var + mail var → yalnız Telegram (çift bildirim yok)', () => {
      const env = { ...TG, ...MAIL };
      const t = calis(tgKod, env);
      esit(t.length, 1, 'Telegram öğesi'); esit(t[0].json.chat_id, '42'); esit(t[0].json.text, oge.text);
      esit(calis(mailKod, env).length, 0, 'mail dalı');
    });
    dene(no + ': Telegram var + mail yok → Telegram, hata yok', () => {
      esit(calis(tgKod, TG).length, 1, 'Telegram öğesi');
      esit(calis(mailKod, TG).length, 0, 'mail dalı');
    });
    dene(no + ': Telegram yok + BILDIRIM_MAIL var → mail (konu, html, alıcı)', () => {
      esit(calis(tgKod, MAIL).length, 0, 'Telegram dalı');
      const m = calis(mailKod, { ...MAIL, BILDIRIM_MAIL: '  ben@ornek.com ' });
      esit(m.length, 1, 'mail öğesi');
      esit(m[0].json.alici, 'ben@ornek.com'); esit(m[0].json.konu, oge.konu); esit(m[0].json.html, oge.html);
    });
    dene(no + ': yalnız token var (chat id boş) → Telegram kurulu sayılmaz, mail gider', () => {
      const env = { TELEGRAM_BOT_TOKEN: '123:abc', TELEGRAM_CHAT_ID: ' ', ...MAIL };
      esit(calis(tgKod, env).length, 0, 'Telegram dalı');
      esit(calis(mailKod, env).length, 1, 'mail öğesi');
    });
    dene(no + ': ikisi de yok → sessiz düşmez, anlaşılır hata', () => {
      esit(calis(tgKod, {}).length, 0, 'Telegram dalı');
      const m = hataMesaji(() => calis(mailKod, { TELEGRAM_BOT_TOKEN: '', TELEGRAM_CHAT_ID: '', BILDIRIM_MAIL: '' }));
      if (!m.includes('Bildirim gönderilemedi (' + etiket + ')') || !m.includes('BILDIRIM_MAIL') ||
          !m.includes('TELEGRAM_BOT_TOKEN') || !m.includes(mailAd)) throw new Error('hata mesajı: ' + m);
    });
    dene(no + ': BILDIRIM_MAIL geçersiz → hata (yanlış adrese gitmez)', () => {
      const m = hataMesaji(() => calis(mailKod, { BILDIRIM_MAIL: 'adresiniz' }));
      if (!m.includes('geçerli bir adres değil')) throw new Error('hata mesajı: ' + m);
    });
    if (rapor) {
      dene(no + ': /hafta (bot) ve webhook isteğinde mail dalı hiç çalışmaz, hata da vermez', () => {
        for (const kaynak of ['bot', 'webhook']) {
          esit(calistir(mailKod, { girdi: [{ ...oge, kaynak, chat_id: '7' }], env: {} }).length, 0, kaynak);
        }
        const b = calistir(tgKod, { girdi: [{ ...oge, kaynak: 'bot', chat_id: '7' }], env: { TELEGRAM_BOT_TOKEN: 'x' } });
        esit(b[0].json.chat_id, '7', 'isteyen sohbet');
      });
    } else {
      dene(no + ': gönderilecek bir şey yoksa ikisi de yokken hata vermez', () => {
        const bos = { gonderilecek: false, yazilsin: false };
        esit(calistir(mailKod, { girdi: [bos], env: {} }).length, 0, 'mail dalı');
        esit(calistir(tgKod, { girdi: [bos], env: {} }).length, 0, 'Telegram dalı');
      });
    }

    dene(no + ': yapı — mail düğümü BILDIRIM_MAIL adresini kullanır, durumdan önce çalışır', () => {
      const n = d.nodes.find((x) => x.name === mailAd);
      esit(n.type, 'n8n-nodes-base.emailSend', 'düğüm türü');
      esit(n.parameters.toEmail, '={{ $json.alici }}', 'alıcı');
      esit(n.parameters.fromEmail, '={{ $json.alici }}', 'gönderen');
      if (JSON.stringify(n.parameters).includes('sizin-adresiniz')) throw new Error('yer tutucu adres kalmış');
      const hedef = (d.connections['Telegram Yoksa Mail (' + etiket + ')'].main[0] || []).map((h) => h.node);
      if (!hedef.includes(mailAd)) throw new Error('mail dalı bağlı değil: ' + hedef);
      if (!mailKod.includes("String($env.BILDIRIM_MAIL || '').trim()")) throw new Error('$env deseni farklı');
      const kaynakAd = Object.keys(d.connections).find((k) => (d.connections[k].main[0] || []).some((h) => h.node === 'Telegram Yoksa Mail (' + etiket + ')'));
      const kardes = d.connections[kaynakAd].main[0].map((h) => h.node);
      const tgKardes = no === '26' ? 'Hedef Sohbet (Rapor)' : tgAd;
      if (!kardes.includes(tgKardes)) throw new Error('Telegram ve mail dalı aynı düğümden çıkmıyor');
      if (govdeAd) {
        // executionOrder v1 dalları yukarıdan aşağı çalıştırır: mail hatası,
        // "gönderildi" bilgisini yazan gövde dalından önce gelmeli.
        if (!kardes.includes(govdeAd)) throw new Error('gövde dalı kardeş değil');
        const y = (ad) => d.nodes.find((x) => x.name === ad).position[1];
        if (!(y('Telegram Yoksa Mail (' + etiket + ')') < y(govdeAd))) throw new Error('mail dalı gövdenin altında');
        esit((d.settings || {}).executionOrder, 'v1', 'executionOrder');
      }
    });
  }
  dene('docker-compose ve .env.example BILDIRIM_MAIL içerir', () => {
    if (!/BILDIRIM_MAIL=\$\{BILDIRIM_MAIL:-\}/.test(fs.readFileSync('docker-compose.yml', 'utf8'))) throw new Error('docker-compose');
    if (!/^BILDIRIM_MAIL=$/m.test(fs.readFileSync('.env.example', 'utf8'))) throw new Error('.env.example');
  });
}

// ═══ 05 → 29 — fiş fotoğrafı ═══
console.log('29 — Fiş fotoğrafından harcama');
{
  const kod05 = kodu(wf('05-telegram-botu.json'), 'Komutları İşle');
  const bot = (message, env = {}) => {
    const d = { 'Yeni Mesajları Getir': [{ ok: true, result: [{ update_id: 7, message: { chat: { id: 42 }, ...message } }] }] };
    for (const [a, b] of [['Görev Dosyasını Oku (Bot)', 'Görevleri Çıkar (Bot)'], ['Harcamaları Oku (Bot)', 'Harcamaları Çıkar (Bot)'],
      ['Notları Oku (Bot)', 'Notları Çıkar (Bot)'], ['Fiyat Listesini Oku (Bot)', 'Fiyatları Çıkar (Bot)'], ['Offset Dosyasını Oku', 'Offseti Çıkar'],
      ['Otopilot Komutlarını Oku (Bot)', 'Otopilot Komutlarını Çıkar (Bot)'], ['Otopilot Durumunu Oku (Bot)', 'Otopilot Durumunu Çıkar (Bot)'],
      ['Ajan Durumunu Oku (Bot)', 'Ajan Durumunu Çıkar (Bot)']]) { d[a] = [{}]; d[b] = [{}]; }
    return calistir(kod05, { dugumler: d, girdi: [{}], env })[0].json;
  };
  dene('bot: fotoğrafın en büyük boyu 29\'a gider, görev/harcama yazılmaz', () => {
    const r = bot({ photo: [{ file_id: 'kucuk' }, { file_id: 'buyuk', file_size: 200000 }], caption: '/sil 1' });
    esit(JSON.stringify(r.fisIstekleri), '[{"chat_id":42,"dosya_id":"buyuk"}]');
    esit(r.gorevYazilsin || r.harcamaYazilsin, false); esit(r.yanitlar.length, 1);
  });
  dene('bot: dosya olarak gönderilen resim de okunur; PDF ve 10 MB üstü okunmaz', () => {
    esit(bot({ document: { file_id: 'd', mime_type: 'image/png' } }).fisIstekleri.length, 1);
    esit(bot({ document: { file_id: 'd', mime_type: 'application/pdf' } }).fisIstekleri.length, 0);
    const r = bot({ photo: [{ file_id: 'x', file_size: 11e6 }] });
    esit(r.fisIstekleri.length, 0); if (!r.yanitlar[0].text.includes('10 MB')) throw new Error(r.yanitlar[0].text);
  });
  dene('bot: yabancı sohbetin fotoğrafı yok sayılır; /fis komutu iletilir', () => {
    esit(bot({ photo: [{ file_id: 'x' }] }, { TELEGRAM_CHAT_ID: '7' }).fisIstekleri.length, 0);
    esit(JSON.stringify(bot({ text: '/fis onay 3' }).fisIstekleri), '[{"chat_id":42,"metin":"onay 3"}]');
  });

  const d29 = wf('29-fis-fotografi.json');
  const al = (j, env = {}, ikili) => calistir(kodu(d29, 'İsteği Al (Fiş)'), { girdi: [j], env, ikili })[0];
  dene('istek: webhook anahtarı yanlışsa fotoğraf bile işlenmez', () => {
    const env = { WEBHOOK_ANAHTARI: 'k' };
    const r = al({ headers: {}, body: {} }, env, { foto: { mimeType: 'image/jpeg' } });
    esit(r.json.islem, 'yetkisiz'); esit(r.json.kaynak, 'komut'); esit(r.binary, undefined);
    esit(al({ headers: { 'x-webhook-anahtari': 'k' }, body: {} }, env, { foto: { mimeType: 'image/jpeg' } }).json.kaynak, 'dosya');
  });
  dene('istek: PDF reddedilir; webhook gövdesi Telegram dosyası ya da sohbet seçemez', () => {
    esit(al({ headers: {}, body: {} }, {}, { f: { mimeType: 'application/pdf' } }).json.islem, 'turyanlis');
    const r = al({ headers: {}, body: { dosya_id: 'x', chat_id: 999 } }).json;
    esit(r.kaynak, 'komut'); esit(r.chat_id, '');
  });

  const isle = kodu(d29, 'Fişi İşle');
  const calis = (istek, { fis, harcamalar = [], ai, hazir = { alindi: true } } = {}) => {
    const d = { 'İsteği Al (Fiş)': [{ webhooktan: false, chat_id: '42', arg: '', ...istek }],
      'Fişleri Oku': [{}], 'Fişleri Çıkar': [fis ? { data: fis } : { error: { message: "no binary file 'data'" } }],
      'Harcamaları Oku (Fiş)': [{}], 'Harcamaları Çıkar (Fiş)': [{ data: { harcamalar } }] };
    if (istek.islem === 'oku') {
      d['Modele Hazırla (Fiş)'] = [hazir];
      if (hazir.alindi) d['Fişi Modele Okut'] = [ai && ai.error ? ai : { message: { content: typeof ai === 'string' ? ai : JSON.stringify(ai) } }];
    }
    return calistir(isle, { dugumler: d, girdi: [{}] })[0].json;
  };
  const okunan = { fis_mi: true, satici: 'Migros', tarih: '30.12.2026', toplam: '1.250,50', para_birimi: 'TL', kategori: 'Market', kalemler: ['ekmek', 'süt'] };
  const oku = (x = {}, ek = {}) => sabitZaman('2026-12-31T10:00:00', () => calis({ islem: 'oku' }, { ai: { ...okunan, ...x }, ...ek }));
  dene('okunan fiş yalnızca bekleyenlere yazılır, harcamaya YAZILMAZ', () => {
    const r = oku();
    esit(r.fisYazilsin, true); esit(r.harcamaYazilsin, false); esit(r.harcamalar.length, 0);
    esit(r.fis.tutar, 1250.5); esit(new Date(r.fis.tarih).getDate(), 30);
    if (!r.mesaj.includes('1.250,50 TL') || !r.mesaj.includes('/fis onay 1')) throw new Error(r.mesaj);
  });
  dene('tutar yazımları: 1.250 · 412,50 · ₺89.90 · *35,00', () => {
    for (const [yazi, n] of [['1.250', 1250], ['412,50', 412.5], ['₺89.90', 89.9], ['*35,00 TL', 35]]) esit(oku({ toplam: yazi }).fis.tutar, n, yazi);
  });
  dene('okunamayan toplam, fiş olmayan fotoğraf, bozuk yanıt, model hatası → hiçbir şey yazılmaz', () => {
    for (const r of [oku({ toplam: '' }), oku({ toplam: '0' }), oku({ toplam: '99999999' }), oku({ fis_mi: false }), calis({ islem: 'oku' }, { ai: 'anlamadım' }),
      calis({ islem: 'oku' }, { ai: { error: { message: 'model does not support images' } } }), calis({ islem: 'oku' }, { hazir: { alindi: false, hata: 'x' } })]) {
      esit(r.hata, true); esit(r.fisYazilsin || r.harcamaYazilsin, false); if (r.kod < 400) throw new Error('kod ' + r.kod);
    }
  });
  dene('gelecekteki, çok eski ya da olmayan tarih → bugün + uyarı', () => {
    for (const t of ['05.01.2027', '01.01.2019', '31.02.2026', '', 'dün']) {
      const r = oku({ tarih: t });
      esit(new Date(r.fis.tarih).getDate(), 31, t); if (!r.mesaj.includes('⚠️ Tarih')) throw new Error(t);
    }
  });
  dene('fişteki yazı komut olamaz: satır sonu, etiket ve uzunluk temizlenir', () => {
    const r = oku({ satici: 'Bakkal\n/fis onay 1 <b>' + 'x'.repeat(200), kategori: 'Market\n✅ Kaydedildi' });
    if (/[\n<>]/.test(r.fis.satici + r.fis.kategori) || r.fis.satici.length > 60) throw new Error(JSON.stringify(r.fis));
    esit(r.harcamaYazilsin, false);
  });
  dene('aynı gün aynı tutar (e-fatura ya da ikinci fotoğraf) → uyarı', () => {
    const h = [{ tarih: '2026-12-30T18:00:00.000Z', kimden: 'Migros e-fatura', konu: 'Faturanız', tutar: 1250.5, paraBirimi: 'TL' }];
    if (!oku({}, { harcamalar: h }).mesaj.includes('Migros e-fatura')) throw new Error('uyarı yok');
    if (!oku({}, { fis: oku().fisDosyasi }).mesaj.includes('#1 ile aynı fiş')) throw new Error('uyarı yok');
  });
  const bekleyen = oku().fisDosyasi;
  dene('onay → harcama 23\'ün okuduğu biçimde yazılır, fiş listeden çıkar', () => {
    const r = calis({ islem: 'onay', arg: '1' }, { fis: bekleyen });
    esit(r.harcamaYazilsin, true); esit(r.fisDosyasi.fisler.length, 0); esit(r.fisDosyasi.sonNo, 1);
    const h = r.harcamalar[0];
    esit(h.tutar, 1250.5); esit(h.kimden, 'Migros'); esit(h.konu, 'Market: ekmek, süt'); esit(h.paraBirimi, 'TL'); esit(h.fisNo, 1);
  });
  dene('yarıda kalmış onay: harcama zaten yazılmışsa ikinci kez eklenmez', () => {
    const r = calis({ islem: 'onay', arg: '1' }, { fis: bekleyen, harcamalar: [{ fisNo: 1, tutar: 1250.5 }] });
    esit(r.harcamaYazilsin, false); esit(r.harcamalar.length, 1); esit(r.fisYazilsin, true); esit(r.hata, false);
  });
  dene('numarasız onay yalnızca tek fiş varken geçer; yanlış ve anlamsız numara reddedilir', () => {
    esit(calis({ islem: 'onay' }, { fis: bekleyen }).harcamaYazilsin, true);
    const iki = { sonNo: 2, fisler: [bekleyen.fisler[0], { ...bekleyen.fisler[0], no: 2 }] };
    for (const arg of ['', '9', 'hepsi']) { const r = calis({ islem: 'onay', arg }, { fis: iki }); esit(r.harcamaYazilsin || r.fisYazilsin, false, arg); esit(r.kod, 404); }
    esit(calis({ islem: 'onay', arg: 'hepsi' }, { fis: bekleyen }).harcamaYazilsin, false);
  });
  dene('düzeltme tutarı değiştirir, onay yine beklenir; silme harcama yazmaz', () => {
    const r = calis({ islem: 'duzelt', arg: '1 421,50 TL' }, { fis: bekleyen });
    esit(r.fisDosyasi.fisler[0].tutar, 421.5); esit(r.harcamaYazilsin, false);
    esit(calis({ islem: 'duzelt', arg: '1 abc' }, { fis: bekleyen }).fisYazilsin, false);
    esit(calis({ islem: 'duzelt', arg: '99,90' }, { fis: bekleyen }).fis.tutar, 99.9);
    const kt = calis({ islem: 'duzelt', arg: '1 AKARYAKIT' }, { fis: bekleyen }).fis; esit(kt.kategori, 'Akaryakıt'); esit(kt.tutar, 1250.5);
    esit(oku({ kategori: 'Uydurma' }).fis.kategori, 'Diğer');
    const s = calis({ islem: 'sil', arg: '1' }, { fis: bekleyen }); esit(s.fisDosyasi.fisler.length, 0); esit(s.harcamaYazilsin, false);
  });
  dene('fisler.json silinse de numara harcamadaki son fişin üstünden sürer', () => esit(oku({}, { harcamalar: [{ fisNo: 8, tutar: 1 }] }).fis.no, 9));
  dene('bozuk dosya → durur, üzerine yazmaz', () => {
    let atti = false;
    try {
      calistir(isle, { dugumler: { 'İsteği Al (Fiş)': [{ islem: 'liste', arg: '' }], 'Fişleri Oku': [{}], 'Fişleri Çıkar': [{ error: { message: 'Unexpected token' } }],
        'Harcamaları Oku (Fiş)': [{}], 'Harcamaları Çıkar (Fiş)': [{ data: {} }] }, girdi: [{}] });
    } catch (e) { atti = /fisler\.json okunamadı/.test(e.message); }
    if (!atti) throw new Error('durmadı');
  });
}

// ═══ 30 — MCP kapısı ═══
console.log('30 — MCP kapısı');
{
  const d30 = wf('30-mcp-kapisi.json');
  const araclar = d30.nodes.filter((n) => n.type.endsWith('.httpRequestTool'));
  const EKLEYEN = ['gorev_ekle', 'not_ekle'];
  dene('kapı anahtarsız açılmaz', () => esit(d30.nodes.find((n) => n.type.endsWith('.mcpTrigger')).parameters.authentication, 'bearerAuth'));
  dene('her araç bağlı, yalnızca bu n8n\'e gider ve açıklaması var', () => {
    esit(araclar.length, 12);
    for (const a of araclar) {
      if (!/^http:\/\/localhost:5678\/webhook\/[a-z]+$/.test(a.parameters.url)) throw new Error(a.name + ' → ' + a.parameters.url);
      if (!(a.parameters.toolDescription || '').length) throw new Error(a.name + ': açıklama yok');
      esit(d30.connections[a.name].ai_tool[0][0].node, 'Yerel Araçlar (MCP)');
    }
  });
  dene('modelin doldurduğu alan yalnızca ekleyen iki araçta; işlem adı hep sabit', () => {
    for (const a of araclar) {
      const g = a.parameters.jsonBody || '';
      if (g.includes('$fromAI') !== EKLEYEN.includes(a.name)) throw new Error(a.name + ': ' + g);
      if (/islem:\s*\$fromAI/.test(g) || JSON.stringify(a.parameters.url).includes('$fromAI')) throw new Error(a.name + ': işlemi model seçiyor');
      if (!EKLEYEN.includes(a.name) && a.parameters.method === 'POST' && !g.includes("'liste'")) throw new Error(a.name + ': okuma dışı işlem');
    }
  });
}

// ═══ 31 — Nabız ═══
console.log('31 — Nabız');
{
  const d31 = wf('31-nabiz.json');
  const kod = kodu(d31, 'Nabzı Hazırla');
  dene('anahtar yoksa hiçbir yere istek gitmez', () => esit(calistir(kod, { girdi: [{}], env: {} }).length, 0));
  dene('imza yerelai\'nin beklediği sırada: zaman.numara.gövde', () => {
    const r = sabitZaman('2026-12-31T10:00:00Z', () => calistir(kod, { girdi: [{}], env: { YERELAI_NABIZ_ANAHTARI: 'yk1.x' } }))[0].json;
    esit(r.zaman, '1798711200'); esit(r.govde, '{"proje":"n8n","tur":"nabiz","aralik_sn":600}');
    const imza = d31.nodes.find((n) => n.name === 'İmzala (Nabız)').parameters;
    esit(imza.value, "={{ $json.zaman + '.' + $json.numara + '.' + $json.govde }}"); esit(imza.type, 'SHA256');
    esit(d31.nodes.find((n) => n.name.startsWith("Yerelai'ye")).parameters.body, '={{ $json.govde }}', 'imzalanan gövde aynen gitmeli');
  });
}

// ═══ Yapı — tüm workflow dosyaları ═══
// Code düğümü dışındaki hataları yakalar: bozuk konum, dosya yolu yerine sayı
// yazılmış okuma düğümü (ifade "=" ile başlarsa serbest), var olmayan düğüme giden bağlantı, tekrarlanan ad.
console.log('Yapı — tüm workflow dosyaları');
for (const dosya of fs.readdirSync('workflows').filter((f) => f.endsWith('.json')).sort()) {
  dene(dosya, () => {
    const d = wf(dosya);
    const adlar = new Set();
    for (const n of d.nodes) {
      if (adlar.has(n.name)) throw new Error('aynı ad iki kez: ' + n.name);
      adlar.add(n.name);
      if (!Array.isArray(n.position) || n.position.length !== 2 || !n.position.every(Number.isFinite)) {
        throw new Error(n.name + ': konum bozuk ' + JSON.stringify(n.position));
      }
      if (n.type === 'n8n-nodes-base.readWriteFile') {
        const yol = n.parameters.operation === 'write' ? n.parameters.fileName : n.parameters.fileSelector;
        if (typeof yol !== 'string' || !(yol.startsWith('/files/') || yol.startsWith('='))) {
          throw new Error(n.name + ': dosya yolu /files/ ile başlamıyor → ' + JSON.stringify(yol));
        }
      }
    }
    for (const [kaynak, c] of Object.entries(d.connections || {})) {
      if (!adlar.has(kaynak)) throw new Error('bağlantı kaynağı yok: ' + kaynak);
      for (const cikis of Object.values(c).flat()) for (const h of cikis || []) {
        if (!adlar.has(h.node)) throw new Error('bağlantı hedefi yok: ' + kaynak + ' → ' + h.node);
      }
    }
  });
}

console.log('\nBaşarılı: ' + basari + '   Hatalı: ' + hata);
process.exit(hata ? 1 : 0);
