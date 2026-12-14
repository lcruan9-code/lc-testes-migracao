# criar_vm_teste.ps1 - Rodar como ADMINISTRADOR no host. Cria a VM Hyper-V "LC-Teste" enxuta.
param([Parameter(Mandatory)][string]$Iso, [string]$Pasta = "C:\VMs", [int]$DiscoGB = 24, [int]$RamMB = 4096)
$ErrorActionPreference = "Stop"
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw "Execute o PowerShell como Administrador." }
if (-not (Test-Path $Iso)) { throw "ISO nao encontrada: $Iso" }
$livre = (Get-PSDrive -Name ($Pasta.Substring(0,1))).Free / 1GB
if ($livre -lt ($DiscoGB + 3)) { throw ("Pouco espaco livre: {0:N1} GB (precisa de {1})" -f $livre, ($DiscoGB + 3)) }
New-Item -ItemType Directory -Force -Path "$Pasta\LC-Teste" | Out-Null
$vhd = "$Pasta\LC-Teste\LC-Teste.vhdx"
New-VM -Name "LC-Teste" -Generation 2 -MemoryStartupBytes ($RamMB * 1MB) -NewVHDPath $vhd -NewVHDSizeBytes ($DiscoGB * 1GB) -SwitchName "Default Switch" -Path $Pasta | Out-Null
Set-VM -Name "LC-Teste" -ProcessorCount 2 -DynamicMemory:$false -AutomaticCheckpointsEnabled $false
Set-VMFirmware -VMName "LC-Teste" -EnableSecureBoot On -SecureBootTemplate "MicrosoftWindows"
Add-VMDvdDrive -VMName "LC-Teste" -Path $Iso
$dvd = Get-VMDvdDrive -VMName "LC-Teste"; Set-VMFirmware -VMName "LC-Teste" -FirstBootDevice $dvd
Set-VMKeyProtector -VMName "LC-Teste" -NewLocalKeyProtector
Enable-VMTPM -VMName "LC-Teste"
Enable-VMIntegrationService -VMName "LC-Teste" -Name "Interface de Servi*o de Convidado" -ErrorAction SilentlyContinue
Start-VM -Name "LC-Teste"
vmconnect.exe localhost "LC-Teste"
Write-Host "VM criada. Instale o Windows (disco dinamico de $DiscoGB GB em $vhd) e depois rode preparar_maquina_teste.ps1 dentro dela."
