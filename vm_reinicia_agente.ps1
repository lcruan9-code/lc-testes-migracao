$ProgressPreference='SilentlyContinue'
& 'C:\Program Files\Python312\python.exe' -m pip install --quiet pillow pyscreeze 2>&1 | Select-Object -Last 2
Get-Process javaw -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item 'C:\fila_tela\estado\lc.pid' -ErrorAction SilentlyContinue
Stop-ScheduledTask AgenteTelaLC; Get-Process python -ErrorAction SilentlyContinue | Stop-Process -Force
Start-ScheduledTask AgenteTelaLC; Start-Sleep 3
(Get-ScheduledTask AgenteTelaLC).State
& 'C:\Program Files\Python312\python.exe' -c "import pyautogui; pyautogui.screenshot('C:\\Users\\mig\\t.png'); print('screenshot ok')"
