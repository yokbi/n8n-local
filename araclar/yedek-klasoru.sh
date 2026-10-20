# yedekle.sh ve geri-yukle.sh'ın ortak parçası (source edilir): varsayılan
# yedek klasörü. Sıra: N8N_YEDEK_KLASORU ortam değişkeni → Google Drive'daki
# n8n-yedek klasörü → repodaki ./yedekler
#
# Google Drive for Desktop, Mac'te Drive'ı şuraya bağlar:
#   ~/Library/CloudStorage/GoogleDrive-<hesap>/My Drive   (Türkçe: "Drive'ım")
# Eski sürümler /Volumes/GoogleDrive/My Drive kullanırdı.

google_drive_bul() {
  local hesap alt
  for hesap in "$HOME"/Library/CloudStorage/GoogleDrive-* /Volumes/GoogleDrive; do
    [ -d "$hesap" ] || continue
    for alt in "My Drive" "Drive'ım" "Drive’ım"; do
      if [ -d "$hesap/$alt" ]; then echo "$hesap/$alt"; return 0; fi
    done
    # Başka bir dilde: "Shared drives / Ortak Drive'lar" dışındaki ilk klasör.
    for alt in "$hesap"/*/; do
      case "$(basename "$alt")" in *Shared*|*Ortak*|*paylaş*|*Paylaş*) continue ;; esac
      [ -d "$alt" ] && { echo "${alt%/}"; return 0; }
    done
  done
  return 1
}

varsayilan_yedek_klasoru() {
  local drive
  if [ -n "${N8N_YEDEK_KLASORU:-}" ]; then echo "$N8N_YEDEK_KLASORU"
  elif drive="$(google_drive_bul)"; then echo "$drive/n8n-yedek"
  else echo "$1/yedekler"
  fi
}
