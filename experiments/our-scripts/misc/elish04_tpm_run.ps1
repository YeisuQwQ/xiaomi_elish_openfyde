$ErrorActionPreference = 'Continue'
$fb = 'platform-tools\fastboot.exe'
$pkg = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ramos-tpm-TEMP-ONLY.img'
$out = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_tpm'
New-Item -ItemType Directory -Force -Path $out | Out-Null

Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*elish04_serve_ramos.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1
$srv = Start-Process -FilePath 'python' -ArgumentList 'E:\AI2\tmp\elish04_serve_ramos.py','0.0.0.0','8000' -PassThru -WindowStyle Hidden -RedirectStandardOutput "$out\server.log" -RedirectStandardError "$out\server-err.log"
$srv.Id | Set-Content "$out\server.pid"
for ($k = 0; $k -lt 20; $k++) {
    Start-Sleep -Milliseconds 500
    try { $c = New-Object System.Net.Sockets.TcpClient; $c.Connect('127.0.0.1', 8000); $c.Close(); break } catch {}
}
Write-Output "Server ready pid=$($srv.Id) exited=$($srv.HasExited)"

Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -like '10.77.*' } | ForEach-Object {
    Remove-NetIPAddress -InterfaceIndex $_.InterfaceIndex -IPAddress $_.IPAddress -Confirm:$false -ErrorAction SilentlyContinue
}

$t0 = Get-Date
& $fb -s YOUR_SERIAL boot $pkg
Write-Output "BOOT EXIT=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue; exit 1 }

$lastBody = ''
$lastLogFetch = 0
for ($i = 0; $i -lt 300; $i++) {
    Start-Sleep -Seconds 3
    $elapsed = [int]((Get-Date) - $t0).TotalSeconds
    $adapters = Get-NetAdapter -IncludeHidden -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceDescription -match 'RNDIS|Remote' -and $_.Status -eq 'Up' }
    foreach ($a in $adapters) {
        $has = Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq '10.77.0.22' }
        if (-not $has) {
            New-NetIPAddress -InterfaceIndex $a.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null
            Write-Output "BOUND 10.77.0.22 on $($a.Name) at T+${elapsed}s"
        }
    }
    try {
        $r = Invoke-WebRequest -Uri 'http://10.77.0.1:8080/status' -TimeoutSec 4 -UseBasicParsing
        $body = $r.Content
        if ($body -is [byte[]]) { $body = [System.Text.Encoding]::UTF8.GetString($body) }
        $body = ([string]$body).Trim()
        if ($body -ne $lastBody -or $i % 8 -eq 0) {
            Write-Output "T+${elapsed}s STATUS: $body"
            $lastBody = $body
        }
        [System.IO.File]::WriteAllText("$out\status.txt", "T+${elapsed}s $body")
        if (($elapsed - $lastLogFetch -ge 12) -or $body -match 'exec /sbin/init|FAILED') {
            $lastLogFetch = $elapsed
            try {
                $lr = Invoke-WebRequest -Uri 'http://10.77.0.1:8080/' -TimeoutSec 6 -UseBasicParsing
                $lbody = $lr.Content
                if ($lbody -is [byte[]]) { $lbody = [System.Text.Encoding]::UTF8.GetString($lbody) }
                if ($lbody -and $lbody.Length -gt 40) {
                    [System.IO.File]::WriteAllText("$out\latest-logs.txt", [string]$lbody)
                    $stamp = "T{0:D4}s" -f $elapsed
                    [System.IO.File]::WriteAllText("$out\logs-$stamp.txt", [string]$lbody)
                    Write-Output "T+${elapsed}s LOGS SAVED bytes=$($lbody.Length)"
                }
            } catch {}
        }
    } catch {}
    $fbo = & $fb devices -l 2>&1 | Out-String
    if ($fbo -match 'YOUR_SERIAL\s+fastboot' -and $elapsed -gt 45) {
        Write-Output "DEVICE RETURNED TO FASTBOOT at T+${elapsed}s"
        break
    }
}
