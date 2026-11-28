# SPDX-License-Identifier: AGPL-3.0-only
# Create the Pranix server on Oracle Cloud Always Free, retrying patiently until Arm capacity appears (O0).
#
# Runs on your Windows PC with Oracle's own CLI. It only ever asks for ONE VM.Standard.A1.Flex with
# 2 OCPUs and 12 GB (inside the Always Free limits, D66), and stops as soon as one exists.
#
# One-time setup (README section 1b):
#   1. Install the OCI CLI, then run:  oci setup config
#      It makes an API key pair under %USERPROFILE%\.oci. Upload the PUBLIC part in the console:
#      Profile (top right) -> My profile -> API keys -> Add API key -> Paste public key.
#      The private API key never leaves your PC; never paste it anywhere.
#   2. Create the network once in the console (you already have pranix-vcn with a public subnet).
#
# Run:
#   pwsh -ExecutionPolicy Bypass -File .\create-instance.ps1 -SshKeyFile "$HOME\Downloads\ssh-key-2026-11-28.key.pub"
#
# Errors and what the script does:
#   "Out of host capacity" / "Out of capacity for shape" -> normal; tries the next availability domain, then waits
#   429 "Too many requests for the tenant"               -> Oracle's API rate limit: waits much longer (15 min, then 30)
#   LimitExceeded / quota / auth errors                  -> stops and tells you; retrying would not help

param(
    [Parameter(Mandatory = $true)][string]$SshKeyFile,     # your SSH PUBLIC key (.pub), never the private key
    [string]$Name = "pranix",
    [string]$SubnetName = "public subnet-pranix-vcn",
    [int]$Ocpus = 2,
    [int]$MemoryGb = 12,
    [int]$WaitSeconds = 300,                              # between rounds; gentler is safer for the account
    [double]$MaxHours = 72
)
$ErrorActionPreference = "Stop"
# PowerShell 7.3+ otherwise turns ANY stderr line from oci.exe into a terminating error mid-capture
# (even on exit code 0, e.g. a one-time CLI notice), which truncates/garbles what 2>&1 below collects
# and makes ConvertFrom-Json fail on a fragment. Native command output must stay plain text here.
$PSNativeCommandUseErrorActionPreference = $false
$Shape = "VM.Standard.A1.Flex"

function Say([string]$text) { Write-Host ("[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $text) }

# On Windows the OCI CLI checks the key file's permissions by starting Windows PowerShell 5.1 with Get-Acl.
# Started from PowerShell 7, that child inherits 7's module path, fails to load Get-Acl and prints an error
# on stderr (the real answer still arrives on stdout). Skip that check; it is only a warning anyway.
$env:OCI_CLI_SUPPRESS_FILE_PERMISSIONS_WARNING = "True"

function Invoke-Oci([string[]]$OciArgs) {
    $ErrorActionPreference = "Continue"
    $all = & oci @OciArgs 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    # Keep stdout (the CLI's JSON) apart from stderr (errors and notices), so a stray notice can never
    # break JSON parsing. Text holds both, for matching error messages like "Out of host capacity".
    $isErr = { $_ -is [System.Management.Automation.ErrorRecord] }
    $outLines = @($all | Where-Object { -not (& $isErr) } | ForEach-Object { $_.ToString() })
    $errLines = @($all | Where-Object { & $isErr } | ForEach-Object { $_.Exception.Message })
    return [pscustomobject]@{
        Code = $code
        Out  = ($outLines -join "`n")
        Err  = ($errLines -join "`n")
        Text = (($errLines + $outLines) -join "`n")
    }
}

function Json-Of($result) {
    if ($result.Code -ne 0) { throw "OCI CLI failed:`n$($result.Text)" }
    try {
        return ($result.Out | ConvertFrom-Json)
    } catch {
        throw "OCI CLI returned text that wasn't JSON (exit code was 0):`n$($result.Text)"
    }
}

# ---------- checks before anything is created ----------
if ($Ocpus -gt 2 -or $MemoryGb -gt 12) { throw "Pranix stays at 2 OCPUs and 12 GB (D66). Refusing $Ocpus OCPUs / $MemoryGb GB." }
if (-not (Get-Command oci -ErrorAction SilentlyContinue)) { throw "The OCI CLI isn't installed or isn't on PATH. See README section 1b." }
if (-not (Test-Path $SshKeyFile)) { throw "No file at $SshKeyFile" }
$firstLine = (Get-Content $SshKeyFile -TotalCount 1)
if ($firstLine -match "PRIVATE KEY") { throw "$SshKeyFile is a PRIVATE key. Give the .pub file instead, and keep the private key to yourself." }
if ($firstLine -notmatch "^(ssh-rsa|ssh-ed25519|ecdsa-sha2-)") { throw "$SshKeyFile doesn't look like an SSH public key." }

$configFile = Join-Path $HOME ".oci\config"
if (-not (Test-Path $configFile)) { throw "No $configFile. Run: oci setup config" }
$tenancy = ((Get-Content $configFile | Select-String '^\s*tenancy\s*=').Line -split '=', 2)[1].Trim()
Say "Tenancy (root compartment): $($tenancy.Substring(0, 30))..."

$ads = (Json-Of (Invoke-Oci @("iam", "availability-domain", "list", "--compartment-id", $tenancy))).data | ForEach-Object { $_.name }
Say ("Availability domains: " + ($ads -join ", "))

$subnet = (Json-Of (Invoke-Oci @("network", "subnet", "list", "--compartment-id", $tenancy, "--all"))).data |
    Where-Object { $_.'display-name' -eq $SubnetName } | Select-Object -First 1
if (-not $subnet) { throw "No subnet named '$SubnetName'. Check the name in Networking -> Virtual cloud networks." }
Say "Subnet: $SubnetName"

$image = (Json-Of (Invoke-Oci @("compute", "image", "list", "--compartment-id", $tenancy, "--operating-system", "Canonical Ubuntu",
            "--operating-system-version", "24.04", "--shape", $Shape, "--sort-by", "TIMECREATED", "--sort-order", "DESC", "--all"))).data |
    Where-Object { $_.'display-name' -notmatch "Minimal" } | Select-Object -First 1
if (-not $image) { throw "No Ubuntu 24.04 image for $Shape found." }
Say "Image: $($image.'display-name')"

function Existing {
    $list = (Json-Of (Invoke-Oci @("compute", "instance", "list", "--compartment-id", $tenancy, "--display-name", $Name, "--all"))).data
    return $list | Where-Object { $_.'lifecycle-state' -notin @("TERMINATED", "TERMINATING") } | Select-Object -First 1
}
$already = Existing
if ($already) { Say "An instance named '$Name' already exists ($($already.'lifecycle-state')). Nothing to do."; exit 0 }

$shapeFile = Join-Path $env:TEMP "pranix-shape.json"
Set-Content -Path $shapeFile -Value ('{"ocpus": ' + $Ocpus + ', "memoryInGBs": ' + $MemoryGb + '}') -Encoding ascii

# ---------- the patient loop ----------
$deadline = (Get-Date).AddHours($MaxHours)
$round = 0
$wait = $WaitSeconds
while ((Get-Date) -lt $deadline) {
    $round++
    foreach ($ad in $ads) {
        Say "Round $round, $ad : asking for $Shape ($Ocpus OCPU, $MemoryGb GB)..."
        $r = Invoke-Oci @("compute", "instance", "launch", "--compartment-id", $tenancy, "--availability-domain", $ad,
            "--shape", $Shape, "--shape-config", "file://$shapeFile", "--image-id", $image.id, "--subnet-id", $subnet.id,
            "--assign-public-ip", "true", "--display-name", $Name, "--ssh-authorized-keys-file", $SshKeyFile,
            "--wait-for-state", "RUNNING", "--max-wait-seconds", "900")
        if ($r.Code -eq 0) {
            $inst = (Json-Of $r).data
            Say "Created! Instance $($inst.id) is $($inst.'lifecycle-state')."
            $vnics = (Json-Of (Invoke-Oci @("compute", "instance", "list-vnics", "--instance-id", $inst.id))).data
            $ip = ($vnics | Select-Object -First 1).'public-ip'
            Say "Public IP: $ip   Next: README section 2 (open ports 80 and 443), then: ssh ubuntu@$ip"
            try { [console]::beep(880, 400) } catch { }   # a sound on Windows; ignored elsewhere
            exit 0
        }
        $t = $r.Text
        if ($t -match "Out of host capacity|Out of capacity|InternalError") {
            Say "No free Arm capacity in $ad right now."
            $wait = $WaitSeconds
        } elseif ($t -match "TooManyRequests|Too many requests|429") {
            $wait = [math]::Min([math]::Max($wait * 2, 900), 1800)
            Say "Oracle says too many requests (429). Backing off for $([int]($wait / 60)) minutes."
            break
        } else {
            # A created-but-failed launch could leave an instance behind: check before stopping
            $already = Existing
            if ($already) { Say "An instance named '$Name' now exists ($($already.'lifecycle-state')). Check the console."; exit 0 }
            Say "Stopping: this error won't fix itself by retrying."
            Write-Host $t
            exit 1
        }
        Start-Sleep -Seconds (20 + (Get-Random -Maximum 20))   # a short, polite gap between domains
    }
    $sleep = $wait + (Get-Random -Maximum 60)
    Say "Waiting $([int]($sleep / 60)) min $($sleep % 60) s before the next round (Ctrl+C to stop)."
    Start-Sleep -Seconds $sleep
}
Say "Gave up after $MaxHours hours. Run it again later; capacity often frees up overnight or early morning."
exit 2
