#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Şifreli yedeği bu bilgisayara geri yükler (Mac/Linux). Windows sürümü:
# araclar\geri-yukle.bat
#
#   ./araclar/geri-yukle.sh                        → Google Drive/n8n-yedek/'teki en yeni yedek
#   ./araclar/geri-yukle.sh yol/n8n-yedek-….enc    → belirli bir yedek
#   ./araclar/geri-yukle.sh /Volumes/Disk/n8n      → o klasördeki en yeni yedek
#   ./araclar/geri-yukle.sh --evet                 → "üzerine yazılsın mı?" sorusunu atla
#
# Yeni bir bilgisayarda: Docker Desktop'ı kurup açın, repoyu klonlayın, bu
# betiği çalıştırın. n8n imajı internetten değil, yedeğin yanındaki imaj/
# klasöründen yüklenir (orada yoksa indirilir). Sonra aynı hesap, aynı
# workflow'lar ve aynı veriyle http://localhost:5678 açılır.
#
# Bu bilgisayarda zaten n8n verisi varsa SİLİNİP yedekle değiştirilir (önce
# sorulur). Mevcut .env farklıysa .env.onceki-<tarih> olarak saklanır.
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

EVET=0
KAYNAK=""
for arg in "$@"; do
  case "$arg" in
    --evet) EVET=1 ;;
    -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) KAYNAK="$arg" ;;
  esac
done

hata() { echo "❌ $*" >&2; exit 1; }
bilgi() { echo "▸ $*"; }

# Kaynak, betiğin çağrıldığı klasöre göre çözülür; sonra repo köküne geçilir.
if [ -n "$KAYNAK" ]; then
  [ -e "$KAYNAK" ] || hata "Bulunamadı: $KAYNAK"
  KAYNAK="$(cd "$(dirname "$KAYNAK")" && pwd)/$(basename "$KAYNAK")"
fi
cd "$(dirname "$0")/.."
REPO="$(pwd)"

# shellcheck source=yedek-klasoru.sh
. "$REPO/araclar/yedek-klasoru.sh"
if [ -z "$KAYNAK" ]; then
  KAYNAK="$(varsayilan_yedek_klasoru "$REPO")"
  [ -d "$KAYNAK" ] || hata "Yedek klasörü yok: $KAYNAK — Google Drive kurulu ve oturum açık mı? Klasörü argüman olarak da verebilirsiniz."
fi
if [ -d "$KAYNAK" ]; then
  # Dosya adları tarihle başladığı için ada göre sıralamak = tarihe göre sıralamak.
  DOSYA="$(ls "$KAYNAK"/n8n-yedek-*.enc 2>/dev/null | sort | tail -1 || true)"
  [ -n "$DOSYA" ] || hata "$KAYNAK içinde n8n-yedek-*.enc bulunamadı."
else
  DOSYA="$KAYNAK"
fi
echo "Yedek: $DOSYA"

docker info >/dev/null 2>&1 || hata "Docker çalışmıyor. Docker Desktop'ı açıp tekrar deneyin."
PROJE="$(docker compose config 2>/dev/null | awk '/^name:/{print $2; exit}')"
VOLUME="${PROJE:-n8n}_n8n_data"
IMAJ="$(docker compose config --images 2>/dev/null | grep -m1 'n8nio/n8n' || true)"
[ -n "$IMAJ" ] || hata "docker-compose.yml içinde n8n imajı bulunamadı."

# 1) n8n programı: önce makinede var mı, yoksa yedeğin yanındaki dosyadan, o da
#    yoksa internetten.
if ! docker image inspect "$IMAJ" >/dev/null 2>&1; then
  IMAJ_DOSYA="$(dirname "$DOSYA")/imaj/n8n-${IMAJ##*:}.tar.gz"
  if [ -f "$IMAJ_DOSYA" ]; then
    bilgi "n8n imajı yedekten yükleniyor ($(basename "$IMAJ_DOSYA"))…"
    docker load -i "$IMAJ_DOSYA" >/dev/null
  else
    bilgi "n8n imajı indiriliyor ($IMAJ)…"
    docker pull "$IMAJ" >/dev/null || hata "İmaj indirilemedi ve $IMAJ_DOSYA de yok."
  fi
fi

if [ -n "${YEDEK_PAROLA:-}" ]; then
  PAROLA="$YEDEK_PAROLA"
else
  read -rsp "Yedek parolası: " PAROLA; echo
fi
export YEDEK_PAROLA="$PAROLA"

GECICI="$(mktemp -d)"
trap 'rm -rf "$GECICI"' EXIT

# 2) Çöz ve aç — bu bilgisayardaki hiçbir şeye dokunmadan. Parola yanlışsa
#    burada durur. (cp, Drive'da henüz inmemiş dosyanın inmesini de sağlar.)
bilgi "Yedek çözülüyor…"
cp "$DOSYA" "$GECICI/yedek.enc"
docker run --rm --user root -e YEDEK_PAROLA \
  -v "$GECICI":/g -v "$REPO/araclar":/araclar:ro \
  --entrypoint sh "$IMAJ" -c '
    set -e
    node /araclar/sifre.js coz /g/yedek.enc /g/paket.tar.gz
    mkdir /g/paket
    tar xzf /g/paket.tar.gz -C /g/paket' || exit 1
[ -f "$GECICI/paket/n8n_data.tar.gz" ] && [ -f "$GECICI/paket/ortam.env" ] \
  || hata "Yedeğin içi eksik (n8n_data.tar.gz / ortam.env yok)."
sed 's/^/   /' "$GECICI/paket/BILGI.txt" 2>/dev/null || true
YEDEK_IMAJ="$(sed -n 's/^İmaj *: *//p' "$GECICI/paket/BILGI.txt" 2>/dev/null | tr -d '\r' || true)"
if [ -n "$YEDEK_IMAJ" ] && [ "$YEDEK_IMAJ" != "$IMAJ" ]; then
  echo "  ⚠️  Yedek $YEDEK_IMAJ ile alınmış, burada $IMAJ kurulu. Eski sürüme"
  echo "     geri yükleme sorun çıkarabilir; docker-compose.yml'deki sürümü eşitleyin."
fi

# 3) Mevcut veri varsa onay al.
if docker volume inspect "$VOLUME" >/dev/null 2>&1 \
   && docker run --rm -v "$VOLUME":/veri:ro --entrypoint sh "$IMAJ" -c 'test -f /veri/database.sqlite'; then
  if [ "$EVET" = 0 ]; then
    echo
    echo "⚠️  Bu bilgisayarda zaten n8n verisi var. Hesap, workflow'lar ve"
    echo "   çalıştırma geçmişi SİLİNİP yedektekiyle değiştirilecek."
    read -rp "   Devam etmek için EVET yazın: " ONAY
    [ "$ONAY" = "EVET" ] || hata "İptal edildi, hiçbir şey değişmedi."
  fi
fi

# 4) Yerine koy.
bilgi "n8n durduruluyor…"
docker compose down >/dev/null 2>&1 || true

if [ -f .env ] && ! cmp -s .env "$GECICI/paket/ortam.env"; then
  ESKI=".env.onceki-$(date +%Y%m%d-%H%M%S)"
  mv .env "$ESKI"
  echo "   Mevcut .env → $ESKI"
fi
cp "$GECICI/paket/ortam.env" .env

# Volume'u (yoksa) compose oluştursun ki sahipliği compose'ta kalsın.
docker compose create n8n >/dev/null 2>&1

bilgi "n8n verisi ve local-files/ geri yükleniyor…"
mkdir -p local-files
docker run --rm --user root \
  -v "$VOLUME":/veri -v "$GECICI":/g -v "$REPO/local-files":/lf \
  --entrypoint sh "$IMAJ" -c '
    set -e
    rm -rf /veri/* /veri/.[!.]* /veri/..?* 2>/dev/null || true
    tar xzf /g/paket/n8n_data.tar.gz -C /veri
    chown -R 1000:1000 /veri
    tar xzf /g/paket/local-files.tar.gz -C /lf'

bilgi "n8n başlatılıyor…"
docker compose up -d >/dev/null 2>&1
# Port docker-compose.yml'de değiştirilmiş olabilir; gerçeğini Docker'dan sor.
ADRES="$(docker compose port n8n 5678 2>/dev/null | sed 's/^127\.0\.0\.1:/localhost:/; s/^0\.0\.0\.0:/localhost:/')"
ADRES="${ADRES:-localhost:5678}"
for _ in $(seq 1 45); do
  # /healthz editörden önce hazır olur; panelin kendisi yanıt verene dek bekle.
  if curl -sf --max-time 2 -o /dev/null "http://$ADRES/" 2>/dev/null; then
    echo
    echo "✅ Geri yükleme tamam → http://$ADRES (eski hesabınızla girin)"
    exit 0
  fi
  sleep 2
done
echo "⚠️  Veri yerine kondu ama n8n 90 saniyede yanıt vermedi. Kontrol: docker compose logs n8n"
