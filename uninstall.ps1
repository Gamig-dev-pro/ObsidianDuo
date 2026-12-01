<#
.SYNOPSIS
  Désinstalle Obsidian Duo : restaure la sauvegarde (ou le schéma Windows par défaut) et supprime les fichiers.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
#>
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'

$Roles   = 'Arrow','Help','AppStarting','Wait','Crosshair','IBeam','NWPen','No','SizeNS','SizeWE','SizeNWSE','SizeNESW','SizeAll','UpArrow','Hand','Pin','Person'
$Base    = Join-Path $env:LOCALAPPDATA 'ObsidianDuo'
$Backup  = Join-Path $Base 'backup.json'
$RegPath = 'Control Panel\Cursors'

if (-not ('ObsidianDuo.Native' -as [type])) {
  Add-Type -Namespace ObsidianDuo -Name Native -MemberDefinition '[DllImport("user32.dll", SetLastError=true)] public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni); [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern IntPtr LoadCursorFromFile(string lpFileName);'
}

$key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($RegPath, $true)
$current = [string]$key.GetValue('Arrow', '', 'DoNotExpandEnvironmentNames')
$obsidianActive = ($current -like '*\ObsidianDuo\*') -or ($current -like '*\ObsidianDuo-*')

if ($obsidianActive) {
  if (Test-Path $Backup) {
    $b = Get-Content $Backup -Raw -Encoding UTF8 | ConvertFrom-Json
    foreach ($r in $Roles) { if ($key.GetValueNames() -contains $r) { $key.DeleteValue($r) } }
    foreach ($p in $b.Items.PSObject.Properties) {
      $kind = if ($p.Value.Kind -eq 'ExpandString') { [Microsoft.Win32.RegistryValueKind]::ExpandString } else { [Microsoft.Win32.RegistryValueKind]::String }
      $key.SetValue($p.Name, $p.Value.Value, $kind)
    }
    $key.SetValue('', [string]$b.Default, [Microsoft.Win32.RegistryValueKind]::String)
    if ($null -ne $b.SchemeSource) { $key.SetValue('Scheme Source', [int]$b.SchemeSource, [Microsoft.Win32.RegistryValueKind]::DWord) }
    Write-Host 'Schéma précédent restauré depuis la sauvegarde.'
  } else {
    # Pas de sauvegarde : retour au schéma Windows par défaut
    $def = @{ Arrow='aero_arrow.cur'; Help='aero_helpsel.cur'; AppStarting='aero_working.ani'; Wait='aero_busy.ani'; Crosshair=''; IBeam=''
              NWPen='aero_pen.cur'; No='aero_unavail.cur'; SizeNS='aero_ns.cur'; SizeWE='aero_ew.cur'; SizeNWSE='aero_nwse.cur'
              SizeNESW='aero_nesw.cur'; SizeAll='aero_move.cur'; UpArrow='aero_up.cur'; Hand='aero_link.cur'; Pin='aero_pin.cur'; Person='aero_person.cur' }
    foreach ($n in $def.Keys) {
      $v = if ($def[$n]) { '%SystemRoot%\cursors\' + $def[$n] } else { '' }
      $key.SetValue($n, $v, [Microsoft.Win32.RegistryValueKind]::ExpandString)
    }
    $key.SetValue('', '', [Microsoft.Win32.RegistryValueKind]::String)
    $key.SetValue('Scheme Source', 2, [Microsoft.Win32.RegistryValueKind]::DWord)
    Write-Host 'Aucune sauvegarde trouvée : schéma Windows par défaut rétabli.'
  }
} else {
  Write-Host 'Aucun schéma Obsidian Duo actif : le schéma en cours est laissé intact.'
}
$key.Close()

# Retire les schémas "Obsidian Duo *" de la liste Pointeurs de souris
$sch = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey("$RegPath\Schemes", $true)
if ($sch) { foreach ($n in $sch.GetValueNames()) { if ($n -like 'Obsidian Duo*') { $sch.DeleteValue($n) } }; $sch.Close() }

[ObsidianDuo.Native]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03) | Out-Null
Start-Sleep -Milliseconds 800

# Suppression des fichiers (copie utilisateur ; les copies de C:\Windows\Cursors demandent un shell administrateur)
if (Test-Path $Base) { try { Remove-Item $Base -Recurse -Force } catch { Write-Warning "Impossible de supprimer $Base maintenant : $($_.Exception.Message)" } }
Get-ChildItem (Join-Path $env:SystemRoot 'Cursors') -Directory -Filter 'ObsidianDuo-*' -ErrorAction SilentlyContinue |
  ForEach-Object { try { Remove-Item $_.FullName -Recurse -Force } catch { Write-Host "Dossier $($_.FullName) à supprimer en administrateur (installation via install.inf)." } }
Write-Host 'Obsidian Duo désinstallé.'
