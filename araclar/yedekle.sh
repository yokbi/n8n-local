#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Şifreli tam yedek (Mac/Linux). Windows sürümü: araclar\yedekle.bat
#
#   ./araclar/yedekle.sh                 → GitHub'daki özel n8n-yedek deposuna
#   ./araclar/yedekle.sh /Volumes/USB    → bir klasöre (USB, harici disk) + n8n imajı
#   ./araclar/yedekle.sh /Volumes/USB --imajsiz
#
# Sonuç TEK bir dosyadır: n8n-yedek-<tarih>.enc — parolanızla AES-256 şifreli.
# İçinde: n8n verisi (hesap, workflow'lar, şifreli credential'lar), okunabilir
# workflows.json, local-files/ (görev, harcama, not…) ve .env (şifreleme
# anahtarı). PAROLAYI UNUTURSANIZ YEDEK AÇILMAZ — bir şifre yöneticisinde saklayın.
#
# GitHub deposu: bu reponun sahibindeki "n8n-yedek" (ÖZEL olmalı; başka bir
# depo için N8N_YEDEK_REPO). Depoda son 10 yedek tutulur.
# Klasöre alınırken sürüm başına bir kez imaj/n8n-<sürüm>.tar.gz de konur:
# n8n programının kendisi (GitHub'ın 100 MB sınırı yüzünden depoya konmaz).
#
# Geri yükleme: ./araclar/geri-yukle.sh
# Volume tutarlı kopyalansın diye n8n birkaç saniye durdurulup yeniden başlatılır.
# Parolayı sormadan çalıştırmak için: YEDEK_PAROLA=… ./araclar/yedekle.sh
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

IMAJ_DAHIL=1
HEDEF=""
for arg in "$@"; do
  case "$arg" in
    --imajsiz) IMAJ_DAHIL=0 ;;
    -h|--help) awk 'NR>2 && /^# ─/{exit} NR>2{sub(/^# ?/,""); print}' "$0"; exit 0 ;;
    *) HEDEF="$arg" ;;
  esac
done

# Hedef, betiğin çağrıldığı klasöre göre çözülür; sonra repo köküne geçilir.
if [ -n "$HEDEF" ]; then
  mkdir -p "$HEDEF"
  HEDEF="$(cd "$HEDEF" && pwd)"
fi
cd "$(dirname "$0")/.."
REPO="$(pwd)"

hata() { echo "❌ $*" >&2; exit 1; }
bilgi() { echo "▸ $*"; }
# shellcheck source=yedek-deposu.sh
. "$REPO/araclar/yedek-deposu.sh"

docker info >/dev/null 2>&1 || hata "Docker çalışmıyor. Docker Desktop'ı açıp tekrar deneyin."
[ -f .env ] || hata ".env dosyası bulunamadı ($REPO/.env)."

PROJE="$(docker compose config 2>/dev/null | awk '/^name:/{print $2; exit}')"
VOLUME="${PROJE:-n8n}_n8n_data"
IMAJ="$(docker compose config --images 2>/dev/null | grep -m1 'n8nio/n8n' || true)"
[ -n "$IMAJ" ] || hata "docker-compose.yml içinde n8n imajı bulunamadı."
docker volume inspect "$VOLUME" >/dev/null 2>&1 || hata "'$VOLUME' volume'u yok — n8n hiç başlatılmamış olabilir."
docker image inspect "$IMAJ" >/dev/null 2>&1 || hata "$IMAJ bu makinede yok; önce 'docker compose up -d' deyin."

AD="n8n-yedek-$(date +%Y-%m-%d_%H%M).enc"
if [ -n "$HEDEF" ]; then
  [ -e "$HEDEF/$AD" ] && hata "$HEDEF/$AD zaten var; bir dakika sonra tekrar deneyin."
else
  depo_hazirla   # GitHub'a ulaşılamıyorsa n8n'e dokunmadan burada durur
  [ -e "$DEPO/$AD" ] && hata "$AD depoda zaten var; bir dakika sonra tekrar deneyin."
fi

if [ -n "${YEDEK_PAROLA:-}" ]; then
  PAROLA="$YEDEK_PAROLA"
else
  read -rsp "Yedek parolası: " PAROLA; echo
  read -rsp "Parola (tekrar): " PAROLA2; echo
  [ "$PAROLA" = "$PAROLA2" ] || hata "Parolalar uyuşmuyor."
fi
[ ${#PAROLA} -ge 8 ] || hata "Parola en az 8 karakter olmalı."
export YEDEK_PAROLA="$PAROLA"

# Şifresiz ara dosyalar (içinde .env var) yerel geçici klasörde hazırlanır,
# iş bitince silinir. Docker yalnızca buraya yazar.
GECICI="$(mktemp -d)"
mkdir "$GECICI/paket"

CALISIYORDU=0
[ -n "$(docker compose ps --status running -q n8n 2>/dev/null)" ] && CALISIYORDU=1

yeniden_baslat() {
  if [ "$CALISIYORDU" = 1 ] && [ -z "$(docker compose ps --status running -q n8n 2>/dev/null)" ]; then
    bilgi "n8n yeniden başlatılıyor…"
    docker compose start n8n >/dev/null 2>&1
  fi
}
temizle() { yeniden_baslat; rm -rf "$GECICI"; }
trap temizle EXIT   # yarıda kesilse bile n8n kapalı, ara dosyalar ortada kalmaz

# 1) Workflow'ların okunabilir kopyası — n8n çalışırken alınır.
if [ "$CALISIYORDU" = 1 ]; then
  bilgi "Workflow'lar dışa aktarılıyor…"
  if docker compose exec -T n8n sh -c \
       'rm -f /tmp/yedek-workflows.json && n8n export:workflow --all --output=/tmp/yedek-workflows.json' \
       >/dev/null 2>&1 \
     && docker compose cp n8n:/tmp/yedek-workflows.json "$GECICI/paket/workflows.json" >/dev/null 2>&1; then
    docker compose exec -T n8n rm -f /tmp/yedek-workflows.json || true
  else
    echo "  ⚠️  Dışa aktarma başarısız — atlandı (n8n verisi yine de hepsini içerir)."
  fi
else
  echo "  ⚠️  n8n çalışmıyor; workflows.json atlandı (n8n verisi yine de hepsini içerir)."
fi

cp .env "$GECICI/paket/ortam.env"
cat > "$GECICI/paket/BILGI.txt" <<EOF
n8n yedeği
Tarih  : $(date '+%Y-%m-%d %H:%M')
Makine : $(hostname)
İmaj   : $IMAJ
Geri yükleme: repo klasöründe ./araclar/geri-yukle.sh (Windows: araclar\\geri-yukle.bat)
EOF

# 2) Paketle ve şifrele — volume tutarlı olsun diye n8n bu sırada kapalı.
#    Her şey n8n imajının içinde yapılır (tar + node), Windows sürümüyle aynı.
if [ "$CALISIYORDU" = 1 ]; then
  bilgi "n8n kısa süreliğine durduruluyor…"
  docker compose stop n8n >/dev/null 2>&1
fi
bilgi "Paketleniyor ve şifreleniyor…"
docker run --rm --user root -e YEDEK_PAROLA -e YEDEK_AD="$AD" \
  -v "$VOLUME":/veri:ro -v "$REPO/local-files":/lf:ro \
  -v "$REPO/araclar":/araclar:ro -v "$GECICI":/g \
  --entrypoint sh "$IMAJ" -c '
    set -e
    tar czf /g/paket/n8n_data.tar.gz -C /veri .
    tar czf /g/paket/local-files.tar.gz --exclude=./yedek -C /lf .
    tar czf /g/paket.tar.gz -C /g/paket .
    node /araclar/sifre.js sifrele /g/paket.tar.gz /g/$YEDEK_AD'
yeniden_baslat

# 3) Yerine koy: GitHub deposu ya da verilen klasör.
BOYUT="$(du -h "$GECICI/$AD" | cut -f1)"
if [ -z "$HEDEF" ]; then
  depo_gonder "$GECICI/$AD"
  echo
  echo "✅ Yedek GitHub'a gönderildi: $AD ($BOYUT)"
  echo "   Depoda $(ls "$DEPO"/n8n-yedek-*.enc | wc -l | tr -d ' ') yedek var (en fazla $DEPO_SAKLA tutulur)."
else
  cp "$GECICI/$AD" "$HEDEF/$AD.part"
  mv "$HEDEF/$AD.part" "$HEDEF/$AD"
  if [ "$IMAJ_DAHIL" = 1 ]; then
    IMAJ_DOSYA="$HEDEF/imaj/n8n-${IMAJ##*:}.tar.gz"
    if [ -f "$IMAJ_DOSYA" ]; then
      bilgi "Docker imajı zaten yedekli: imaj/$(basename "$IMAJ_DOSYA")"
    else
      bilgi "Docker imajı kaydediliyor (ilk sefer, ~1 dakika, ~370 MB)…"
      mkdir -p "$HEDEF/imaj"
      docker save "$IMAJ" | gzip > "$IMAJ_DOSYA.part"
      mv "$IMAJ_DOSYA.part" "$IMAJ_DOSYA"
    fi
  fi
  echo
  echo "✅ Yedek tamam: $HEDEF/$AD ($BOYUT)"
  echo "   Bu klasörde $(ls "$HEDEF"/n8n-yedek-*.enc | wc -l | tr -d ' ') yedek var."
fi
echo "   Geri yüklemek için parolanız gerekir — unutursanız yedek açılmaz."
