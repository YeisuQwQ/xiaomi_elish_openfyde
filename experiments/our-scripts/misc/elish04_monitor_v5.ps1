$ErrorActionPreference = 'Continue'
$fb = 'platform-tools\fastboot.exe'
$out = 'E:\AI2\tmp\elish-r150-cable\ramos-hw\live_v5'
$t0 = Get-Date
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
    if ($i % 4 -eq 0) {
        try {
            $r = Invoke-WebRequest -Uri 'http://10.77.0.1:8080/status' -TimeoutSec 3 -UseBasicParsing
            $body = $r.Content
            if ($body -is [byte[]]) { $body = [System.Text.Encoding]::UTF8.GetString($body) }
            Write-Output "T+${elapsed}s LOADER: $(([string]$body).Trim())"
        } catch {}
        if (Test-Path "$out\collector.log") {
            $cl = Get-Content "$out\collector.log" -Tail 1
            if ($cl) { Write-Output "T+${elapsed}s COLLECTOR: $cl" }
        }
    }
}
