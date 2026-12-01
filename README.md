# Obsidian Duo — curseurs Windows

Pack de curseurs noirs pour **Windows 10 / 11** : la flèche classique redessinée (pointe fine, bords arrondis), remplissage `#0B0B0F`, contour d'accent de 1,5 px et fine ombre portée. 17 curseurs, 4 couleurs, 3 modes d'installation.

**Rouge + tout animé par défaut.**

- **17 curseurs** : les 15 rôles classiques + *Location Select* (Pin) et *Person Select* (Person) de Windows 10/11.
- **Multi-tailles** pour les versions fixes : 32 / 48 / 64 / 96 / 128 px (mise à l'échelle Windows de 100 % à 300 %).
- **Installation sans droits administrateur**, avec sauvegarde de ton schéma actuel et désinstallation propre.

## Les 3 modes

| Mode | Contenu | Pour qui |
|---|---|---|
| **Complet** *(défaut)* | Les 17 curseurs sont animés | Le rendu complet du pack |
| **Sobre** | Tout est fixe, sauf **Wait** et **AppStarting** (les curseurs de chargement) qui restent animés | Un bureau calme, avec un retour visuel quand Windows travaille |
| **Eco** | Les 17 curseurs sont fixes | Le plus léger et le plus compatible |

Couleurs : **rouge** *(défaut)*, **cyan**, **violet**, **blanc**. Chaque couleur existe dans les trois modes.

Aperçu interactif (couleurs, modes, fonds clair / sombre / chargé) : [`docs/preview.html`](docs/preview.html) — à ouvrir dans un navigateur, ou en ligne avec GitHub Pages (*Settings → Pages → Branch `main`, dossier `/docs`*).

## Installation

Télécharge la dernière version dans l'onglet **Releases** (ou clone le dépôt), puis choisis **une** des méthodes.

### 1. Double-clic (le plus simple)

Lance **`install.bat`** : il te demande le mode puis la couleur, et applique le schéma immédiatement.

### 2. PowerShell (sans droits admin, application immédiate)

```powershell
cd chemin\vers\ObsidianDuo

# Défaut : rouge, complet (tout animé)
powershell -ExecutionPolicy Bypass -File .\install.ps1

# Autres modes et couleurs
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode sobre
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Mode eco
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Couleur violet -Mode sobre
```

`-Couleur` : `rouge` (défaut), `cyan`, `violet`, `blanc`, ou le nom d'une variante personnalisée.
`-Mode` : `complet` (défaut), `sobre`, `eco`. (`-SansAnimation` fonctionne toujours : c'est un alias de `-Mode eco`.)

Le script copie les fichiers dans `%LOCALAPPDATA%\ObsidianDuo\<couleur>-<mode>`, **sauvegarde ton schéma actuel** (`backup.json`), écrit les 17 valeurs de `HKCU\Control Panel\Cursors`, ajoute le schéma à la liste, rafraîchit les curseurs sans redémarrer, puis **vérifie que Windows charge bien chaque fichier** (`[OK]` / `[X]` par curseur).

### 3. Clic droit sur un `.inf` (installation système, demande l'admin)

Dans `cursors/<couleur>/` :

| Mode | Fichier à installer (clic droit → **Installer**) | Nom du modèle dans Windows |
|---|---|---|
| Complet | `install.inf` | Obsidian Duo Rouge |
| Sobre | `install-sobre.inf` | Obsidian Duo Rouge (Sobre) |
| Eco | `install-eco.inf` | Obsidian Duo Rouge (Eco) |

Puis *Paramètres de la souris → Paramètres supplémentaires de la souris → onglet **Pointeurs*** → menu **Modèle** → choisis le schéma → **Appliquer**.

## Changer de couleur ou de mode

Relance simplement l'installation avec une autre couleur / un autre mode : ta sauvegarde d'origine est conservée. Tous les schémas installés restent aussi disponibles dans l'onglet *Pointeurs*.

## Désinstaller

```powershell
powershell -ExecutionPolicy Bypass -File .\uninstall.ps1
```

Restaure ta sauvegarde (ou le schéma Windows par défaut s'il n'y en a pas), retire les schémas « Obsidian Duo … » de la liste et supprime les fichiers. Si tu as utilisé un `.inf`, les copies dans `C:\Windows\Cursors\ObsidianDuo-*` se suppriment depuis un PowerShell administrateur (le script s'en charge s'il est lancé ainsi).

## Contenu du dépôt

```
cursors/
  rouge/  cyan/  violet/  blanc/     17 .ani + 17 *_static.cur + 3 .inf (complet, sobre, eco)
install.bat                          installation guidée (double-clic)
install.ps1  uninstall.ps1           installation / retrait sans droits administrateur
generate.py                          le générateur complet (rend les .cur, .ani, .inf et l'aperçu)
docs/preview.html                    aperçu interactif
```

## Régénérer / créer ta propre couleur

```bash
pip install -r requirements.txt            # pillow + numpy
python generate.py                         # les 4 variantes + docs/preview.html
python generate.py --accent "#FF8800" --name orange    # nouvelle variante -> cursors/orange/
python generate.py --stroke 2.0            # contour plus épais
python generate.py --verify                # relit et contrôle tous les fichiers
```

Ensuite : `.\install.ps1 -Couleur orange -Mode sobre`. Les réglages (couleurs, épaisseur du trait, durées d'animation, tailles) sont les constantes en haut de `generate.py`.

## Remarques techniques

- Les `.cur` et les images des `.ani` sont en 32 bits ARGB (alpha propre) ; les `.ani` sont du RIFF ACON standard.
- **Animations** : les `.ani` contiennent une seule taille par image (48 px, réglable via `ANI_SIZES`), comme les animations fournies par Windows, car les `.ani` à plusieurs tailles par image ne se chargent pas de façon fiable. Sur un écran très agrandi, Windows agrandit ces images : un peu moins net que les `.cur`.
- Si une animation ne se charge pas, `install.ps1` l'indique par `[X]` : installe alors le mode **sobre** ou **eco**.

## Licence

[MIT](LICENSE)
