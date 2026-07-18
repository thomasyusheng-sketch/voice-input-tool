$proj = $PSScriptRoot
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$lnkPath = Join-Path $desktop '語音工具.lnk'
$lnk = $ws.CreateShortcut($lnkPath)
$lnk.TargetPath = (Join-Path $proj 'venv\Scripts\pythonw.exe')
$lnk.Arguments = '"' + (Join-Path $proj 'main.py') + '"'
$lnk.WorkingDirectory = $proj
$lnk.IconLocation = (Join-Path $proj 'icon.ico')
$lnk.Description = 'AI 語音輸入工具'
$lnk.Save()
Write-Host '桌面捷徑已建立：語音工具.lnk'
