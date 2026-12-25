$ErrorActionPreference = 'Continue'
$fb = 'platform-tools\fastboot.exe'
$pkg = $args[0]
$vidpat = $args[1]
if (-not $vidpat) { $vidpat = '*VID_1209&PID_0010*' }
$t0 = Get-Date
& $fb -s YOUR_SERIAL boot $pkg
Write-Output "BOOT EXIT=$LASTEXITCODE"
if ($LASTEXITCODE -ne 0) { exit 1 }

$doneIP = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    $devs = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object { $_.InstanceId -like $vidpat }
    if ($devs -and -not $doneIP) {
        Write-Output "DEVICE ENUM at T+$([int]((Get-Date)-$t0).TotalSeconds)s:"
        $devs | ForEach-Object {
            $code = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName 'DEVPKEY_Device_ProblemCode' -ErrorAction SilentlyContinue).Data
            Write-Output ("  {0} class={1} status={2} problem={3} id={4}" -f $_.FriendlyName, $_.Class, $_.Status, $code, $_.InstanceId)
        }
        $netDevs = $devs | Where-Object { $_.Class -eq 'Net' -or $_.FriendlyName -match 'RNDIS|NCM|Remote|Ethernet|Network' }
        if ($netDevs) {
            Start-Sleep -Seconds 3
            $adapters = Get-NetAdapter -IncludeHidden -ErrorAction SilentlyContinue | Where-Object { $_.InterfaceDescription -match 'RNDIS|NCM|Remote' }
            foreach ($a in $adapters) {
                $hasIt = Get-NetIPAddress -InterfaceIndex $a.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress -eq '10.77.0.22' }
                if (-not $hasIt) {
                    New-NetIPAddress -InterfaceIndex $a.ifIndex -IPAddress 10.77.0.22 -PrefixLength 24 -ErrorAction SilentlyContinue | Out-Null
                }
                Write-Output "READY $($a.Name) ($($a.InterfaceDescription)) status=$($a.Status)"
                $doneIP = $true
            }
            if ($doneIP) {
                for ($k = 0; $k -lt 6; $k++) {
                    try {
                        $resp = Invoke-WebRequest -Uri 'http://10.77.0.1:8080/' -TimeoutSec 3 -UseBasicParsing
                        if ($resp.Content -is [byte[]]) { $body = [System.Text.Encoding]::ASCII.GetString($resp.Content) } else { $body = [string]$resp.Content }; Write-Output "HTTP OK status=$($resp.StatusCode) body=$($body.Trim())"
                        break
                    } catch {
                        Write-Output "HTTP attempt ${k}: $($_.Exception.Message)"
                        Start-Sleep -Seconds 2
                    }
                }
            }
        }
    }
    $fbo = & $fb devices -l 2>&1 | Out-String
    if ($fbo -match 'YOUR_SERIAL\s+fastboot' -and ((Get-Date) - $t0).TotalSeconds -gt 20) {
        Write-Output "RETURNED TO FASTBOOT at T+$([int]((Get-Date)-$t0).TotalSeconds)s"
        break
    }
}
& $fb devices -l

