param([Parameter(Mandatory=$true)][string]$Profile)
$ErrorActionPreference = 'Stop'
# Only dedicated Mio browser profiles; native GUI visibility is handled separately.
# Never select the RVC server or Agent DVR service.
$owners = Get-CimInstance Win32_Process | Where-Object {
    ($_.Name -in @('msedge.exe','chrome.exe') -and $_.CommandLine -and
     $_.CommandLine.IndexOf($Profile, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.CommandLine -notmatch '--type=')
}
foreach ($owner in $owners) {
    & taskkill.exe /PID $owner.ProcessId /T /F | Out-Null
    if ($LASTEXITCODE -ne 0 -and (Get-Process -Id $owner.ProcessId -ErrorAction SilentlyContinue)) {
        throw "Could not close module settings window (PID $($owner.ProcessId))."
    }
}
