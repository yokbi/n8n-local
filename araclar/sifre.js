// Yedek dosyasını parolayla şifreler / çözer. Bilgisayarda değil, n8n Docker
// imajının içindeki Node ile çalıştırılır: Mac'te alınan yedek Windows'ta,
// Windows'ta alınan Mac'te aynen açılır; openssl vb. kurmak gerekmez.
//
//   YEDEK_PAROLA=… node sifre.js sifrele GIRDI CIKTI
//   YEDEK_PAROLA=… node sifre.js coz     GIRDI CIKTI
//
// Biçim:  "N8NYEDEK1" | tuz (16) | iv (12) | etiket (16) | şifreli veri
// Anahtar scrypt(parola, tuz) ile türetilir, veri AES-256-GCM ile şifrelenir.
// Yanlış parola ya da bozuk dosya etiket doğrulamasında yakalanır; o durumda
// çıktı dosyası hiç oluşmaz.
'use strict';

const crypto = require('crypto');
const fs = require('fs');

const BASLIK = Buffer.from('N8NYEDEK1');
const SCRYPT = { N: 2 ** 15, r: 8, p: 1, maxmem: 64 * 1024 * 1024 };

function anahtar(parola, tuz) {
  return crypto.scryptSync(parola, tuz, 32, SCRYPT);
}

function sifrele(veri, parola) {
  const tuz = crypto.randomBytes(16);
  const iv = crypto.randomBytes(12);
  const c = crypto.createCipheriv('aes-256-gcm', anahtar(parola, tuz), iv);
  const govde = Buffer.concat([c.update(veri), c.final()]);
  return Buffer.concat([BASLIK, tuz, iv, c.getAuthTag(), govde]);
}

function coz(dosya, parola) {
  if (dosya.length < BASLIK.length + 44 || !dosya.subarray(0, BASLIK.length).equals(BASLIK)) {
    throw new Error('Bu bir n8n yedek dosyası değil (başlık tanınmadı).');
  }
  let i = BASLIK.length;
  const tuz = dosya.subarray(i, (i += 16));
  const iv = dosya.subarray(i, (i += 12));
  const etiket = dosya.subarray(i, (i += 16));
  const d = crypto.createDecipheriv('aes-256-gcm', anahtar(parola, tuz), iv);
  d.setAuthTag(etiket);
  try {
    return Buffer.concat([d.update(dosya.subarray(i)), d.final()]);
  } catch {
    throw new Error('Parola yanlış ya da dosya bozuk.');
  }
}

if (require.main === module) {
  const [islem, girdi, cikti] = process.argv.slice(2);
  const parola = process.env.YEDEK_PAROLA || '';
  try {
    if (!['sifrele', 'coz'].includes(islem) || !girdi || !cikti) {
      throw new Error('Kullanım: node sifre.js sifrele|coz GIRDI CIKTI');
    }
    if (!parola) throw new Error('YEDEK_PAROLA boş.');
    const veri = fs.readFileSync(girdi);
    const sonuc = islem === 'sifrele' ? sifrele(veri, parola) : coz(veri, parola);
    // Önce .part'a yaz, sonra adını değiştir: yarım dosya asla "yedek" gibi görünmez.
    fs.writeFileSync(cikti + '.part', sonuc);
    fs.renameSync(cikti + '.part', cikti);
  } catch (e) {
    console.error('[hata] ' + e.message);
    process.exit(1);
  }
}

module.exports = { sifrele, coz };
