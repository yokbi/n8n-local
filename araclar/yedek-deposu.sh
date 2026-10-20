# yedekle.sh ve geri-yukle.sh'ın ortak parçası (source edilir): şifreli
# yedeklerin GitHub'daki ÖZEL bir depoda tutulması. Ek program gerekmez,
# yalnızca git.
#
# Depo adresi: N8N_YEDEK_REPO ortam değişkeni; yoksa bu reponun origin
# adresinden türetilir (…/n8n-local.git → …/n8n-yedek.git).
# Yerel kopyası: <repo>/.yedek-deposu (git'e girmez).
#
# Depoda yalnızca son DEPO_SAKLA yedek durur ve geçmiş her gönderimde tek
# commit'e indirilir — depo büyümez. Gönderim --force-with-lease ile yapılır:
# arada başka makine yedek göndermişse onun üzerine yazılmaz, betik durur.
#
# Çağıran betikte REPO, hata() ve bilgi() tanımlı olmalı.

DEPO_SAKLA=10
DEPO_DAL=main
DEPO_SINIR_MB=95   # GitHub tek dosyada 100 MB'ı reddeder

depo_url() {
  if [ -n "${N8N_YEDEK_REPO:-}" ]; then echo "$N8N_YEDEK_REPO"; return 0; fi
  local origin
  origin="$(git -C "$REPO" remote get-url origin 2>/dev/null)" || return 1
  echo "$origin" | sed -E 's#[^/:]+$#n8n-yedek.git#'
}

# Yerel kopyayı GitHub'dakiyle birebir aynı hâle getirir. DEPO_UC, çekilen
# commit'tir (depo boşsa boş) — gönderirken "arada değişti mi" kontrolü için.
depo_hazirla() {
  command -v git >/dev/null 2>&1 || hata "git bulunamadı."
  DEPO_URL="$(depo_url)" \
    || hata "Yedek deposunun adresi bulunamadı. N8N_YEDEK_REPO=https://github.com/<kullanıcı>/n8n-yedek.git ayarlayın."
  DEPO="$REPO/.yedek-deposu"
  if [ ! -d "$DEPO/.git" ]; then
    git init -q "$DEPO"
    git -C "$DEPO" remote add origin "$DEPO_URL"
  else
    git -C "$DEPO" remote set-url origin "$DEPO_URL"
  fi
  bilgi "GitHub yedek deposu: $DEPO_URL"
  git -C "$DEPO" fetch -q --prune origin \
    || hata "Depoya ulaşılamadı. GitHub'da özel 'n8n-yedek' deposu açık mı, bu bilgisayarda GitHub'a giriş yapılmış mı?"
  if DEPO_UC="$(git -C "$DEPO" rev-parse -q --verify "refs/remotes/origin/$DEPO_DAL")"; then
    git -C "$DEPO" checkout -q -f -B "$DEPO_DAL" "origin/$DEPO_DAL"
  else
    DEPO_UC=""
    git -C "$DEPO" symbolic-ref HEAD "refs/heads/$DEPO_DAL"
    git -C "$DEPO" read-tree --empty
  fi
  git -C "$DEPO" clean -qfdx
}

depo_en_yeni() {
  # Dosya adları tarihle başladığı için ada göre sıralamak = tarihe göre sıralamak.
  ls "$DEPO"/n8n-yedek-*.enc 2>/dev/null | sort | tail -1 || true
}

depo_gonder() {
  local dosya="$1" ad mb agac commit
  ad="$(basename "$dosya")"
  mb=$(( $(wc -c < "$dosya") / 1048576 ))
  [ "$mb" -lt "$DEPO_SINIR_MB" ] \
    || hata "Yedek $mb MB — GitHub'ın dosya sınırını aşıyor. Klasöre alın: ./araclar/yedekle.sh /Volumes/USB"
  cp "$dosya" "$DEPO/$ad"
  ls "$DEPO"/n8n-yedek-*.enc | sort -r | tail -n +$((DEPO_SAKLA + 1)) | while read -r eski; do
    rm -f "$eski"
  done
  printf '*.enc binary\n' > "$DEPO/.gitattributes"
  cat > "$DEPO/README.md" <<'EOF'
# n8n yedekleri

n8n-local'in `araclar/yedekle` betiğinin gönderdiği **şifreli** yedekler
(AES-256, parolayla). Son 10 yedek tutulur; geçmiş her gönderimde sıfırlanır.
Bu depo **özel** kalmalı.

Geri yüklemek için n8n-local klasöründe: `./araclar/geri-yukle.sh`
(Windows: `araclar\geri-yukle.bat`).
EOF
  git -C "$DEPO" add -A
  agac="$(git -C "$DEPO" write-tree)"
  commit="$(git -C "$DEPO" -c user.name=n8n-yedek -c user.email=n8n-yedek@localhost \
    commit-tree "$agac" -m "Yedek: $ad ($(hostname))")"
  git -C "$DEPO" update-ref "refs/heads/$DEPO_DAL" "$commit"
  bilgi "GitHub'a gönderiliyor…"
  git -C "$DEPO" push -q --force-with-lease="$DEPO_DAL:$DEPO_UC" origin "$DEPO_DAL" \
    || hata "Gönderilemedi. Başka bir makine az önce yedek göndermiş olabilir — betiği tekrar çalıştırın."
}
