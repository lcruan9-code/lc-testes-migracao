$ProgressPreference = 'SilentlyContinue'
$s = Read-Host 'Senha do ADMIN de teste do LC'; [Environment]::SetEnvironmentVariable('LC_SENHA_TESTE', $s, 'User')
New-Item -ItemType Directory -Force C:\fila_tela | Out-Null
$d = 'C:\LC sistemas - Softhouse\testes-migracao'
$a = New-ScheduledTaskAction -Execute 'C:\Program Files\Python312\python.exe' -Argument 'agente_tela.py --servir C:\fila_tela' -WorkingDirectory $d
$t = New-ScheduledTaskTrigger -AtLogOn -User 'mig'
$p = New-ScheduledTaskPrincipal -UserId 'mig' -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName AgenteTelaLC -Action $a -Trigger $t -Principal $p -Force | Select-Object TaskName, State | Format-List
& "$d\preparar_maquina_teste.ps1" -Fila 'C:\fila_tela'
