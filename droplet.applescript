on run
	display dialog "편집할 영상 파일들을 이 아이콘 위로 끌어다 놓으세요." & return & return & "• 파일 이름 순서대로 이어붙입니다 (예: 01 인트로.mov, 02 화면.mov)" & return & "• 제목, 틀린 말 고치기, 배경음은 설정 폴더에서 바꿀 수 있습니다." buttons {"닫기", "설정 폴더 열기"} default button 2 with title "자동 쇼츠"
	if button returned of result is "설정 폴더 열기" then do shell script "open ~/AutoShorts"
end run

on open droppedItems
	set args to ""
	repeat with f in droppedItems
		set args to args & " " & quoted form of POSIX path of f
	end repeat
	display notification "영상 " & (count of droppedItems) & "개 편집을 시작합니다. 몇 분 걸릴 수 있어요." with title "자동 쇼츠"
	try
		set out to do shell script "export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin; export LANG=ko_KR.UTF-8; export PYTHONIOENCODING=utf-8; python3 ~/AutoShorts/autoshorts.py" & args & " 2>&1"
		set finalPath to last paragraph of out
		display notification "완성됐습니다!" with title "자동 쇼츠" sound name "Glass"
		do shell script "open -R " & quoted form of finalPath
	on error errMsg
		display dialog "편집 중 문제가 생겼습니다." & return & return & errMsg buttons {"확인"} default button 1 with title "자동 쇼츠" with icon caution
	end try
end open
