# Install or remove user-level autostart for voice-agent.
#
# Creates a shortcut in the per-user Startup folder so `voice-agent --voice`
# starts at logon. No admin rights needed.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\autostart.ps1 -Uninstall
param(
    [switch]$Uninstall,
    [string]$StartupFolder = [Environment]::GetFolderPath("Startup"),
    [string]$ProjectDir = (Split-Path -Parent $PSScriptRoot)
)

$shortcutPath = Join-Path $StartupFolder "voice-agent.lnk"

if ($Uninstall) {
    if (Test-Path $shortcutPath) {
        Remove-Item $shortcutPath
        Write-Output "Removed $shortcutPath"
    } else {
        Write-Output "Nothing to remove ($shortcutPath does not exist)"
    }
    exit 0
}

$python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Error "Python venv not found at $python - set up the project first (see README)"
    exit 1
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $python
$shortcut.Arguments = "-m voice_agent --voice"
$shortcut.WorkingDirectory = $ProjectDir
$shortcut.WindowStyle = 7  # minimized
$shortcut.Description = "voice-agent (local voice assistant)"
$shortcut.Save()
Write-Output "Created $shortcutPath"
