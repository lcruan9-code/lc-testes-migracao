# preparar_maquina_teste.ps1 - roda NO PC/VM de testes. Confere requisitos e (opcional) instala o agente no logon.
param([string]$Fila = "", [switch]$InstalarTarefa)
$ok = $true
function Item($nome, $bom, $dica) { if ($bom) { Write-Host "[OK]   $nome" } else { Write-Host "[FALTA] $nome -> $dica"; $script:ok = $false } }
$lc = "C:\LC sistemas - Softhouse"
Item "LC (PI.jar)" (Test-Path "$lc\PI.jar") "copiar a pasta do LC para $lc"
Item "Java do LC" (Test-Path "$lc\java\bin\javaw.exe") "copiar a pasta java do LC"
Item "MySQL 5.5 (mysql.exe)" (Test-Path "C:\Program Files\MySQL\MySQL Server 5.5\bin\mysql.exe") "instalar MySQL 5.5"
$py = Get-Command python -ErrorAction SilentlyContinue
Item "Python" ($null -ne $py) "instalar Python 3"
if ($py) { python -c "import pyautogui" 2>$null; Item "PyAutoGUI" ($LASTEXITCODE -eq 0) "pip install pyautogui" }
Add-Type -AssemblyName System.Windows.Forms
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
Item "Resolucao 1920x1080 (atual $($b.Width)x$($b.Height))" ($b.Width -eq 1920 -and $b.Height -eq 1080) "ajustar a resolucao (as coordenadas dos roteiros assumem esse layout)"
Item "Variavel LC_SENHA_TESTE" ([bool][Environment]::GetEnvironmentVariable("LC_SENHA_TESTE","User")) "setx LC_SENHA_TESTE <senha do ADMIN de teste>"
Item "Pasta da fila acessivel" ($Fila -ne "" -and (Test-Path $Fila)) "passe -Fila <pasta compartilhada>"
$pw = powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE 2>$null | Select-String "Current AC Power Setting Index: 0x00000000"
Item "Suspensao desligada" ([bool]$pw) "powercfg /change standby-timeout-ac 0 ; monitor-timeout-ac 0"
if ($InstalarTarefa -and $Fila -ne "") {
    $acao = New-ScheduledTaskAction -Execute "python" -Argument "agente_tela.py --servir `"$Fila`"" -WorkingDirectory (Split-Path -Parent $MyInvocation.MyCommand.Path)
    $gatilho = New-ScheduledTaskTrigger -AtLogOn
    Register-ScheduledTask -TaskName "AgenteTelaLC" -Action $acao -Trigger $gatilho -Force | Out-Null
    Write-Host "Tarefa AgenteTelaLC registrada (inicia no logon, na sessao interativa)."
}
if ($ok) { Write-Host "Maquina pronta." ; exit 0 } else { Write-Host "Ha pendencias acima."; exit 1 }
