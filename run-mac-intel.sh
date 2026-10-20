#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# n8n-local — macOS (Intel) başlatma betiği
#
# Bu betik yalnızca Intel Mac (x86_64) içindir. Apple Silicon (M1/M2/M3/M4)
# bir Mac'teyseniz bunun yerine run-mac-apple-silicon.sh kullanın:
#   ./run-mac-apple-silicon.sh
#
# Kullanım:
#   ./run-mac-intel.sh        → n8n'i başlatır (http://localhost:5678)
#   ./run-mac-intel.sh --ai   → n8n + yerel AI (Ollama) profilini başlatır
#   ./run-mac-intel.sh --stop → n8n'i durdurur (veriler korunur)
#
# Ayrıntılı kurulum ve Türkçe rehber: RUNNING.md
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"

DOCKER_INSTALL_URL="https://www.docker.com/products/docker-desktop/"

info()  { printf '\033[1;34m[bilgi]\033[0m %s\n' "$1"; }
ok()    { printf '\033[1;32m[tamam]\033[0m %s\n' "$1"; }
err()   { printf '\033[1;31m[hata]\033[0m %s\n' "$1" >&2; }

# ── 0) --stop kısayolu ────────────────────────────────────────────────────
if [[ "${1:-}" == "--stop" ]]; then
  info "n8n durduruluyor (veriler korunur)..."
  docker compose down
  ok "Durduruldu."
  exit 0
fi

# ── 1) Docker kurulu mu? ──────────────────────────────────────────────────
if ! command -v docker >/dev/null 2>&1; then
  err "Docker bulunamadı."
  echo ""
  echo "  Docker Desktop indirme sayfasına gidin:"
  echo "  ${DOCKER_INSTALL_URL}"
  echo "  ve \"Mac with Intel chip\" (Intel Chip) düğmesini indirin."
  echo ""
  echo "  Apple Silicon (M1/M2/M3/M4) bir Mac kullanıyorsanız bu betik değil,"
  echo "  run-mac-apple-silicon.sh betiğini kullanın."
  echo ""
  echo "  Kurduktan sonra Docker Desktop uygulamasını bir kez açın, sonra bu"
  echo "  betiği tekrar çalıştırın: ./run-mac-intel.sh"
  exit 1
fi

# ── 2) Docker daemon çalışıyor mu? ────────────────────────────────────────
if ! docker info >/dev/null 2>&1; then
  err "Docker kurulu ama çalışmıyor."
  echo ""
  echo "  Docker Desktop uygulamasını (Launchpad / Applications) açın, balina"
  echo "  simgesi menü çubuğunda 'Docker Desktop is running' deyince bu"
  echo "  betiği tekrar çalıştırın: ./run-mac-intel.sh"
  exit 1
fi
ok "Docker çalışıyor."

# ── 3) docker compose komutu var mı? ──────────────────────────────────────
if ! docker compose version >/dev/null 2>&1; then
  err "'docker compose' bulunamadı. Docker Desktop'ı güncelleyin: ${DOCKER_INSTALL_URL}"
  exit 1
fi

# ── 4) .env dosyası ────────────────────────────────────────────────────────
if [[ ! -f .env ]]; then
  info ".env dosyası bulunamadı, .env.example kopyalanıyor..."
  cp .env.example .env
  # Rastgele şifreleme anahtarı üret ve otomatik yerleştir (openssl varsa).
  if command -v openssl >/dev/null 2>&1; then
    NEW_KEY=$(openssl rand -hex 32)
    # macOS/BSD sed: -i '' gerekir.
    sed -i '' "s/^N8N_ENCRYPTION_KEY=.*/N8N_ENCRYPTION_KEY=${NEW_KEY}/" .env
    ok ".env oluşturuldu ve N8N_ENCRYPTION_KEY otomatik üretildi."
  else
    ok ".env oluşturuldu."
    info "N8N_ENCRYPTION_KEY alanını .env dosyasında elle doldurmanız önerilir (openssl rand -hex 32)."
  fi
  info "Telegram botu gibi opsiyonel özellikler için .env dosyasını gözden geçirin."
else
  info ".env dosyası zaten mevcut, dokunulmadı."
fi

# ── 5) local-files örnek veri dosyaları ───────────────────────────────────
# Her ".ornek.json" için karşılığı yoksa bir çalışma kopyası oluşturulur.
# (Liste elle yazılmaz: yeni workflow'ların dosyaları da kendiliğinden gelir.)
for ornek in local-files/*.ornek.json; do
  [[ -e "$ornek" ]] || continue
  hedef="${ornek%.ornek.json}.json"
  if [[ ! -f "$hedef" ]]; then
    cp "$ornek" "$hedef"
    info "${hedef} oluşturuldu (örnek veriden)."
  fi
done

# ── 6) n8n'i başlat ────────────────────────────────────────────────────────
if [[ "${1:-}" == "--ai" ]]; then
  info "n8n + yerel AI (Ollama) başlatılıyor..."
  docker compose --profile ai up -d
  ok "Başlatıldı. Ollama modelini indirmeyi unutmayın:"
  echo "    docker exec -it ollama ollama pull qwen2.5:3b"
else
  info "n8n başlatılıyor..."
  docker compose up -d
fi

# ── 7) n8n hazır olana kadar bekle ────────────────────────────────────────
# "up -d" yalnızca konteyneri başlatır; n8n'in açılması (veritabanı,
# workflow'ların etkinleşmesi) 10-60 sn sürer. Bu sürede link bağlantı
# hatası ya da 404 verir, o yüzden editör gerçekten yanıt verene dek beklenir.
info "n8n'in açılması bekleniyor (ilk açılışta 1 dakikayı bulabilir)..."
hazir=0
for _ in $(seq 1 90); do
  if curl -fsS -o /dev/null --max-time 2 http://localhost:5678/ 2>/dev/null; then
    hazir=1
    break
  fi
  sleep 2
done
if [[ $hazir -ne 1 ]]; then
  err "n8n 3 dakika içinde açılmadı. Son kayıtlar:"
  docker compose logs --tail 30 n8n
  exit 1
fi

ok "n8n çalışıyor."
echo ""
echo "  Tarayıcıda açın: http://localhost:5678"
echo ""
echo "  Durdurmak için:  ./run-mac-intel.sh --stop   (veya: docker compose down)"
echo "  Ayrıntılı rehber: RUNNING.md"
