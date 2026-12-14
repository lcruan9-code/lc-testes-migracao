# lc_ler_dialogo.ps1 - le o texto do dialogo "V4.0.0" do LC por UI Automation (Java Access Bridge).
# exit 0 = texto em stdout; exit 3 = nenhum dialogo/texto legivel.
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName UIAutomationClient
$ids = @(Get-Process javaw -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$raiz = [System.Windows.Automation.AutomationElement]::RootElement
$todos = $raiz.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
$linhas = @()
foreach ($w in $todos) {
    if ($ids -notcontains $w.Current.ProcessId) { continue }
    if ($w.Current.Name -notlike 'V4.0.0*') { continue }
    $desc = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($d in $desc) {
        $n = $d.Current.Name
        if ($n -and $n.Trim().Length -gt 0 -and $n -notin @('OK', 'Sim (Enter)', 'Não (Esc)', 'V4.0.0')) { $linhas += $n.Trim() }
    }
}
if ($linhas.Count -eq 0) { exit 3 }
$linhas | Select-Object -Unique
exit 0
