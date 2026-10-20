#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Tam yedek: n8n'i başka bir bilgisayarda (internet/n8n şirketi olmadan bile)
# aynen ayağa kaldırmak için gereken her şeyi tarihli bir klasöre koyar.
#
#   ./araclar/yedekle.sh                       → ./yedekler/<tarih>/
#   ./araclar/yedekle.sh /Volumes/Disk/n8n     → harici disk, iCloud klasörü vb.
#   ./araclar/yedekle.sh --imajsiz             → Docker imajını atla
#
# Klasörde ne olur:
#   n8n_data.tar.gz    hesap, workflow'lar, çalıştırma geçmişi, şifreli
#                      credential'lar (Docker volume'unun tamamı)
#   workflows.json     workflow'ların okunabilir dışa aktarımı (her n8n'e
#                      içe aktarılabilir; volume açılmasa bile kurtarır)
#   local-files.tar.gz görev, harcama, not… dosyaları (local-files/yedek hariç)
#   ortam.env          .env kopyası — ŞİFRELEME ANAHTARI burada, gizli tutun
#   GERI-YUKLE.txt     geri yükleme adımları
# Ayrıca bir kez: <hedef>/imaj/n8n-<sürüm>.tar.gz — n8n programının kendisi.
#
# Volume tutarlı kopyalansın diye n8n birkaç saniye durdurulur ve sonra
# yeniden başlatılır (o arada denk gelen zamanlanmış işler kaçabilir).
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

IMAJ_DAHIL=1
HEDEF_KOK=""
for arg in "$@"; do
  case "$arg" in
    --imajsiz) IMAJ_DAHIL=0 ;;
    -h|--help) sed -n '2,23p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) HEDEF_KOK="$arg" ;;
  esac
done

# Hedef, betiğin çağrıldığı klasöre göre çözülür; sonra repo köküne geçilir.
if [ -n "$HEDEF_KOK" ]; then
  mkdir -p "$HEDEF_KOK"
  HEDEF_KOK="$(cd "$HEDEF_KOK" && pwd)"
fi
cd "$(dirname "$0")/.."
REPO="$(pwd)"
HEDEF_KOK="${HEDEF_KOK:-$REPO/yedekler}"

# Compose'ta proje adı sabit ("name: n8n"), bu yüzden volume adı da sabittir.
VOLUME="n8n_n8n_data"

hata() { echo "❌ $*" >&2; exit 1; }
bilgi() { echo "▸ $*"; }

docker info >/dev/null 2>&1 || hata "Docker çalışmıyor. Docker Desktop'ı açıp tekrar deneyin."
docker volume inspect "$VOLUME" >/dev/null 2>&1 || hata "'$VOLUME' volume'u yok — n8n hiç başlatılmamış olabilir."
[ -f .env ] || hata ".env dosyası bulunamadı ($REPO/.env)."

IMAJ="$(docker compose config --images | grep -m1 'n8nio/n8n' || true)"
[ -n "$IMAJ" ] || hata "docker-compose.yml içinde n8n imajı bulunamadı."

TARIH="$(date +%Y-%m-%d_%H%M)"
HEDEF="$HEDEF_KOK/$TARIH"
[ -e "$HEDEF" ] && hata "$HEDEF zaten var; bir dakika sonra tekrar deneyin."
mkdir -p "$HEDEF"
chmod 700 "$HEDEF_KOK" "$HEDEF"   # .env kopyası içerdiği için yalnızca siz okuyun
echo "Yedek klasörü: $HEDEF"

CALISIYORDU=0
if [ -n "$(docker compose ps --status running -q n8n 2>/dev/null)" ]; then
  CALISIYORDU=1
fi

# Betik yarıda kesilse bile n8n kapalı kalmasın.
yeniden_baslat() {
  if [ "$CALISIYORDU" = 1 ] && [ -z "$(docker compose ps --status running -q n8n 2>/dev/null)" ]; then
    bilgi "n8n yeniden başlatılıyor…"
    docker compose start n8n >/dev/null
  fi
}
trap yeniden_baslat EXIT

# 1) Workflow'ların okunabilir kopyası — n8n çalışırken alınır.
if [ "$CALISIYORDU" = 1 ]; then
  bilgi "Workflow'lar dışa aktarılıyor…"
  if docker compose exec -T n8n sh -c \
       'rm -f /tmp/yedek-workflows.json && n8n export:workflow --all --output=/tmp/yedek-workflows.json' \
       >/dev/null 2>&1 \
     && docker compose cp n8n:/tmp/yedek-workflows.json "$HEDEF/workflows.json" >/dev/null 2>&1; then
    docker compose exec -T n8n rm -f /tmp/yedek-workflows.json || true
  else
    echo "  ⚠️  Dışa aktarma başarısız — atlandı (volume yedeği yine de hepsini içerir)."
  fi
else
  echo "  ⚠️  n8n çalışmıyor; workflows.json atlandı (volume yedeği yine de hepsini içerir)."
fi

# 2) Volume — n8n durdurulup kopyalanır, böylece SQLite yarım yazılmış olmaz.
if [ "$CALISIYORDU" = 1 ]; then
  bilgi "n8n kısa süreliğine durduruluyor…"
  docker compose stop n8n >/dev/null
fi
bilgi "n8n verisi (volume) paketleniyor…"
# Ayrı bir imaj indirmemek için n8n imajının kendi tar'ı kullanılır.
docker run --rm --user root --entrypoint sh \
  -v "$VOLUME":/veri:ro -v "$HEDEF":/yedek "$IMAJ" \
  -c 'tar czf /yedek/n8n_data.tar.gz -C /veri .'
yeniden_baslat

# 3) Yerel veri dosyaları ve .env
bilgi "local-files/ ve .env kopyalanıyor…"
tar czf "$HEDEF/local-files.tar.gz" --exclude='local-files/yedek' local-files
cp .env "$HEDEF/ortam.env"
chmod 600 "$HEDEF/ortam.env"

# 4) Docker imajı — sürüm başına bir kez yeterli.
if [ "$IMAJ_DAHIL" = 1 ]; then
  IMAJ_DOSYA="$HEDEF_KOK/imaj/n8n-${IMAJ##*:}.tar.gz"
  if [ -f "$IMAJ_DOSYA" ]; then
    bilgi "Docker imajı zaten yedekli: $IMAJ_DOSYA"
  elif docker image inspect "$IMAJ" >/dev/null 2>&1; then
    bilgi "Docker imajı kaydediliyor (ilk sefer, birkaç dakika sürebilir)…"
    mkdir -p "$HEDEF_KOK/imaj"
    docker save "$IMAJ" | gzip > "$IMAJ_DOSYA.part"
    mv "$IMAJ_DOSYA.part" "$IMAJ_DOSYA"
  else
    echo "  ⚠️  $IMAJ bu makinede yok; imaj yedeği atlandı."
  fi
fi

cat > "$HEDEF/GERI-YUKLE.txt" <<EOF
n8n yedeği — $TARIH
İmaj: $IMAJ

Geri yükleme (repo klasöründe, yani docker-compose.yml'nin yanında):

1) Gerekirse n8n programını yükleyin (internet/indirme sunucusu olmadan):
     docker load < ../imaj/n8n-${IMAJ##*:}.tar.gz

2) .env ve yerel dosyaları yerine koyun:
     cp <bu-klasör>/ortam.env .env
     tar xzf <bu-klasör>/local-files.tar.gz

3) n8n verisini (hesap, workflow'lar, credential'lar) geri yükleyin.
   DİKKAT: mevcut n8n verisinin ÜZERİNE yazar.
     docker compose down
     docker volume create $VOLUME
     docker run --rm --user root --entrypoint sh \\
       -v $VOLUME:/veri -v "<bu-klasör>":/yedek $IMAJ \\
       -c 'rm -rf /veri/* /veri/.[!.]* 2>/dev/null; tar xzf /yedek/n8n_data.tar.gz -C /veri && chown -R 1000:1000 /veri'
     docker compose up -d

4) http://localhost:5678 — eski hesabınızla girin.

Volume açılmazsa son çare: yeni bir n8n'de Workflows → ⋯ → Import from File
ile workflows.json'ı içe aktarın (credential'ları yeniden girmeniz gerekir).
EOF

trap - EXIT
echo
echo "✅ Yedek tamam: $HEDEF"
du -sh "$HEDEF" "$HEDEF_KOK/imaj" 2>/dev/null | sed 's/^/   /'
echo "   ortam.env şifreleme anahtarınızı içerir — klasörü güvenli bir yere (harici disk) kopyalayın."
