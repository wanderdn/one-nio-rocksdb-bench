param([switch]$Resume)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/run.ps1" -Image 'one-nio-rocks-bench:mutation4' -SkipBuild -SkipPrepare -FunctionsOnly -CpuSet '2-5' -Threads 4 -MultiSize 32 -MutationRps 100
$resultDir=Join-Path $PSScriptRoot 'results/mutation4'
New-Item -ItemType Directory -Force $resultDir | Out-Null
$cases=@(
 @('multi','multi','row-rw-async','/opt/rocks-native/uring_enable.so:/usr/lib/x86_64-linux-gnu/liburing.so.2'),
 @('get','get','block-rw','/opt/rocks-native/uring_enable.so:/usr/lib/x86_64-linux-gnu/liburing.so.2'),
 @('nio','nio','mmap','/opt/rocks-native/uring_enable.so:/usr/lib/x86_64-linux-gnu/liburing.so.2'),
 @('multi-no-uring','multi','row-rw-async','/usr/lib/x86_64-linux-gnu/liburing.so.2')
)
$plan=@()
for($round=1;$round -le 5;$round++) {
 for($slot=0;$slot -lt 4;$slot++) {
  $case=$cases[($slot+$round-1)%4]
  $memories=if(($round+$slot)%2 -eq 1){@(1,2)}else{@(2,1)}
  foreach($memory in $memories) {
   $plan += [pscustomobject]@{label="mutation-r$round-m$memory-$($case[0])";round=$round;memoryGiB=$memory;engine=$case[1];api=$case[0];profile=$case[2];preload=$case[3];cacheBytes=[long]$memory*805306368;passes=1000;warmup=200;threads=4;multiSize=32;cpus='2-5'}
  }
 }
}
$plan | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $resultDir 'plan.json')
$sourceVolume=$Volume
$done=0
foreach($item in $plan) {
 $path=Join-Path $resultDir "$($item.label).log"
 if($Resume -and (Test-Path $path)) {
  $saved=Get-Content $path
  $meta=Join-Path $resultDir "$($item.label).container.json"
  if((Test-Path $meta) -and ($saved | Select-String '^RESULT ') -and ($saved | Select-String '^MUTATIONS .*"phase":1')) {
   $state=(Get-Content -Raw $meta|ConvertFrom-Json)[0].State
   if($state.ExitCode -eq 0){$done++;continue}
  }
 }
 $existing=docker ps -a --filter "name=^/onr-$($item.label)$" --format '{{.ID}}'
 Check-Exit 'inspect prior attempt'
 if($existing){
  $prior=(docker inspect $existing|ConvertFrom-Json)[0]
  Check-Exit 'inspect prior state'
  if($prior.State.Running -or $prior.Config.Image -ne $Image){throw 'Prior attempt is active or uses another image; inspect it before resuming'}
  docker rm $existing | Out-Null
  Check-Exit 'remove stopped prior attempt'
 }
 Write-Host "SERIES_START $($done+1)/40 $($item.label) $(Get-Date -Format o)"
 # A unique scratch volume per attempt; never modify the immutable source volume.
 $Volume="onr-mutation-"+[guid]::NewGuid().ToString('N')
 docker volume create $Volume | Out-Null
 Check-Exit 'create scratch volume'
 docker run --rm --entrypoint sh --memory=512m --memory-swap=512m --cpuset-cpus=2-5 --mount "type=volume,src=$sourceVolume,dst=/source,readonly" --mount "type=volume,src=$Volume,dst=/data" $Image -c 'cp -a --sparse=always /source/. /data/'
 Check-Exit 'copy pristine dataset'
 $result=Invoke-Bench $item.label $item.engine 'uniform' $item.profile 1000 200 $true $item.preload "$($item.memoryGiB)g" $item.cacheBytes
 if($result.gets -ne 5000000){throw "Invalid result: $($item.label)"}
 $mutations=Get-Content $path | Where-Object {$_ -match '^MUTATIONS ' } | Select-Object -Last 1
 if(!$mutations){throw "Missing writer metrics: $($item.label)"}
 $writer=$mutations.Substring(10)|ConvertFrom-Json
 if($writer.phase -ne 1 -or $writer.completed -lt 1 -or $writer.verifiedKeys -lt 1){throw 'Invalid writer result'}
 docker volume rm $Volume | Out-Null
 Check-Exit 'remove completed scratch volume'
 $done++
 Write-Host "SERIES_DONE $done/40 $($item.label) $(Get-Date -Format o)"
}
docker run --rm --entrypoint sh --mount "type=bind,src=$PSScriptRoot,dst=/report" -w /report one-nio-rocks-bench:mutation4 -c 'python3 analyze.py --suite mutation4 && python3 report-mutation4.py'
Check-Exit 'repeated report'
Write-Host 'MUTATION4 SERIES COMPLETE'
