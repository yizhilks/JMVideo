#Requires -RunAsAdministrator
param([ValidateSet('install','remove')][string]$Action='install')
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot\..\..").Path
$name='JMVideoCommunity'
$binary='"'+$root+'\runtime\python.exe" -B "'+$PSScriptRoot+'\service.py" --service'
$svc=Get-CimInstance Win32_Service -Filter "Name='JMVideoCommunity'"
if($svc -and ($svc.PathName -ne $binary -or $svc.StartName -ne 'NT AUTHORITY\LocalService')){
    throw 'This service belongs to another installation. Nothing changed.'
}
if($Action -eq 'remove'){
    if($svc){
        if($svc.State -ne 'Stopped'){Stop-Service -Name $name}
        & "$env:SystemRoot\System32\sc.exe" delete $name
        if($LASTEXITCODE){throw 'Service removal failed.'}
    }
    return
}
if($root -match '[%]'){throw 'Choose a path without percent signs.'}
& "$root\runtime\python.exe" -B "$PSScriptRoot\service.py" --check
if($LASTEXITCODE){throw 'Service interface unavailable.'}
if($svc -and $svc.State -eq 'Running'){Write-Host 'Already running.';return}
if(Test-Path "$root\logs\running"){throw 'Stop the existing process first using 03-stop.bat.'}
foreach($item in '','logs','temp'){
    $dir=$root
    $rights='RX'
    if($item){
        $dir=Join-Path $root $item
        if(!(Test-Path -LiteralPath $dir)){New-Item -ItemType Directory -Path $dir | Out-Null}
        $rights='M'
    }
    if((Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Unexpected link in service folder.'}
    & "$env:SystemRoot\System32\icacls.exe" $dir '/grant' ('*S-1-5-19:(OI)(CI)'+$rights) | Out-Null
    if($LASTEXITCODE){throw 'Could not set directory permissions.'}
}
if(!$svc){
    $spec=@{Name=$name;DisplayName='JM Video Community';PathName=$binary;ServiceType=[byte]16;ErrorControl=[byte]1;StartMode='Automatic';StartName='NT AUTHORITY\LocalService';DesktopInteract=$false}
    $result=Invoke-CimMethod -ClassName Win32_Service -MethodName Create -Arguments $spec
    if($result.ReturnValue -ne 0){throw "Service creation failed: $($result.ReturnValue)"}
}
Start-Service -Name $name
Get-Service -Name $name
