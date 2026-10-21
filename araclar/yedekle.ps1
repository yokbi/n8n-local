# ─────────────────────────────────────────────────────────────────────────────
# Şifreli tam yedek (Windows). Çalıştırmak için: araclar\yedekle.bat
# Mac/Linux karşılığı araclar/yedekle.sh ile birebir aynı dosyayı üretir;
# biri ile alınan yedek diğerinde geri yüklenebilir.
#
#   araclar\yedekle.bat                  → GitHub'daki özel n8n-yedek deposuna
#   araclar\yedekle.bat E:\n8n-yedek     → bir klasöre (USB, harici disk) + n8n imajı
#   araclar\yedekle.bat E:\n8n-yedek --imajsiz
#
# Sonuç TEK bir dosyadır: n8n-yedek-<tarih>.enc — parolanızla AES-256 şifreli.
# PAROLAYI UNUTURSANIZ YEDEK AÇILMAZ — bir şifre yöneticisinde saklayın.
# Ayrıntılar: araclar/yedekle.sh başındaki açıklama.
# ─────────────────────────────────────────────────────────────────────────────

# Not: Windows PowerShell 5.1'de docker'ın stderr çıktısı "Stop" ile hataya
# dönüşür; bu yüzden Continue + $LASTEXITCODE kontrolü kullanılıyor.
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}

function Hata([string]$m) { Write-Host "[hata] $m" -ForegroundColor Red; exit 1 }
function Bilgi([string]$m) { Write-Host "> $m" }
function Uyari([string]$m) { Write-Host "  [uyari] $m" -ForegroundColor Yellow }
function UTF8Yaz([string]$yol, [string]$metin) {
  [IO.File]::WriteAllText($yol, $metin, (New-Object Text.UTF8Encoding($false)))
}

$ImajDahil = $true
$Hedef = ''
foreach ($a in $args) {
  if ($a -eq '--imajsiz') { $ImajDahil = $false }
  elseif ($a -eq '-h' -or $a -eq '--help') {
    Get-Content -Encoding UTF8 $PSCommandPath | Select-Object -Skip 1 -First 11 | ForEach-Object { $_ -replace '^# ?', '' }
    exit 0
  }
  else { $Hedef = $a }
}

# Hedef, betiğin çağrıldığı klasöre göre çözülür; sonra repo köküne geçilir.
if ($Hedef) {
  $Hedef = [IO.Path]::GetFullPath([IO.Path]::Combine((Get-Location).Path, $Hedef))
  New-Item -ItemType Directory -Force -Path $Hedef | Out-Null
}
$Araclar = $PSScriptRoot
$Repo = Split-Path -Parent $PSScriptRoot
Set-Location $Repo
. (Join-Path $PSScriptRoot 'yedek-deposu.ps1')

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Hata 'Docker bulunamadı. Docker Desktop kurulu mu?' }
docker info *> $null
if ($LASTEXITCODE -ne 0) { Hata "Docker çalışmıyor. Docker Desktop'ı açıp tekrar deneyin." }
if (-not (Test-Path (Join-Path $Repo '.env'))) { Hata ".env dosyası bulunamadı ($Repo\.env)." }

$m = docker compose config 2>$null | Select-String -Pattern '^name:\s*(\S+)' | Select-Object -First 1
$Proje = if ($m) { $m.Matches[0].Groups[1].Value } else { 'n8n' }
$Volume = "${Proje}_n8n_data"
$m = docker compose config --images 2>$null | Select-String -Pattern 'n8nio/n8n' | Select-Object -First 1
if (-not $m) { Hata 'docker-compose.yml içinde n8n imajı bulunamadı.' }
$Imaj = $m.Line.Trim()
docker volume inspect $Volume *> $null
if ($LASTEXITCODE -ne 0) { Hata "'$Volume' volume'u yok — n8n hiç başlatılmamış olabilir." }
docker image inspect $Imaj *> $null
if ($LASTEXITCODE -ne 0) { Hata "$Imaj bu makinede yok; önce run-windows.bat ile n8n'i başlatın." }

$Ad = 'n8n-yedek-' + (Get-Date -Format 'yyyy-MM-dd_HHmm') + '.enc'
if ($Hedef) {
  if (Test-Path (Join-Path $Hedef $Ad)) { Hata "$Ad zaten var; bir dakika sonra tekrar deneyin." }
} else {
  DepoHazirla   # GitHub'a ulaşılamıyorsa n8n'e dokunmadan burada durur
  if (Test-Path (Join-Path $Depo $Ad)) { Hata "$Ad depoda zaten var; bir dakika sonra tekrar deneyin." }
}

if ($env:YEDEK_PAROLA) {
  $Parola = $env:YEDEK_PAROLA
} else {
  $p1 = Read-Host -AsSecureString -Prompt 'Yedek parolası'
  $p2 = Read-Host -AsSecureString -Prompt 'Parola (tekrar)'
  $Parola = (New-Object System.Net.NetworkCredential('', $p1)).Password
  if ($Parola -cne (New-Object System.Net.NetworkCredential('', $p2)).Password) { Hata 'Parolalar uyuşmuyor.' }
}
if ($Parola.Length -lt 8) { Hata 'Parola en az 8 karakter olmalı.' }

# Şifresiz ara dosyalar (içinde .env var) yerel geçici klasörde hazırlanır,
# iş bitince silinir. Docker yalnızca buraya yazar.
$Gecici = Join-Path ([IO.Path]::GetTempPath()) ('n8n-yedek-' + [guid]::NewGuid().ToString('N'))
$Paket = Join-Path $Gecici 'paket'
New-Item -ItemType Directory -Force -Path $Paket | Out-Null

$Calisiyordu = [bool](docker compose ps --status running -q n8n 2>$null)

function YenidenBaslat {
  if ($Calisiyordu -and -not (docker compose ps --status running -q n8n 2>$null)) {
    Bilgi "n8n yeniden başlatılıyor..."
    docker compose start n8n *> $null
  }
}

try {
  # 1) Workflow'ların okunabilir kopyası — n8n çalışırken alınır.
  if ($Calisiyordu) {
    Bilgi "Workflow'lar dışa aktarılıyor..."
    docker compose exec -T n8n sh -c 'rm -f /tmp/yedek-workflows.json && n8n export:workflow --all --output=/tmp/yedek-workflows.json' *> $null
    if ($LASTEXITCODE -eq 0) {
      docker compose cp n8n:/tmp/yedek-workflows.json (Join-Path $Paket 'workflows.json') *> $null
      docker compose exec -T n8n rm -f /tmp/yedek-workflows.json *> $null
    }
    if (-not (Test-Path (Join-Path $Paket 'workflows.json'))) {
      Uyari 'Dışa aktarma başarısız — atlandı (n8n verisi yine de hepsini içerir).'
    }
  } else {
    Uyari "n8n çalışmıyor; workflows.json atlandı (n8n verisi yine de hepsini içerir)."
  }

  Copy-Item (Join-Path $Repo '.env') (Join-Path $Paket 'ortam.env')
  UTF8Yaz (Join-Path $Paket 'BILGI.txt') (((
    'n8n yedeği',
    ('Tarih  : ' + (Get-Date -Format 'yyyy-MM-dd HH:mm')),
    ('Makine : ' + [Environment]::MachineName),
    ('İmaj   : ' + $Imaj),
    'Geri yükleme: repo klasöründe araclar\geri-yukle.bat (Mac: ./araclar/geri-yukle.sh)'
  ) -join "`n") + "`n")

  # 2) Paketle ve şifrele — volume tutarlı olsun diye n8n bu sırada kapalı.
  if ($Calisiyordu) {
    Bilgi 'n8n kısa süreliğine durduruluyor...'
    docker compose stop n8n *> $null
  }
  Bilgi 'Paketleniyor ve şifreleniyor...'
  $env:YEDEK_PAROLA = $Parola
  $env:YEDEK_AD = $Ad
  # PowerShell 5.1 içinde çift tırnak geçen argümanları bozar; iç komutta yok.
  $ic = 'set -e; tar czf /g/paket/n8n_data.tar.gz -C /veri .; ' +
        'tar czf /g/paket/local-files.tar.gz --exclude=./yedek -C /lf .; ' +
        'tar czf /g/paket.tar.gz -C /g/paket .; ' +
        'node /araclar/sifre.js sifrele /g/paket.tar.gz /g/$YEDEK_AD'
  docker run --rm --user root -e YEDEK_PAROLA -e YEDEK_AD `
    -v "${Volume}:/veri:ro" -v "$(Join-Path $Repo 'local-files'):/lf:ro" `
    -v "${Araclar}:/araclar:ro" -v "${Gecici}:/g" `
    --entrypoint sh $Imaj -c $ic
  if ($LASTEXITCODE -ne 0) { Hata 'Paketleme/şifreleme başarısız.' }
  YenidenBaslat

  # 3) Yerine koy: GitHub deposu ya da verilen klasör.
  $Sifreli = Join-Path $Gecici $Ad
  $boyut = '{0:N1} MB' -f ((Get-Item $Sifreli).Length / 1MB)
  if (-not $Hedef) {
    DepoGonder $Sifreli
    $adet = @(Get-ChildItem -Path $Depo -Filter 'n8n-yedek-*.enc').Count
    Write-Host ''
    Write-Host "[tamam] Yedek GitHub'a gönderildi: $Ad ($boyut)" -ForegroundColor Green
    Write-Host "   Depoda $adet yedek var (en fazla $DepoSakla tutulur)."
  } else {
    Copy-Item $Sifreli (Join-Path $Hedef "$Ad.part")
    Move-Item (Join-Path $Hedef "$Ad.part") (Join-Path $Hedef $Ad)
    if ($ImajDahil) {
      $ImajKlasor = Join-Path $Hedef 'imaj'
      $ImajAd = 'n8n-' + $Imaj.Split(':')[-1] + '.tar.gz'
      if (Test-Path (Join-Path $ImajKlasor $ImajAd)) {
        Bilgi "Docker imajı zaten yedekli: imaj\$ImajAd"
      } else {
        Bilgi 'Docker imajı kaydediliyor (ilk sefer, birkaç dakika, ~370 MB)...'
        New-Item -ItemType Directory -Force -Path $ImajKlasor | Out-Null
        docker save -o (Join-Path $Gecici 'imaj.tar') $Imaj
        if ($LASTEXITCODE -ne 0) { Hata 'docker save başarısız.' }
        # Windows'ta gzip yok; sıkıştırma da imajın içinde yapılır.
        $env:IMAJ_AD = $ImajAd
        docker run --rm -e IMAJ_AD -v "${Gecici}:/g" --entrypoint sh $Imaj `
          -c 'gzip -c /g/imaj.tar > /g/$IMAJ_AD && rm /g/imaj.tar'
        if ($LASTEXITCODE -ne 0) { Hata 'İmaj sıkıştırılamadı.' }
        Copy-Item (Join-Path $Gecici $ImajAd) (Join-Path $ImajKlasor "$ImajAd.part")
        Move-Item (Join-Path $ImajKlasor "$ImajAd.part") (Join-Path $ImajKlasor $ImajAd)
      }
    }
    $adet = @(Get-ChildItem -Path $Hedef -Filter 'n8n-yedek-*.enc').Count
    Write-Host ''
    Write-Host "[tamam] Yedek: $(Join-Path $Hedef $Ad) ($boyut)" -ForegroundColor Green
    Write-Host "   Bu klasörde $adet yedek var."
  }
  Write-Host '   Geri yüklemek için parolanız gerekir — unutursanız yedek açılmaz.'
}
finally {
  YenidenBaslat
  Remove-Item Env:YEDEK_PAROLA, Env:YEDEK_AD, Env:IMAJ_AD -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $Gecici -ErrorAction SilentlyContinue
}
