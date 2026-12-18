param(
    [string]$ObjPath = "$PSScriptRoot\de_dust2.obj",
    [string]$DonorDir = "$PSScriptRoot\donor",
    [string]$StreamOut = "C:\Users\USER\Downloads\GTA6_Ports\10_Vodka\mods\stream",
    [string]$PropName = "cs2_dust2_custom"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $ObjPath)) {
    Write-Host "[ERROR] Missing OBJ file: $ObjPath" -ForegroundColor Red
    Write-Host "Export de_dust2.obj (metres, +Z up) and place it here first."
    exit 1
}

$donorDr = Get-ChildItem -Path $DonorDir -Filter "*.#dr" -ErrorAction SilentlyContinue | Select-Object -First 1
$donorTyp = Get-ChildItem -Path $DonorDir -Filter "*.#typ" -ErrorAction SilentlyContinue | Select-Object -First 1

if (-not $donorDr -or -not $donorTyp) {
    Write-Host "[ERROR] Missing donor .#dr or .#typ in: $DonorDir" -ForegroundColor Red
    Write-Host "Extract both from your GTA VI game files using OpenRAGE (see README.md)."
    exit 1
}

Write-Host "[*] Converting $ObjPath -> $StreamOut\addon\$PropName.{zdr,ztyp} ..."
python "$PSScriptRoot\stream_prop.py" `
    --obj $ObjPath `
    --name $PropName `
    --out $StreamOut `
    --donor-dr $donorDr.FullName `
    --donor-typ $donorTyp.FullName

Write-Host "[OK] Done! Launch vodka.exe and cs2_arena.luau will detect '$PropName' automatically." -ForegroundColor Green
