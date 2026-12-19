# SIPAdroid - Compilazione APK con versione e data (Windows PowerShell / PS 7)
# Collocare questo script nella cartella android, accanto a pyproject.toml.
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot

try {
    $version = & python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"
    if ($LASTEXITCODE -ne 0 -or -not $version) {
        throw 'Impossibile leggere la versione da pyproject.toml (serve Python 3.11+).'
    }
    $version = ([string]$version).Trim()
    if ($version -notmatch '^[0-9]+\.[0-9]+\.[0-9]+$') {
        throw "Versione non valida: $version"
    }

    $date = Get-Date -Format 'yyyyMMdd'
    $apkName = "sipadroid-$version-$date.apk"
    $outputDir = Join-Path $PSScriptRoot 'build\apk'
    $stage = Join-Path $PSScriptRoot ("build\apk-stage-" + [guid]::NewGuid().ToString('N'))

    Write-Host "Compilazione SIPAdroid $version..." -ForegroundColor Cyan
    # Una cartella di output univoca evita di rinominare un APK vecchio
    # se la compilazione non genera un nuovo pacchetto.
    & flet build apk --output $stage
    if ($LASTEXITCODE -ne 0) {
        throw "Compilazione Flet fallita (codice $LASTEXITCODE)."
    }

    $apks = @(Get-ChildItem -LiteralPath $stage -Filter '*.apk' -File -Recurse)
    if ($apks.Count -ne 1) {
        throw "Atteso un solo APK; trovati $($apks.Count) in $stage."
    }

    New-Item -ItemType Directory -Path $outputDir -Force | Out-Null
    $destination = Join-Path $outputDir $apkName
    # Un nuovo build della stessa versione nello stesso giorno sostituisce
    # il file omonimo soltanto dopo una compilazione riuscita.
    Move-Item -LiteralPath $apks[0].FullName -Destination $destination -Force
    Remove-Item -LiteralPath $stage -Recurse -Force

    Write-Host "APK generato: $destination" -ForegroundColor Green
}
finally {
    Pop-Location
}
