# Sets up CAD4Ai on a Windows PC, new or existing: tools, Python packages, the plugin in Claude Code and - when you
# have access to your private backup repository - your own data (memory, self-enhance, own part families, history,
# skills, the scanned book). Existing files are never overwritten. Safe to run again.
#
# On a new PC (PowerShell):
#   irm https://raw.githubusercontent.com/TheBeckeros/CAD4Ai/main/setup/setup.ps1 | iex
# or, with the plugin already cloned:
#   powershell -ExecutionPolicy Bypass -File "$HOME\Documents\CAD4Ai\setup\setup.ps1"
#
# Messages are without diacritics on purpose (Windows PowerShell 5.1 reads this file as ANSI).
$ErrorActionPreference = 'Stop'
$plugin = Join-Path $HOME 'Documents\CAD4Ai'
$backup = Join-Path $HOME 'Documents\CAD4Ai-zaloha'
$app = Join-Path $HOME '.CAD4Ai'
$claude = Join-Path $HOME '.claude'
$publicRepo = 'https://github.com/TheBeckeros/CAD4Ai.git'
$privateRepo = 'TheBeckeros/CAD4Ai-zaloha'

function Need($cmd, $winget) {
    if (Get-Command $cmd -ErrorAction SilentlyContinue) { return }
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw "Missing '$cmd' and winget is not here: install $winget by hand." }
    "Installing $winget ..."
    winget install --silent --accept-package-agreements --accept-source-agreements --id $winget
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { throw "'$cmd' still missing after installing ${winget}: open a new PowerShell and run this again." }
}
function Copy-Missing($from, $to) {
    if (-not (Test-Path $from)) { return }
    robocopy $from $to /E /XC /XN /XO /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE): $from" }
}

'1/6 Tools'
Need git 'Git.Git'
Need python 'Python.Python.3.13'
Need gh 'GitHub.cli'
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
    'Claude Code is not installed: get it from https://claude.com/claude-code, sign in, then run this again.'
}

'2/6 Plugin source'
if (-not (Test-Path "$plugin\.claude-plugin")) {
    git clone $publicRepo $plugin
    if ($LASTEXITCODE -ne 0 -and (Test-Path "$backup\CAD4Ai-plugin.bundle")) {
        'GitHub is not reachable, using the offline copy from the backup.'
        git clone "$backup\CAD4Ai-plugin.bundle" $plugin
    }
    if (-not (Test-Path "$plugin\.claude-plugin")) { throw 'the plugin could not be cloned' }
}

'3/6 Python packages'
python -m pip install -r "$plugin\setup\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw 'pip install failed (use Python 3.13)' }

'4/6 Your private data (needs access to the private backup repository)'
if (-not (Test-Path "$backup\.git")) {
    gh auth status 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { 'Sign in to GitHub for your own data (optional):'; gh auth login }
    gh repo clone $privateRepo $backup 2>$null
    if ($LASTEXITCODE -ne 0) { 'No access to the private backup: the plugin works, your own data is not restored.' }
}
if (Test-Path "$backup\.git") {
    Copy-Missing "$backup\cad4ai-data" $app
    Copy-Missing "$backup\claude\skills" "$claude\skills"
    Copy-Missing "$backup\sources" (Join-Path $HOME 'Documents\CAD4Ai-zdroje')
    New-Item -ItemType Directory -Force $claude | Out-Null
    foreach ($f in 'CLAUDE.md', 'model-retro-log.md') {
        if ((Test-Path "$backup\claude\$f") -and -not (Test-Path "$claude\$f")) { Copy-Item "$backup\claude\$f" $claude }
    }
    # project memory: the folder name is the project path with everything but letters and digits turned into '-'
    $slug = $plugin -replace '[^A-Za-z0-9]', '-'
    Get-ChildItem "$backup\claude\memory" -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $target = if ($_.Name -eq 'C--Users-alber-Documents-CAD4Ai') { $slug } else { $_.Name }
        Copy-Missing $_.FullName "$claude\projects\$target\memory"
    }
    'Private data restored (nothing existing was overwritten).'
}
# viewer reachable from a tablet in the same network (delete the file to keep it on this PC only)
if (-not (Test-Path "$HOME\.CAD4Ai-lan")) { New-Item -ItemType File "$HOME\.CAD4Ai-lan" | Out-Null }

'5/6 Plugins in Claude Code'
if (Get-Command claude -ErrorAction SilentlyContinue) {
    claude plugin marketplace add $plugin
    claude plugin install CAD4Ai@CAD4Ai --scope user
    if ($LASTEXITCODE -ne 0) { throw 'CAD4Ai plugin install failed' }
    claude plugin marketplace add anthropics/claude-plugins-official
    claude plugin install superpowers@claude-plugins-official --scope user
}

'6/6 Check'
python "$plugin\viewer\cad4ai.py" setup --fix
'Done. Restart Claude Code, then type /CAD4Ai. SolidCraft panel: install setup\..\solidcraft-plugin\cad4ai.zip in SolidCraft (Preferences > Plugins).'
