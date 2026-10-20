# yedekle.ps1 ve geri-yukle.ps1'in ortak parçası (dot-source edilir): şifreli
# yedeklerin GitHub'daki ÖZEL bir depoda tutulması. Ek program gerekmez,
# yalnızca Git for Windows. Mantık araclar/yedek-deposu.sh ile aynıdır.
#
# Depo adresi: N8N_YEDEK_REPO ortam değişkeni; yoksa bu reponun origin
# adresinden türetilir (…/n8n-local.git → …/n8n-yedek.git).
# Yerel kopyası: <repo>\.yedek-deposu (git'e girmez).
#
# Depoda yalnızca son $DepoSakla yedek durur ve geçmiş her gönderimde tek
# commit'e indirilir. Gönderim --force-with-lease ile yapılır: arada başka
# makine yedek göndermişse onun üzerine yazılmaz, betik durur.
#
# Çağıran betikte $Repo, Hata ve Bilgi tanımlı olmalı.

$DepoSakla = 10
$DepoDal = 'main'
$DepoSinirMB = 95   # GitHub tek dosyada 100 MB'ı reddeder

function DepoUrl {
  if ($env:N8N_YEDEK_REPO) { return $env:N8N_YEDEK_REPO }
  $origin = git -C $Repo remote get-url origin 2>$null
  if ($LASTEXITCODE -ne 0 -or -not $origin) { return $null }
  return ("$origin".Trim() -replace '[^/:]+$', 'n8n-yedek.git')
}

# Yerel kopyayı GitHub'dakiyle birebir aynı hâle getirir. $script:DepoUc,
# çekilen commit'tir (depo boşsa boş) — gönderirken "arada değişti mi" kontrolü.
function DepoHazirla {
  if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Hata 'git bulunamadı. Git for Windows kurulu mu?' }
  $script:DepoAdres = DepoUrl
  if (-not $script:DepoAdres) {
    Hata 'Yedek deposunun adresi bulunamadı. N8N_YEDEK_REPO=https://github.com/<kullanıcı>/n8n-yedek.git ayarlayın.'
  }
  $script:Depo = Join-Path $Repo '.yedek-deposu'
  if (-not (Test-Path (Join-Path $script:Depo '.git'))) {
    git init -q $script:Depo
    git -C $script:Depo remote add origin $script:DepoAdres
  } else {
    git -C $script:Depo remote set-url origin $script:DepoAdres
  }
  Bilgi "GitHub yedek deposu: $($script:DepoAdres)"
  git -C $script:Depo fetch -q --prune origin
  if ($LASTEXITCODE -ne 0) {
    Hata "Depoya ulaşılamadı. GitHub'da özel 'n8n-yedek' deposu açık mı, bu bilgisayarda GitHub'a giriş yapılmış mı?"
  }
  $uc = git -C $script:Depo rev-parse -q --verify "refs/remotes/origin/$DepoDal" 2>$null
  if ($LASTEXITCODE -eq 0 -and $uc) {
    $script:DepoUc = "$uc".Trim()
    git -C $script:Depo checkout -q -f -B $DepoDal "origin/$DepoDal"
  } else {
    $script:DepoUc = ''
    git -C $script:Depo symbolic-ref HEAD "refs/heads/$DepoDal"
    git -C $script:Depo read-tree --empty
  }
  git -C $script:Depo clean -qfdx
}

function DepoEnYeni {
  # Dosya adları tarihle başladığı için ada göre sıralamak = tarihe göre sıralamak.
  $f = Get-ChildItem -Path $script:Depo -Filter 'n8n-yedek-*.enc' -ErrorAction SilentlyContinue |
    Sort-Object Name | Select-Object -Last 1
  if ($f) { return $f.FullName }
  return $null
}

function DepoGonder([string]$dosya) {
  $ad = Split-Path -Leaf $dosya
  $mb = [math]::Floor((Get-Item $dosya).Length / 1MB)
  if ($mb -ge $DepoSinirMB) {
    Hata "Yedek $mb MB — GitHub'ın dosya sınırını aşıyor. Klasöre alın: araclar\yedekle.bat E:\n8n-yedek"
  }
  Copy-Item $dosya (Join-Path $script:Depo $ad)
  Get-ChildItem -Path $script:Depo -Filter 'n8n-yedek-*.enc' | Sort-Object Name -Descending |
    Select-Object -Skip $DepoSakla | Remove-Item -Force
  $utf8 = New-Object Text.UTF8Encoding($false)
  [IO.File]::WriteAllText((Join-Path $script:Depo '.gitattributes'), "*.enc binary`n", $utf8)
  [IO.File]::WriteAllText((Join-Path $script:Depo 'README.md'), ((
    '# n8n yedekleri',
    '',
    "n8n-local'in ``araclar/yedekle`` betiğinin gönderdiği **şifreli** yedekler",
    '(AES-256, parolayla). Son 10 yedek tutulur; geçmiş her gönderimde sıfırlanır.',
    'Bu depo **özel** kalmalı.',
    '',
    'Geri yüklemek için n8n-local klasöründe: `./araclar/geri-yukle.sh`',
    '(Windows: `araclar\geri-yukle.bat`).'
  ) -join "`n") + "`n", $utf8)
  git -C $script:Depo add -A
  $agac = "$(git -C $script:Depo write-tree)".Trim()
  $mesaj = "Yedek: $ad ($([Environment]::MachineName))"
  $commit = "$(git -C $script:Depo -c user.name=n8n-yedek -c user.email=n8n-yedek@localhost commit-tree $agac -m $mesaj)".Trim()
  if (-not $commit) { Hata 'Commit oluşturulamadı.' }
  git -C $script:Depo update-ref "refs/heads/$DepoDal" $commit
  Bilgi "GitHub'a gönderiliyor..."
  git -C $script:Depo push -q "--force-with-lease=${DepoDal}:$($script:DepoUc)" origin $DepoDal
  if ($LASTEXITCODE -ne 0) {
    Hata 'Gönderilemedi. Başka bir makine az önce yedek göndermiş olabilir — betiği tekrar çalıştırın.'
  }
}
