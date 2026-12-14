# Collects everything CAD4Ai needs that is NOT in the public plugin repo into your private backup repository
# (~\Documents\CAD4Ai-zaloha), then commits and pushes. setup.ps1 restores it on a new PC.
# Run after bigger work:  powershell -ExecutionPolicy Bypass -File "$HOME\Documents\CAD4Ai\setup\backup.ps1"
# Messages are without diacritics on purpose (Windows PowerShell 5.1 reads this file as ANSI).
$ErrorActionPreference = 'Stop'
$plugin = Split-Path $PSScriptRoot -Parent
$here = Join-Path $HOME 'Documents\CAD4Ai-zaloha'
$app = Join-Path $HOME '.CAD4Ai'
$claude = Join-Path $HOME '.claude'
if (-not (Test-Path "$here\.git")) { throw "No private backup repository in ${here}: gh repo clone TheBeckeros/CAD4Ai-zaloha `"$here`"" }

function Copy-Tree($from, $to, $skip) {
    if (-not (Test-Path $from)) { return }
    $opt = @($from, $to, '/MIR', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/XD', '__pycache__')
    if ($skip) { $opt += $skip }
    robocopy @opt | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed ($LASTEXITCODE): $from" }
}
function Copy-One($from, $toDir) {
    if (Test-Path $from) { New-Item -ItemType Directory -Force $toDir | Out-Null; Copy-Item $from $toDir -Force }
}

# CAD4Ai user data (cache, lib, live and locks are rebuilt by the plugin)
Copy-One (Join-Path $app 'settings.json') "$here\cad4ai-data"
Copy-Tree "$app\library" "$here\cad4ai-data\library"
Copy-Tree "$app\history" "$here\cad4ai-data\history"
Copy-Tree "$app\sessions" "$here\cad4ai-data\sessions"
Copy-Tree "$app\self-enhance" "$here\cad4ai-data\self-enhance" 'mine-cache'

# sources that may not be public (the scanned engineering tables book): files under 95 MB (GitHub's limit is 100 MB)
$src = Join-Path $HOME 'Documents\CAD4Ai-zdroje'
if (Test-Path $src) {
    New-Item -ItemType Directory -Force "$here\sources" | Out-Null
    Get-ChildItem $src -File | Where-Object { $_.Length -lt 95MB } | ForEach-Object { Copy-Item $_.FullName "$here\sources" -Force }
    Get-ChildItem $src -File | Where-Object { $_.Length -ge 95MB } | ForEach-Object { "Too big for the backup, keep it elsewhere: $($_.Name)" }
}

# Claude Code setup
Copy-One "$claude\CLAUDE.md" "$here\claude"
Copy-One "$claude\settings.json" "$here\claude"
Copy-One "$claude\model-retro-log.md" "$here\claude"
Copy-One "$claude\plugins\installed_plugins.json" "$here\claude"
Copy-Tree "$claude\skills\model-retro" "$here\claude\skills\model-retro"
Copy-Tree "$claude\skills\video-strih" "$here\claude\skills\video-strih" 'node_modules'
Get-ChildItem "$claude\projects" -Directory | Where-Object { $_.Name -match 'CAD4Ai' -and $_.Name -notmatch 'scratch' } | ForEach-Object {
    Copy-Tree (Join-Path $_.FullName 'memory') "$here\claude\memory\$($_.Name)"
}

# Python packages and an offline copy of the whole plugin history
python -m pip freeze | Set-Content "$here\requirements-full.txt" -Encoding utf8
git -C $plugin bundle create "$here\CAD4Ai-plugin.bundle" --all
if ($LASTEXITCODE -ne 0) { throw 'git bundle failed' }

# never push a key by accident
$secret = 'ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|BEGIN [A-Z ]*PRIVATE KEY'
$hits = Get-ChildItem $here -Recurse -File | Where-Object { $_.FullName -notmatch '\\\.git\\' -and $_.Extension -ne '.pdf' -and $_.Name -notlike '*.bundle' } |
    Select-String -Pattern $secret -List | ForEach-Object { $_.Path }
if ($hits) { $hits; throw 'Possible secret found in the files above, nothing was committed.' }

$name = 'TheBeckeros'; $mail = '357941975+TheBeckeros@users.noreply.github.com'
git -C $here add -A
git -C $here diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git -C $here -c "user.name=$name" -c "user.email=$mail" commit -q -m "Backup $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
}
git -C $here remote get-url origin 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) {
    git -C $here push -q origin main
    if ($LASTEXITCODE -ne 0) { throw 'git push failed' }
    'Backup pushed.'
} else { 'Backup committed locally, no remote set.' }
