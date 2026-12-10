# Builds the Home Dashboard TV app and installs it on the Samsung TV.
# Needs: Tizen Studio CLI (C:\tizen-studio), a Samsung certificate profile, TV in Developer Mode with this PC's IP.
param([string]$Tv = '192.168.1.176', [string]$Profile = 'HomeDashboard', [string]$Tizen = 'C:\tizen-studio')
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$root = Split-Path -Parent $here
$build = Join-Path $here 'build'
if (Test-Path $build) { Remove-Item -Recurse -Force $build }
New-Item -ItemType Directory $build | Out-Null
Copy-Item (Join-Path $root 'index.html'), (Join-Path $root 'roads.json'), (Join-Path $here 'config.xml'), (Join-Path $here 'icon.png') $build
$cli = Join-Path $Tizen 'tools\ide\bin\tizen.bat'
$sdb = Join-Path $Tizen 'tools\sdb.exe'
& $cli package -t wgt -s $Profile -- $build
$wgt = Get-ChildItem $build -Filter *.wgt | Select-Object -First 1
& $sdb connect $Tv
$serial = (& $sdb devices | Select-String $Tv | ForEach-Object { ($_ -split '\s+')[0] }) | Select-Object -First 1
& $cli install -n $wgt.Name -s $serial -- $build
& $cli run -p VnTvDash01.HomeDashboard -s $serial
