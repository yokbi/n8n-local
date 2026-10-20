# ─────────────────────────────────────────────────────────────────────────────
# Şifreli yedeği bu bilgisayara geri yükler (Windows). Çalıştırmak için:
# araclar\geri-yukle.bat — Mac'te alınan yedekler de aynen açılır.
#
#   araclar\geri-yukle.bat                       → Google Drive\n8n-yedek\'teki en yeni yedek
#   araclar\geri-yukle.bat D:\n8n-yedek-….enc    → belirli bir yedek
#   araclar\geri-yukle.bat D:\n8n-yedek          → o klasördeki en yeni yedek
#   araclar\geri-yukle.bat --evet                → "üzerine yazılsın mı?" sorusunu atla
#
# Yeni bilgisayarda: Docker Desktop'ı kurup açın, repoyu indirin, bu betiği
# çalıştırın. Bu bilgisayarda zaten n8n verisi varsa SİLİNİP yedekle
# değiştirilir (önce sorulur). Ayrıntılar: araclar/geri-yukle.sh
# ─────────────────────────────────────────────────────────────────────────────

$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

function Hata([string]$m) { Write-Host "[hata] $m" -ForegroundColor Red; exit 1 }
function Bilgi([string]$m) { Write-Host "> $m" }

$Evet = $false
$Kaynak = ''
foreach ($a in $args) {
  if ($a -eq '--evet') { $Evet = $true }
  elseif ($a -eq '-h' -or $a -eq '--help') {
    Get-Content -Encoding UTF8 $PSCommandPath | Select-Object -Skip 1 -First 12 | ForEach-Object { $_ -replace '^# ?', '' }
    exit 0
  }
  else { $Kaynak = $a }
}

if ($Kaynak) {
  $Kaynak = [IO.Path]::GetFullPath([IO.Path]::Combine((Get-Location).Path, $Kaynak))
  if (-not (Test-Path $Kaynak)) { Hata "Bulunamadı: $Kaynak" }
}
$Araclar = $PSScriptRoot
$Repo = Split-Path -Parent $PSScriptRoot
Set-Location $Repo
. (Join-Path $PSScriptRoot 'yedek-klasoru.ps1')

if (-not $Kaynak) {
  $Kaynak = VarsayilanYedekKlasoru $Repo
  if (-not (Test-Path $Kaynak)) {
    Hata "Yedek klasörü yok: $Kaynak — Google Drive kurulu ve oturum açık mı? Klasörü argüman olarak da verebilirsiniz."
  }
}
if (Test-Path $Kaynak -PathType Container) {
  # Dosya adları tarihle başladığı için ada göre sıralamak = tarihe göre sıralamak.
  $f = Get-ChildItem -Path $Kaynak -Filter 'n8n-yedek-*.enc' | Sort-Object Name | Select-Object -Last 1
  if (-not $f) { Hata "$Kaynak içinde n8n-yedek-*.enc bulunamadı." }
  $Dosya = $f.FullName
} else {
  $Dosya = $Kaynak
}
Write-Host "Yedek: $Dosya"

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Hata 'Docker bulunamadı. Docker Desktop kurulu mu?' }
docker info *> $null
if ($LASTEXITCODE -ne 0) { Hata "Docker çalışmıyor. Docker Desktop'ı açıp tekrar deneyin." }
$m = docker compose config 2>$null | Select-String -Pattern '^name:\s*(\S+)' | Select-Object -First 1
$Proje = if ($m) { $m.Matches[0].Groups[1].Value } else { 'n8n' }
$Volume = "${Proje}_n8n_data"
$m = docker compose config --images 2>$null | Select-String -Pattern 'n8nio/n8n' | Select-Object -First 1
if (-not $m) { Hata 'docker-compose.yml içinde n8n imajı bulunamadı.' }
$Imaj = $m.Line.Trim()

# 1) n8n programı: makinede yoksa yedeğin yanındaki dosyadan, o da yoksa internetten.
docker image inspect $Imaj *> $null
if ($LASTEXITCODE -ne 0) {
  $ImajDosya = Join-Path (Join-Path (Split-Path -Parent $Dosya) 'imaj') ('n8n-' + $Imaj.Split(':')[-1] + '.tar.gz')
  if (Test-Path $ImajDosya) {
    Bilgi "n8n imajı yedekten yükleniyor ($(Split-Path -Leaf $ImajDosya))..."
    docker load -i $ImajDosya *> $null
    if ($LASTEXITCODE -ne 0) { Hata 'İmaj yüklenemedi.' }
  } else {
    Bilgi "n8n imajı indiriliyor ($Imaj)..."
    docker pull $Imaj *> $null
    if ($LASTEXITCODE -ne 0) { Hata "İmaj indirilemedi ve $ImajDosya de yok." }
  }
}

if ($env:YEDEK_PAROLA) {
  $Parola = $env:YEDEK_PAROLA
} else {
  $p = Read-Host -AsSecureString -Prompt 'Yedek parolası'
  $Parola = (New-Object System.Net.NetworkCredential('', $p)).Password
}

$Gecici = Join-Path ([IO.Path]::GetTempPath()) ('n8n-geri-' + [guid]::NewGuid().ToString('N'))
$Paket = Join-Path $Gecici 'paket'
New-Item -ItemType Directory -Force -Path $Gecici | Out-Null

try {
  # 2) Çöz ve aç — bu bilgisayardaki hiçbir şeye dokunmadan. Parola yanlışsa
  #    burada durur. (Kopyalamak, Drive'da inmemiş dosyanın inmesini de sağlar.)
  Bilgi 'Yedek çözülüyor...'
  Copy-Item $Dosya (Join-Path $Gecici 'yedek.enc')
  $env:YEDEK_PAROLA = $Parola
  docker run --rm --user root -e YEDEK_PAROLA -v "${Gecici}:/g" -v "${Araclar}:/araclar:ro" `
    --entrypoint sh $Imaj -c 'set -e; node /araclar/sifre.js coz /g/yedek.enc /g/paket.tar.gz; mkdir /g/paket; tar xzf /g/paket.tar.gz -C /g/paket'
  if ($LASTEXITCODE -ne 0) { exit 1 }
  Remove-Item Env:YEDEK_PAROLA -ErrorAction SilentlyContinue
  if (-not ((Test-Path (Join-Path $Paket 'n8n_data.tar.gz')) -and (Test-Path (Join-Path $Paket 'ortam.env')))) {
    Hata 'Yedeğin içi eksik (n8n_data.tar.gz / ortam.env yok).'
  }
  $BilgiDosya = Join-Path $Paket 'BILGI.txt'
  if (Test-Path $BilgiDosya) {
    $bilgiMetni = [IO.File]::ReadAllText($BilgiDosya, [Text.Encoding]::UTF8)
    $bilgiMetni -split "`r?`n" | Where-Object { $_ } | ForEach-Object { Write-Host "   $_" }
    $mm = [regex]::Match($bilgiMetni, '(?m)^\S*maj\s*:\s*(\S+)')
    if ($mm.Success -and $mm.Groups[1].Value -ne $Imaj) {
      Write-Host "  [uyari] Yedek $($mm.Groups[1].Value) ile alınmış, burada $Imaj kurulu." -ForegroundColor Yellow
      Write-Host '          Eski sürüme geri yükleme sorun çıkarabilir; docker-compose.yml''deki sürümü eşitleyin.' -ForegroundColor Yellow
    }
  }

  # 3) Mevcut veri varsa onay al.
  docker volume inspect $Volume *> $null
  if ($LASTEXITCODE -eq 0) {
    docker run --rm -v "${Volume}:/veri:ro" --entrypoint sh $Imaj -c 'test -f /veri/database.sqlite' *> $null
    if ($LASTEXITCODE -eq 0 -and -not $Evet) {
      Write-Host ''
      Write-Host '[dikkat] Bu bilgisayarda zaten n8n verisi var. Hesap, workflow''lar ve' -ForegroundColor Yellow
      Write-Host '         çalıştırma geçmişi SİLİNİP yedektekiyle değiştirilecek.' -ForegroundColor Yellow
      $onay = Read-Host -Prompt '         Devam etmek için EVET yazın'
      if ($onay -ne 'EVET') { Hata 'İptal edildi, hiçbir şey değişmedi.' }
    }
  }

  # 4) Yerine koy.
  Bilgi 'n8n durduruluyor...'
  docker compose down *> $null

  $envYol = Join-Path $Repo '.env'
  $yeniEnv = Join-Path $Paket 'ortam.env'
  if ((Test-Path $envYol) -and ((Get-FileHash $envYol).Hash -ne (Get-FileHash $yeniEnv).Hash)) {
    $eski = '.env.onceki-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
    Move-Item $envYol (Join-Path $Repo $eski)
    Write-Host "   Mevcut .env -> $eski"
  }
  Copy-Item $yeniEnv $envYol -Force

  # Volume'u (yoksa) compose oluştursun ki sahipliği compose'ta kalsın.
  docker compose create n8n *> $null

  Bilgi 'n8n verisi ve local-files geri yükleniyor...'
  $lf = Join-Path $Repo 'local-files'
  New-Item -ItemType Directory -Force -Path $lf | Out-Null
  $ic = 'set -e; rm -rf /veri/* /veri/.[!.]* /veri/..?* 2>/dev/null || true; ' +
        'tar xzf /g/paket/n8n_data.tar.gz -C /veri; chown -R 1000:1000 /veri; ' +
        'tar xzf /g/paket/local-files.tar.gz -C /lf'
  docker run --rm --user root -v "${Volume}:/veri" -v "${Gecici}:/g" -v "${lf}:/lf" `
    --entrypoint sh $Imaj -c $ic
  if ($LASTEXITCODE -ne 0) { Hata 'Geri yükleme sırasında hata oluştu.' }

  Bilgi 'n8n başlatılıyor...'
  docker compose up -d *> $null
  # Port docker-compose.yml'de değiştirilmiş olabilir; gerçeğini Docker'dan sor.
  $Adres = "$(docker compose port n8n 5678 2>$null)".Trim() -replace '^(127\.0\.0\.1|0\.0\.0\.0):', 'localhost:'
  if (-not $Adres) { $Adres = 'localhost:5678' }
  for ($i = 0; $i -lt 45; $i++) {
    try {
      # /healthz editörden önce hazır olur; panelin kendisi yanıt verene dek bekle.
      Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri "http://$Adres/" | Out-Null
      Write-Host ''
      Write-Host "[tamam] Geri yükleme bitti -> http://$Adres (eski hesabınızla girin)" -ForegroundColor Green
      exit 0
    } catch { Start-Sleep -Seconds 2 }
  }
  Write-Host "[uyari] Veri yerine kondu ama n8n 90 saniyede yanıt vermedi. Kontrol: docker compose logs n8n" -ForegroundColor Yellow
}
finally {
  Remove-Item Env:YEDEK_PAROLA -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $Gecici -ErrorAction SilentlyContinue
}
