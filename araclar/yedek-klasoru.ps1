# yedekle.ps1 ve geri-yukle.ps1'in ortak parçası (dot-source edilir):
# varsayılan yedek klasörü. Sıra: N8N_YEDEK_KLASORU ortam değişkeni →
# Google Drive'daki n8n-yedek klasörü → repodaki .\yedekler
#
# Google Drive for Desktop, Windows'ta Drive'ı sanal bir sürücü olarak bağlar
# (genelde G:\My Drive, Türkçe arayüzde G:\Drive'ım); "yansıtma" modunda
# %USERPROFILE%\My Drive olur. Harf değişebileceği için tüm sürücülere bakılır.

function GoogleDriveBul {
  # PowerShell ’ işaretini de tırnak sayar; o yüzden karakter kodla eklenir.
  $adlar = @('My Drive', "Drive'ım", ('Drive' + [char]0x2019 + 'ım'))
  $kokler = @()
  foreach ($s in (Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue)) {
    if ($s.Root -match '^[A-Za-z]:\\$') { $kokler += $s.Root }
  }
  if ($env:USERPROFILE) { $kokler += $env:USERPROFILE }
  # PowerShell 7 ile Mac'te çalıştırılırsa
  if ($env:HOME) {
    $kokler += @(Get-ChildItem -Path (Join-Path $env:HOME 'Library/CloudStorage') -Filter 'GoogleDrive-*' -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
  }
  foreach ($k in $kokler) {
    foreach ($a in $adlar) {
      $p = Join-Path $k $a
      if (Test-Path -LiteralPath $p -PathType Container -ErrorAction SilentlyContinue) { return $p }
    }
  }
  # Başka bir dilde: Google Drive olduğu bilinen köklerde (sürücü etiketi
  # "Google Drive" ya da Mac'teki GoogleDrive-* klasörü) "Shared drives /
  # Ortak Drive'lar" dışındaki ilk klasör.
  $driveKokleri = @(Get-PSDrive -PSProvider FileSystem -ErrorAction SilentlyContinue |
    Where-Object { $_.Description -match 'Google' } | ForEach-Object { $_.Root })
  $driveKokleri += @($kokler | Where-Object { (Split-Path -Leaf $_) -like 'GoogleDrive-*' })
  foreach ($k in $driveKokleri) {
    $alt = Get-ChildItem -LiteralPath $k -Directory -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -notmatch 'Shared|Ortak|[Pp]aylaş' -and -not $_.Name.StartsWith('.') } |
      Select-Object -First 1
    if ($alt) { return $alt.FullName }
  }
  return $null
}

function VarsayilanYedekKlasoru([string]$repo) {
  if ($env:N8N_YEDEK_KLASORU) { return $env:N8N_YEDEK_KLASORU }
  $drive = GoogleDriveBul
  if ($drive) { return (Join-Path $drive 'n8n-yedek') }
  return (Join-Path $repo 'yedekler')
}
