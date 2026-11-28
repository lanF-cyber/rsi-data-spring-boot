#requires -Version 7.3
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Materials,
    [string]$Cache = (Join-Path $env:LOCALAPPDATA 'rsi-cosql-tools'),
    [string]$DatabaseRoot
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$back = (Get-Item "$PSScriptRoot/..").FullName
$parent = Split-Path $back
$front = Join-Path $parent 'rsi-data-platform'
$visual = Join-Path $parent 'rsi-data-visual'
$Cache = [IO.Path]::GetFullPath($Cache)
$tools = Join-Path $Cache 'tools'
$settings = (Get-Item -LiteralPath (Join-Path $Materials 'settings.xml')).FullName
$zip = (Get-Item -LiteralPath (Join-Path $Materials '0.1.2.zip')).FullName
$node = (Get-Command node.exe).Source
$npm = (Get-Command npm.cmd).Source
& $node -e "if(Number(process.versions.node.split('.')[0]) !== 24) throw Error('Use Node.js 24.x')"
python -c "import sys; assert sys.version_info >= (3, 10), 'Python 3.10+ required'"
$null = New-Item -ItemType Directory -Force -Path "$tools/jdk8", "$tools/maven", "$tools/course-deps", "$back/.rsi"

if (!(Test-Path -LiteralPath $front)) {
    git clone --branch homework --single-branch https://github.com/lanF-cyber/rsi-data-platform.git $front
}
if (!(Test-Path -LiteralPath "$front/public/cases/index.json") -or !(Test-Path -LiteralPath "$front/public/studies/index.json")) {
    throw "The study catalogue is missing in $front. Update the homework branch of the personal frontend before preparing."
}
$visualRevision = 'b80f121c3752f5cb2b566983f0ba664c57c9d13c'
if (!(Test-Path -LiteralPath $visual)) {
    git clone --branch dev_main --single-branch https://github.com/ymxiong/rsi-data-visual.git $visual
    git -C $visual checkout --detach $visualRevision
}
if ((git -C $visual rev-parse HEAD) -ne $visualRevision) { throw "Expected $visualRevision in $visual" }

function Get-CheckedFile($url, $target, $hash) {
    if ((Test-Path -LiteralPath $target) -and (Get-FileHash -LiteralPath $target).Hash -eq $hash) { return }
    curl.exe -fLsS --retry 2 --connect-timeout 20 --max-time 600 -o "$target.part" $url
    if ((Get-FileHash -LiteralPath "$target.part").Hash -ne $hash) { throw "Download checksum mismatch: $target" }
    Move-Item -LiteralPath "$target.part" -Destination $target -Force
}
Get-CheckedFile 'https://corretto.aws/downloads/resources/8.514.01.1/amazon-corretto-8.514.01.1-windows-x64-jdk.zip' "$tools/jdk.zip" '73AAA322A40C9A9786075618E16384E3CADD83EF9C264AE48CF1AFBD4B5F549C'
Get-CheckedFile 'https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.16/apache-maven-3.9.16-bin.zip' "$tools/maven.zip" '5AF3B743DD8B876B5C45DA33B676251E5F1687712644ABB4EE519CA56E1D89CE'
Get-CheckedFile 'https://repo.maven.apache.org/maven2/com/h2database/h2/1.4.199/h2-1.4.199.jar' "$tools/h2-1.4.199.jar" '3125A16743BC6B4CFBB61ABBA783203F1FB68230AA0FDC97898F796F99A5D42E'
if (!(Test-Path "$tools/jdk8/bin/java.exe")) { tar.exe -xf "$tools/jdk.zip" --strip-components=1 -C "$tools/jdk8" }
if (!(Test-Path "$tools/maven/bin/mvn.cmd")) { tar.exe -xf "$tools/maven.zip" --strip-components=1 -C "$tools/maven" }
$env:JAVA_HOME = (Get-Item "$tools/jdk8").FullName
$env:MAVEN_OPTS = '-Dfile.encoding=UTF-8'
$mvn = "$tools/maven/bin/mvn.cmd"
tar.exe -xf $zip -C "$tools/course-deps" '0.1.2/scheduler-core-0.1.2.jar' '0.1.2/scheduler-core-0.1.2.pom'
$scheduler = "$tools/course-deps/0.1.2/scheduler-core-0.1.2"
if ((Get-FileHash "$scheduler.jar").Hash -ne '042BAEF052033F3445D47F5B0CC69035FBE4330954FD5B48A1C75D7E9FC51AED') { throw 'Unexpected scheduler JAR' }
$mavenArgs = @('-B', '-ntp', '-s', $settings, "-Dmaven.repo.local=$Cache/m2")
& $mvn @mavenArgs 'org.apache.maven.plugins:maven-install-plugin:3.1.4:install-file' "-Dfile=$scheduler.jar" "-DpomFile=$scheduler.pom"
& $mvn @mavenArgs -f "$back/pom.xml" -pl core-starter -am '-Dmaven.test.skip=true' clean install

$env:npm_config_fetch_timeout = '240000'
$env:pnpm_config_fetch_timeout = '240000'
$pnpm = "$tools/js/node_modules/pnpm/bin/pnpm.cjs"
$esbuild = "$tools/js/node_modules/esbuild/bin/esbuild"
& $npm install --prefix "$tools/js" --no-save --no-audit --no-fund pnpm@11.25.0 esbuild@0.17.19
Push-Location $visual
try {
    & $node $esbuild src/index.ts --bundle --platform=browser --format=cjs --packages=external --loader:.svg=dataurl --outfile=dist/index.js
} finally { Pop-Location }
$pnpmStore = Join-Path $Cache 'pnpm-store'
$modulesFile = Join-Path $front 'node_modules/.modules.yaml'
if ((Test-Path -LiteralPath $modulesFile) -and !$PSBoundParameters.ContainsKey('Cache')) {
    # The pinned pnpm 11 writes its module metadata in JSON (valid YAML).
    $metadata = Get-Content -LiteralPath $modulesFile -Raw
    if ($metadata.TrimStart().StartsWith('{')) {
        $installedStore = ($metadata | ConvertFrom-Json).storeDir
        if ($installedStore -and (Split-Path -Leaf $installedStore) -eq 'v11' -and (Test-Path -LiteralPath $installedStore)) {
            $pnpmStore = Split-Path -Parent $installedStore
        }
    }
}
& $node $pnpm --dir $front install --frozen-lockfile --store-dir $pnpmStore
if ((Get-FileHash "$visual/dist/index.js").Hash -ne (Get-FileHash "$front/node_modules/@horsecoder/visual-core/dist/index.js").Hash) {
    throw 'Installed visual-core differs from the course build'
}
Push-Location $front
try {
    & $node node_modules/typescript/bin/tsc -p tsconfig.harness.json
    & $node node_modules/next/dist/bin/next build
} finally { Pop-Location }
$dbArgs = @('--studies')
if ($DatabaseRoot) { $dbArgs += @('--database-root', $DatabaseRoot) }
$dbDir = python -B "$back/harness/datasets.py" @dbArgs
@{cache=$Cache; databaseRoot=$dbDir; frontend=$front} | ConvertTo-Json | Set-Content -Encoding utf8NoBOM "$back/.rsi/setup.json"
Write-Host "Ready. Start the platform with ./scripts/start.ps1"
