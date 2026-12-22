$ErrorActionPreference = 'Stop'

$root      = $PSScriptRoot
$fx        = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319'
$csc       = Join-Path $fx 'csc.exe'
$outExe    = Join-Path $root 'CordSwitch.exe'
$assetsDir = Join-Path $root 'assets'
$icoPath   = Join-Path $assetsDir 'app.ico'
$logoPath  = Join-Path $assetsDir 'logo.png'
$launcher  = Join-Path $root 'launcher\Launcher.cs'

if (-not (Test-Path $csc)) { throw "csc.exe not found at $csc" }
if (-not (Test-Path $launcher)) { throw "Launcher.cs not found at $launcher" }

New-Item -ItemType Directory -Force -Path $assetsDir | Out-Null
Add-Type -AssemblyName System.Drawing

function New-CordSwitchPng([int]$sz) {
    $bmp = New-Object System.Drawing.Bitmap $sz, $sz
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.Clear([System.Drawing.Color]::Transparent)

    $s = [float]$sz
    $pad = $s * 0.04
    $w = $s - $pad * 2
    $rad = $s * 0.24

    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $rad * 2
    $path.AddArc($pad, $pad, $d, $d, 180, 90)
    $path.AddArc($pad + $w - $d, $pad, $d, $d, 270, 90)
    $path.AddArc($pad + $w - $d, $pad + $w - $d, $d, $d, 0, 90)
    $path.AddArc($pad, $pad + $w - $d, $d, $d, 90, 90)
    $path.CloseFigure()

    $rect = New-Object System.Drawing.RectangleF($pad, $pad, $w, $w)
    $grad = New-Object System.Drawing.Drawing2D.LinearGradientBrush(
        $rect,
        [System.Drawing.Color]::FromArgb(98, 112, 246),
        [System.Drawing.Color]::FromArgb(62, 72, 184),
        45.0
    )
    $g.FillPath($grad, $path)

    $penBorder = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(70, 255, 255, 255)), ([Math]::Max(1.0, $s * 0.025))
    $g.DrawPath($penBorder, $path)

    $penW = [Math]::Max(2.0, $s * 0.095)
    $whitePen = New-Object System.Drawing.Pen ([System.Drawing.Color]::White), $penW
    $whitePen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
    $whitePen.EndCap   = [System.Drawing.Drawing2D.LineCap]::Round
    $whitePen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round

    $yTop = $s * 0.37
    $g.DrawLine($whitePen, ($s * 0.27), $yTop, ($s * 0.70), $yTop)
    $g.DrawLine($whitePen, ($s * 0.56), ($yTop - $s * 0.12), ($s * 0.71), $yTop)
    $g.DrawLine($whitePen, ($s * 0.56), ($yTop + $s * 0.12), ($s * 0.71), $yTop)

    $mintPen = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(167, 243, 208)), $penW
    $mintPen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
    $mintPen.EndCap   = [System.Drawing.Drawing2D.LineCap]::Round
    $mintPen.LineJoin = [System.Drawing.Drawing2D.LineJoin]::Round

    $yBot = $s * 0.63
    $g.DrawLine($mintPen, ($s * 0.73), $yBot, ($s * 0.30), $yBot)
    $g.DrawLine($mintPen, ($s * 0.44), ($yBot - $s * 0.12), ($s * 0.29), $yBot)
    $g.DrawLine($mintPen, ($s * 0.44), ($yBot + $s * 0.12), ($s * 0.29), $yBot)

    $mintPen.Dispose()
    $whitePen.Dispose()
    $penBorder.Dispose()
    $grad.Dispose()
    $path.Dispose()
    $g.Dispose()

    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $bytes = $ms.ToArray()
    $ms.Dispose()
    $bmp.Dispose()
    return $bytes
}

$png64  = New-CordSwitchPng 64
$png128 = New-CordSwitchPng 128
$png128Path = Join-Path $assetsDir 'logo128.png'
[System.IO.File]::WriteAllBytes($logoPath, $png64)
[System.IO.File]::WriteAllBytes($png128Path, $png128)

$pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $pythonCommand) {
    throw "Python was not found on PATH. Install Python 3.11+ and ensure python.exe is on PATH."
}
$py = $pythonCommand.Source
& $py -c "
from PIL import Image
im = Image.open(r'$png128Path')
im.save(r'$icoPath', format='ICO', sizes=[(16,16),(32,32),(48,48),(64,64)])
"
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed. Install Pillow with: python -m pip install Pillow" }
Remove-Item $png128Path -Force -ErrorAction SilentlyContinue

$args = @(
    '/nologo',
    '/target:winexe',
    '/optimize+',
    "/win32icon:$icoPath",
    "/out:$outExe",
    '/reference:System.Windows.Forms.dll',
    $launcher
)

Write-Host "Compiling native launcher -> $outExe" -ForegroundColor Cyan
& $csc @args
if ($LASTEXITCODE -ne 0) {
    throw "Compilation failed ($LASTEXITCODE)"
}

Write-Host "Build succeeded: $outExe" -ForegroundColor Green
