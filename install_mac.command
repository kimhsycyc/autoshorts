#!/bin/bash
cd "$(dirname "$0")"
echo "=============================="
echo "  자동 쇼츠 설치 (Mac)"
echo "=============================="

if [ -x /opt/homebrew/bin/brew ]; then BREW=/opt/homebrew/bin/brew
elif [ -x /usr/local/bin/brew ]; then BREW=/usr/local/bin/brew
else
  echo ""
  echo "[1/5] Homebrew 설치"
  echo "      Mac 비밀번호를 물어보면 입력하고 엔터 (입력해도 글자가 안 보이는 게 정상)"
  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || exit 1
  if [ -x /opt/homebrew/bin/brew ]; then BREW=/opt/homebrew/bin/brew; else BREW=/usr/local/bin/brew; fi
fi
eval "$($BREW shellenv)"

echo ""
echo "[2/5] 필요한 프로그램 설치 (python, ffmpeg, whisper.cpp) - 시간이 걸립니다"
brew install python ffmpeg whisper.cpp || exit 1
PY="$(brew --prefix)/bin/python3"

echo ""
echo "[3/5] 글자 그리기 도구(Pillow) 설치"
"$PY" -c "import PIL" 2>/dev/null || brew install pillow 2>/dev/null
"$PY" -c "import PIL" 2>/dev/null || "$PY" -m pip install --user --break-system-packages pillow || exit 1

echo ""
echo "[4/5] 자동 쇼츠 복사 + 음성 인식 모델 다운로드 (약 547MB)"
mkdir -p ~/AutoShorts/models
cp -f autoshorts.py ~/AutoShorts/
[ -f ~/AutoShorts/title.txt ] || cp title.txt ~/AutoShorts/
[ -f ~/AutoShorts/fix.txt ] || cp fix.txt ~/AutoShorts/
M=~/AutoShorts/models/ggml-large-v3-turbo-q5_0.bin
if [ ! -f "$M" ] || [ "$(stat -f%z "$M")" -lt 500000000 ]; then
  curl -L --fail -o "$M" "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-large-v3-turbo-q5_0.bin" || exit 1
fi

echo ""
echo "[5/5] 바탕화면 아이콘 만들기"
rm -rf ~/Desktop/자동쇼츠.app
osacompile -o ~/Desktop/자동쇼츠.app droplet.applescript || exit 1

echo ""
echo "설치 완료! 바탕화면의 '자동쇼츠' 아이콘 위로 영상 파일들을 끌어다 놓으세요."
read -n 1 -s -r -p "아무 키나 누르면 창이 닫힙니다"
