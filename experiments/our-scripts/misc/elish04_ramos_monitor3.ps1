$ErrorActionPreference = 'Continue'
$fb = 'platform-tools\fastboot.exe'
$pkg = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ramos-hw3-TEMP-ONLY.img'
$out = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\live4'
New-Item -ItemType Directory -Force -Path $out | Out-Null

Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -like '10.77.*' } | ForEach-Object {
    Remove-NetIPAddress -InterfaceIndex $_.InterfaceIndex -IPAddress $_.IPAddress -Confirm:$false -ErrorAction SilentlyContinue
}

$t0 = Get-Date
& $fb -s YOUR_SERIAL boot $pkg
Write-Output "BOOT EXIT=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { exit 1 }

$lastBody = ''
for ($i = 0; $i -lt 240; $i++) {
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
        $r = Invoke-WebRequest -Uri 'http://10.77.0.1:8080/status' -TimeoutSec 3 -UseBasicParsing
        $body = $r.Content
        if ($body -is [byte[]]) { $body = [System.Text.Encoding]::UTF8.GetString($body) }
        $body = ([string]$body).Trim()
        if ($body -ne $lastBody -or $i % 5 -eq 0) {
            Write-Output "T+${elapsed}s STATUS: $body"
            $lastBody = $body
        }
        [System.IO.File]::WriteAllText("$out\status.txt", "T+${elapsed}s $body")
        if ($body -match 'Upstart' -or $elapsed % 15 -eq 0 -or $body -match 'ERROR|FAILED|failed') {
            try {
                $lr = Invoke-WebRequest -Uri 'http://10.77.0.1:8080/' -TimeoutSec 5 -UseBasicParsing
                $lbody = $lr.Content
                if ($lbody -is [byte[]]) { $lbody = [System.Text.Encoding]::UTF8.GetString($lbody) }
                if ($lbody -and $lbody.Length -gt 40) {
                    [System.IO.File]::WriteAllText("$out\latest-logs.txt", [string]$lbody)
                    $stamp = "T{0:D4}s" -f $elapsed
                    [System.IO.File]::WriteAllText("$out\logs-$stamp.txt", [string]$lbody)
                    if ($i % 3 -eq 0) { Write-Output "T+${elapsed}s LOGS SAVED bytes=$($lbody.Length)" }
                }
            } catch {}
        }
    } catch {}
    $fbo = & $fb devices -l 2>&1 | Out-String
    if ($fbo -match 'YOUR_SERIAL\s+fastboot' -and $elapsed -gt 30) {
        Write-Output "DEVICE RETURNED TO FASTBOOT at T+${elapsed}s"
        break
    }
}
