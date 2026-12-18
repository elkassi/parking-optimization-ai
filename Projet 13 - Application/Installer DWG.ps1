$ErrorActionPreference = 'Stop'
$tools = Join-Path $PSScriptRoot '.tools'
$driver = Join-Path $tools 'libredwg'
if (Test-Path -LiteralPath (Join-Path $driver 'dwg2dxf.exe')) { exit 0 }
$null = New-Item -Path $tools -ItemType Directory -Force
$archive = Join-Path $tools 'libredwg-0.15-win64.zip'
$checksum = 'd1470a554df855d6adc6423e6e6dc564ff1ac64506d552c34816ce6b454e23da'
if ((-not (Test-Path -LiteralPath $archive)) -or
    ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $checksum)) {
    Invoke-WebRequest -Uri 'https://github.com/LibreDWG/libredwg/releases/download/0.15/libredwg-0.15-win64.zip' -UseBasicParsing -OutFile $archive
}
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $checksum) {
    throw 'Le fichier LibreDWG telecharge ne correspond pas a la somme SHA-256 de la version 0.15.'
}
Expand-Archive -LiteralPath $archive -DestinationPath $driver -Force
if (-not (Test-Path -LiteralPath (Join-Path $driver 'dwg2dxf.exe'))) { throw 'dwg2dxf.exe introuvable.' }
Write-Output 'Convertisseur DWG installe dans le dossier du projet.'
