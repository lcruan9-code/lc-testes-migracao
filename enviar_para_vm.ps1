# enviar_para_vm.ps1 - ADMINISTRADOR, no host. Compacta LC + testes + dump marco zero e copia para a VM LC-Teste (C:\carga).
param([string]$Vm = "LC-Teste", [string]$Tmp = "D:\carga_vm",
      [string]$Marco = "C:\Users\<usuario>\Documents\SCRIPT\BANCO NOVO v321_19.SQL")
$ErrorActionPreference = "Stop"
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Execute como Administrador." }
if ((Get-VM $Vm).State -ne "Running") { throw "A VM $Vm precisa estar ligada." }
Get-VMIntegrationService -VMName $Vm | Where-Object { $_.Id -match "6C09BB55" } | Enable-VMIntegrationService
New-Item -ItemType Directory -Force $Tmp | Out-Null
$lc = "C:\LC sistemas - Softhouse"
Write-Host "Compactando LC (sem testes-migracao)..."
$itens = Get-ChildItem $lc | Where-Object { $_.Name -ne "testes-migracao" } | Select-Object -ExpandProperty FullName
Compress-Archive -Path $itens -DestinationPath "$Tmp\lc.zip" -Force
Write-Host "Compactando testes-migracao (sem backups)..."
$t = Get-ChildItem "$lc\testes-migracao" | Where-Object { $_.Name -notin @("backups", "__pycache__", ".pytest_cache") } | Select-Object -ExpandProperty FullName
Compress-Archive -Path $t -DestinationPath "$Tmp\testes.zip" -Force
Copy-Item $Marco "$Tmp\marco_zero.sql" -Force
foreach ($f in "lc.zip", "testes.zip", "marco_zero.sql") {
    Write-Host "Copiando $f para a VM..."
    Copy-VMFile -Name $Vm -SourcePath "$Tmp\$f" -DestinationPath "C:\carga\$f" -CreateFullPath -FileSource Host -Force
}
Write-Host "Pronto. Arquivos em C:\carga dentro da VM. Pode apagar $Tmp no host."
