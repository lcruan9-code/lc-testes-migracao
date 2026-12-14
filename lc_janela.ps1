# lc_janela.ps1 - minimiza apps que cobrem o LC e traz o LC para frente.
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int c); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
$lc = Get-Process javaw -ErrorAction SilentlyContinue | Where-Object { ($_.MainWindowTitle -like 'Migra*' -or $_.MainWindowTitle -like 'ACESSO*') } | Select-Object -First 1
if (-not $lc) { Write-Error 'LC nao esta aberto'; exit 2 }
Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.ProcessName -match 'opera|StickyNotes|Spotify|Discord|EXCEL|KiroCrew|Kiro' } |
    ForEach-Object { [W.U]::ShowWindow($_.MainWindowHandle, 6) | Out-Null }
[W.U]::ShowWindow($lc.MainWindowHandle, 9) | Out-Null
[W.U]::SetForegroundWindow($lc.MainWindowHandle) | Out-Null
exit 0
