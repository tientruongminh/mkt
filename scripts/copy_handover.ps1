# Copy the project to another location for handover (see docs/BAN_GIAO.md, section 3).
# Never copies private/, .env, spreadsheets (FiinGroup data is confidential) or rebuildable folders.
#
#   powershell -ExecutionPolicy Bypass -File scripts\copy_handover.ps1 -Target D:\handover\market-intelligence
#   -Archive     also pack the copy as <Target>.tar.gz, to upload to a Linux/Jupyter server
#   -DryRun      list what would be copied
#   -WithGolden  include eval\golden\docs (~300 MB of public PDFs)
# The target is a folder on this Windows machine; a server path such as /home/... cannot be reached from here.
param(
    [Parameter(Mandatory = $true)][string]$Target,
    [switch]$Archive,
    [switch]$DryRun,
    [switch]$WithGolden
)
$ErrorActionPreference = 'Stop'
if ($Target.StartsWith('/')) {
    throw "Target '$Target' looks like a Linux server path. Use a local folder with -Archive, then upload the .tar.gz to the server (docs/BAN_GIAO.md, section 3)."
}
$Root = Split-Path -Parent $PSScriptRoot
$Target = [IO.Path]::GetFullPath($Target)
if ($Target.StartsWith($Root, [StringComparison]::OrdinalIgnoreCase)) { throw "Target must be outside the project folder." }

$excludeDirs = @(
    (Join-Path $Root 'private'),
    (Join-Path $Root 'var\live\runs'),       # 4.3 GB of per-run UI exports, rebuilt by the next run
    (Join-Path $Root 'var\pages'),           # GitLab Pages clone: clone again on the new machine
    (Join-Path $Root 'var\site'),
    '__pycache__', '.git', '.venv', 'notebook-pilot', 'notebook-smoke'
)
if (-not $WithGolden) { $excludeDirs += (Join-Path $Root 'eval\golden\docs') }
$excludeFiles = @('.env', '.env.*', '*.xlsx', '*.xlsm', '*.xls', '*.pyc', '*.key', '*.pem', 'id_rsa*', 'id_ed25519*')

$rcArgs = @($Root, $Target, '/E', '/R:1', '/W:1', '/NP', '/NDL', '/XD') + $excludeDirs + @('/XF') + $excludeFiles
if ($DryRun) { $rcArgs += '/L' }
robocopy @rcArgs | Select-Object -Last 14
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }
if ($DryRun) { exit 0 }

$leaks = @(Get-ChildItem -Path $Target -Recurse -Force -File -Include '*.xlsx', '*.xlsm', '*.xls', '.env' -ErrorAction SilentlyContinue)
$leaks += @(Get-ChildItem -Path (Join-Path $Target 'private') -Force -ErrorAction SilentlyContinue)
if ($leaks.Count) { throw "Confidential files found in the copy: $($leaks.FullName -join ', ')" }
Write-Output "Copied to $Target."

if ($Archive) {
    # tar.exe ships with Windows 10+; unlike Compress-Archive in PowerShell 5.1 it writes '/' paths that Linux unpacks correctly.
    $parent = Split-Path -Parent $Target
    $name = Split-Path -Leaf $Target
    $packed = "$Target.tar.gz"
    & tar.exe -czf $packed -C $parent $name
    if ($LASTEXITCODE -ne 0) { throw "tar failed with exit code $LASTEXITCODE" }
    Write-Output ("Archive: {0} ({1:N0} MB)" -f $packed, ((Get-Item $packed).Length / 1MB))
    Write-Output "On the server: upload it, then in a terminal: tar -xzf $name.tar.gz"
}
Write-Output "Next: follow docs/BAN_GIAO.md section 4 (key, Pages clone, smoke test)."
exit 0
