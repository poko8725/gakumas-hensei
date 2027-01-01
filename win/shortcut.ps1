# デスクトップに「学マス編成」のアイコンを作る
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$link = Join-Path ([Environment]::GetFolderPath('Desktop')) '学マス編成.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$s.TargetPath = Join-Path $root 'python\pythonw.exe'
$s.Arguments = '"' + (Join-Path $root 'app\win\launch.pyw') + '"'
$s.WorkingDirectory = $root
$s.IconLocation = Join-Path $root 'app\win\app.ico'
$s.Save()
