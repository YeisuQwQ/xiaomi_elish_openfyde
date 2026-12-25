$ErrorActionPreference = 'Continue'
$fb = 'platform-tools\fastboot.exe'
$adb = 'platform-tools\adb.exe'
$pkg = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\elish04-ramos-hw-TEMP-ONLY.img'
$out = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\live2'
New-Item -ItemType Directory -Force -Path $out | Out-Null

Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -like '10.77.*' } | ForEach-Object {
    Remove-NetIPAddress -InterfaceIndex $_.InterfaceIndex -IPAddress $_.IPAddress -Confirm:$false -ErrorAction SilentlyContinue
}

$t0 = Get-Date
& $fb -s YOUR_SERIAL boot $pkg
Write-Output "BOOT EXIT=$LASTEXITCODE at T+0s"
if ($LASTEXITCODE -ne 0) { exit 1 }

for ($i = 0; $i -lt 200; $i++) {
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
    if ($elapsed % 9 -lt 3) {
        try {
            $r = Invoke-WebRequest -Uri 'http://10.77.0.1:8081/' -TimeoutSec 3 -UseBasicParsing
            $body = $r.Content
            if ($body -is [byte[]]) { $body = [System.Text.Encoding]::UTF8.GetString($body) }
            if ($body -and $body.Length -gt 40) {
                $stamp = "T{0:D4}s" -f $elapsed
                [System.IO.File]::WriteAllText("$out\latest.txt", $body)
                [System.IO.File]::WriteAllText("$out\logs-$stamp.txt", $body)
                Write-Output "GOT LOGS T+${elapsed}s bytes=$($body.Length)"
            }
        } catch {}
    }
    if ($i % 10 -eq 0) {
        $srvlog = Get-Content "$out\server.log" -Tail 3 -ErrorAction SilentlyContinue
        if ($srvlog) { Write-Output "SRVLOG: $($srvlog -join ' | ')" }
    }
    $fbo = & $fb devices -l 2>&1 | Out-String
    if ($fbo -match 'YOUR_SERIAL\s+fastboot' -and $elapsed -gt 45) {
        Write-Output "DEVICE RETURNED TO FASTBOOT at T+${elapsed}s"
        break
    }
}
