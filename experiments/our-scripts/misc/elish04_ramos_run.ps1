$ErrorActionPreference = 'Continue'
$fb = 'platform-tools\fastboot.exe'
$adb = 'platform-tools\adb.exe'
$pkg = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ramos-hw-TEMP-ONLY.img'
$out = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\live'
New-Item -ItemType Directory -Force -Path $out | Out-Null

Write-Output "Before fastboot:"
& $fb devices -l

# Clean old 10.77 IPs on non-RNDIS adapters to avoid route conflicts
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -like '10.77.*' } | ForEach-Object {
    Remove-NetIPAddress -InterfaceIndex $_.InterfaceIndex -IPAddress $_.IPAddress -Confirm:$false -ErrorAction SilentlyContinue
}

$t0 = Get-Date
& $fb -s YOUR_SERIAL boot $pkg
Write-Output "BOOT EXIT=$LASTEXITCODE at T+$([int]((Get-Date)-$t0).TotalSeconds)s"
if ($LASTEXITCODE -ne 0) { exit 1 }

$srvProc = $null
$ipBound = $false
$port = 8081
for ($i = 0; $i -lt 300; $i++) {
    Start-Sleep -Seconds 2
    $elapsed = [int]((Get-Date) - $t0).TotalSeconds
    if (-not $ipBound) {
        $adapters = Get-NetAdapter -IncludeHidden -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' -and $_.Status -eq 'Up' }
        foreach ($a in $adapters) {
            $has = Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq '10.77.0.22' }
            if (-not $has) {
                New-NetIPAddress -InterfaceIndex $a.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null
            }
            Write-Output "RNDIS UP on $($a.Name) at T+${elapsed}s, bound 10.77.0.22"
            $ipBound = $true
            if ($srvProc -eq $null -or $srvProc.HasExited) {
                $srvProc = Start-Process -FilePath 'python' -ArgumentList 'E:\AI2\tmp\elish04_serve_ramos.py','10.77.0.22','8000' -PassThru -WindowStyle Hidden -RedirectStandardOutput "$out\server.log" -RedirectStandardError "$out\server-err.log"
                Write-Output "Started HTTP server pid=$($srvProc.Id)"
            }
        }
    }
    if ($ipBound -and ($i % 5 -eq 0)) {
        try {
            $r = Invoke-WebRequest -Uri "http://10.77.0.1:${port}/" -TimeoutSec 3 -UseBasicParsing
            $body = $r.Content
            if ($body -is [byte[]]) { $body = [System.Text.Encoding]::UTF8.GetString($body) }
            if ($body -and $body.Length -gt 50) {
                $stamp = "T{0:D4}s" -f $elapsed
                $body | Out-File -FilePath "$out\logs-$stamp.txt" -Encoding utf8
                $body | Out-File -FilePath "$out\latest.txt" -Encoding utf8
                Write-Output "GOT TABLET LOGS at T+${elapsed}s bytes=$($body.Length)"
            }
        } catch {}
    }
    $fbo = & $fb devices -l 2>&1 | Out-String
    if ($fbo -match 'YOUR_SERIAL\s+fastboot' -and $elapsed -gt 40) {
        Write-Output "DEVICE RETURNED TO FASTBOOT at T+${elapsed}s"
        break
    }
}
if ($srvProc -and -not $srvProc.HasExited) { Stop-Process -Id $srvProc.Id -Force -ErrorAction SilentlyContinue }
& $fb devices -l
& $adb devices -l
