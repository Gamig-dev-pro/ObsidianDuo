<#
.SYNOPSIS
  Installe le pack de curseurs Obsidian Duo pour l'utilisateur courant (sans droits administrateur).
.DESCRIPTION
  Trois modes d'installation :
    complet  (défaut)  les 17 curseurs sont animés
    sobre              curseurs fixes, sauf Wait et AppStarting (chargement) qui restent animés
    eco                les 17 curseurs sont fixes
.PARAMETER Couleur
  rouge (défaut), cyan, violet, blanc, ou le nom d'une variante personnalisée (dossier dans cursors/).
.PARAMETER Mode
  complet (défaut), sobre ou eco.
.PARAMETER SansAnimation
  Ancien nom de -Mode eco (conservé pour compatibilité).
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\install.ps1
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode sobre
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -Couleur violet -Mode eco
#>
[CmdletBinding()]
param(
  [string]$Couleur = 'rouge',
  [ValidateSet('complet', 'sobre', 'eco')][string]$Mode = 'complet',
  [switch]$SansAnimation
)
$ErrorActionPreference = 'Stop'
if ($SansAnimation) { $Mode = 'eco' }

# Ordre officiel d'un schéma Windows 10/11 : 15 rôles classiques + Location Select (Pin) + Person Select (Person)
$Roles = 'Arrow','Help','AppStarting','Wait','Crosshair','IBeam','NWPen','No','SizeNS','SizeWE','SizeNWSE','SizeNESW','SizeAll','UpArrow','Hand','Pin','Person'
$Base_ = @{ Arrow='arrow'; Help='help'; AppStarting='appstarting'; Wait='wait'; Crosshair='crosshair'; IBeam='ibeam'; NWPen='nwpen'; No='no'
            SizeNS='sizens'; SizeWE='sizewe'; SizeNWSE='sizenwse'; SizeNESW='sizenesw'; SizeAll='sizeall'; UpArrow='uparrow'; Hand='hand'; Pin='pin'; Person='person' }

# Rôles animés (.ani) selon le mode ; tous les autres utilisent l'image fixe *_static.cur
$Animes = switch ($Mode) { 'complet' { $Roles } 'sobre' { @('Wait', 'AppStarting') } default { @() } }
$Files = @{}
foreach ($r in $Roles) { $Files[$r] = if ($Animes -contains $r) { $Base_[$r] + '.ani' } else { $Base_[$r] + '_static.cur' } }

$Couleur  = $Couleur.ToLower()
$Source   = Join-Path (Join-Path $PSScriptRoot 'cursors') $Couleur
if (-not (Test-Path (Join-Path $Source 'arrow.ani'))) { throw "Variante introuvable : '$Couleur' (dossier $Source). Choix : rouge, cyan, violet, blanc." }
$Scheme   = 'Obsidian Duo ' + (Get-Culture).TextInfo.ToTitleCase($Couleur)
if ($Mode -eq 'sobre') { $Scheme += ' (Sobre)' } elseif ($Mode -eq 'eco') { $Scheme += ' (Eco)' }
$Base     = Join-Path $env:LOCALAPPDATA 'ObsidianDuo'
$Dest     = Join-Path $Base ($Couleur + '-' + $Mode)       # un dossier par couleur et par mode : les schémas restent indépendants
$Backup   = Join-Path $Base 'backup.json'
$RegPath  = 'Control Panel\Cursors'

if (-not ('ObsidianDuo.Native' -as [type])) {
  Add-Type -Namespace ObsidianDuo -Name Native -MemberDefinition '[DllImport("user32.dll", SetLastError=true)] public static extern bool SystemParametersInfo(uint uiAction, uint uiParam, IntPtr pvParam, uint fWinIni); [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern IntPtr LoadCursorFromFile(string lpFileName);'
}

# 1) Copie des fichiers utiles à ce mode (aucun droit admin requis)
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
foreach ($r in $Roles) { Copy-Item -Path (Join-Path $Source $Files[$r]) -Destination $Dest -Force }

$key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($RegPath, $true)
if (-not $key) { $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($RegPath) }

# 2) Sauvegarde du schéma actuel (une seule fois : on ne sauvegarde pas un schéma Obsidian Duo)
$current = $key.GetValue('Arrow', '', 'DoNotExpandEnvironmentNames')
if ($current -notlike '*\ObsidianDuo\*' -and $current -notlike '*\ObsidianDuo-*') {
  $names = $Roles
  $saved = [ordered]@{ Default = [string]$key.GetValue('', ''); SchemeSource = $key.GetValue('Scheme Source', $null); Items = [ordered]@{} }
  foreach ($n in $names) {
    $v = $key.GetValue($n, $null, 'DoNotExpandEnvironmentNames')
    if ($null -ne $v) { $saved.Items[$n] = @{ Value = [string]$v; Kind = [string]$key.GetValueKind($n) } }
  }
  $saved | ConvertTo-Json -Depth 5 | Set-Content -Path $Backup -Encoding UTF8
  Write-Host "Sauvegarde du schéma actuel : $Backup"
} else {
  Write-Host 'Un schéma Obsidian Duo est déjà actif : la sauvegarde d''origine est conservée.'
}

# 3) Écriture des 17 rôles + déclaration du schéma
$list = @()
foreach ($r in $Roles) {
  $path = Join-Path $Dest $Files[$r]
  $key.SetValue($r, $path, [Microsoft.Win32.RegistryValueKind]::String)
  $list += $path
}
$key.SetValue('', $Scheme, [Microsoft.Win32.RegistryValueKind]::String)
$key.SetValue('Scheme Source', 1, [Microsoft.Win32.RegistryValueKind]::DWord)    # 1 = schéma utilisateur
$key.Close()

$sch = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey("$RegPath\Schemes")
$sch.SetValue($Scheme, ($list -join ','), [Microsoft.Win32.RegistryValueKind]::String)
$sch.Close()

# 4) Rafraîchissement immédiat (SPI_SETCURSORS), sans redémarrer
[ObsidianDuo.Native]::SystemParametersInfo(0x0057, 0, [IntPtr]::Zero, 0x03) | Out-Null
# 5) Contrôle : Windows sait-il charger chacun des 17 fichiers ?
$bad = @()
foreach ($r in $Roles) {
  $h = [ObsidianDuo.Native]::LoadCursorFromFile((Join-Path $Dest $Files[$r]))
  if ($h -eq [IntPtr]::Zero) { $bad += $r; Write-Host ("  [X] {0,-12} {1} : Windows ne peut pas charger ce fichier" -f $r, $Files[$r]) -ForegroundColor Red }
  else                       { Write-Host ("  [OK] {0,-12} {1}" -f $r, $Files[$r]) }
}
$ok = $Roles.Count - $bad.Count
Write-Host "Schéma '$Scheme' installé et appliqué : $ok/$($Roles.Count) curseurs chargés. Désinstallation : .\uninstall.ps1"
if ($bad.Count) { Write-Warning ("Curseurs non chargés : " + ($bad -join ', ') + ". Ouvrez une issue sur GitHub avec cette liste, ou installez le mode eco (-Mode eco).") }
