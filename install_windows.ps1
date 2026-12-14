$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Write-Host '=============================='
Write-Host '  자동 쇼츠 설치 (Windows)'
Write-Host '=============================='

$src = $PSScriptRoot
# 한글 사용자 이름이어도 문제없도록 공용 폴더(C:\Users\Public)에 설치
$dst = Join-Path $env:PUBLIC 'AutoShorts'
New-Item -ItemType Directory -Force -Path (Join-Path $dst 'bin'), (Join-Path $dst 'models') | Out-Null

function Find-Py {
  foreach ($p in @("$env:LOCALAPPDATA\Programs\Python\Launcher\py.exe", "$env:WINDIR\py.exe")) {
    if (Test-Path $p) { return $p }
  }
  $c = Get-Command py -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  return $null
}

Write-Host ''
Write-Host '[1/5] Python 확인'
$py = Find-Py
if (-not $py) {
  Write-Host '      Python 설치 중...'
  winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
  $py = Find-Py
}
if (-not $py) { throw 'Python을 설치하지 못했습니다. python.org에서 직접 설치한 뒤 다시 실행하세요.' }
& $py -3 -m pip install --upgrade --user pillow
if ($LASTEXITCODE -ne 0) { throw 'Pillow 설치 실패' }

Write-Host ''
Write-Host '[2/5] ffmpeg 다운로드'
if (-not (Test-Path (Join-Path $dst 'bin\ffmpeg.exe'))) {
  $z = Join-Path $env:TEMP 'autoshorts_ffmpeg.zip'
  $x = Join-Path $env:TEMP 'autoshorts_ffmpeg'
  curl.exe -L --fail -o $z 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
  if ($LASTEXITCODE -ne 0) { throw 'ffmpeg 다운로드 실패' }
  Expand-Archive -Path $z -DestinationPath $x -Force
  Get-ChildItem $x -Recurse -Include 'ffmpeg.exe', 'ffprobe.exe' | Copy-Item -Destination (Join-Path $dst 'bin') -Force
}

Write-Host ''
Write-Host '[3/5] 음성 인식 프로그램(whisper.cpp) 다운로드'
if (-not (Get-ChildItem (Join-Path $dst 'bin') -Recurse -Filter 'whisper-cli.exe' -ErrorAction SilentlyContinue)) {
  $z = Join-Path $env:TEMP 'autoshorts_whisper.zip'
  curl.exe -L --fail -o $z 'https://github.com/ggml-org/whisper.cpp/releases/latest/download/whisper-bin-x64.zip'
  if ($LASTEXITCODE -ne 0) { throw 'whisper.cpp 다운로드 실패' }
  Expand-Archive -Path $z -DestinationPath (Join-Path $dst 'bin\whisper') -Force
}

Write-Host ''
Write-Host '[4/5] 음성 인식 모델 다운로드 (약 547MB)'
$m = Join-Path $dst 'models\ggml-large-v3-turbo-q5_0.bin'
if (-not (Test-Path $m) -or (Get-Item $m).Length -lt 500000000) {
  curl.exe -L --fail -o $m 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin'
  if ($LASTEXITCODE -ne 0) { throw '모델 다운로드 실패' }
}

Write-Host ''
Write-Host '[5/5] 프로그램 복사 + 바탕화면 아이콘 만들기'
Copy-Item (Join-Path $src 'autoshorts.py') $dst -Force
if (-not (Test-Path (Join-Path $dst 'title.txt'))) { Copy-Item (Join-Path $src 'title.txt') $dst }
if (-not (Test-Path (Join-Path $dst 'fix.txt'))) { Copy-Item (Join-Path $src 'fix.txt') $dst }
$run = Join-Path $dst 'run.bat'
$bat = @"
@echo off
chcp 65001 >nul
set PYTHONUTF8=1
if "%~1"=="" (
  echo Drag video files onto this icon.
  start "" "$dst"
  pause
  exit /b
)
"$py" -3 "$dst\autoshorts.py" %*
if errorlevel 1 (
  echo.
  echo [ERROR] Something went wrong. Please send a screenshot of this window.
  pause
  exit /b
)
echo.
echo Done!
timeout /t 5
"@
[IO.File]::WriteAllText($run, $bat.Replace("`n", "`r`n"), (New-Object Text.UTF8Encoding $false))
$desk = [Environment]::GetFolderPath('Desktop')
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path $desk '자동쇼츠.lnk'))
$lnk.TargetPath = $run
$lnk.WorkingDirectory = $dst
$lnk.Save()

Write-Host ''
Write-Host '설치 완료! 바탕화면의 [자동쇼츠] 아이콘 위로 영상 파일들을 끌어다 놓으세요.'
