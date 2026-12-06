# 강의여백 데스크톱 터미널

에이전트에서 오른쪽 위 **작업 패널 → 터미널**을 선택하면 로컬 Windows PowerShell이 열립니다. 시작 폴더는 사용자 프로필 아래의 `Apps\lecture-notes`입니다. 패널을 접었다 열면 실행 중인 세션을 이어갑니다. 앱을 닫으면 세션이 끝나고 저장한 파일은 디스크에 남습니다. 셸에서 `exit`를 입력한 뒤 **새 세션**을 선택할 수 있습니다.

## Windows 빌드

기존 설치의 WebView2 DLL 3개와 라이선스 파일이 있는 폴더를 지정합니다. 프로젝트 루트에서 다음 명령을 실행합니다.

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\desktop-windows\requirements-terminal.txt
.\desktop-windows\build.ps1 -WebViewRuntime "$HOME\Apps\webview-runtime" -OutputDirectory "$HOME\Apps\roost-desktop"
```

배포 폴더의 LectureMargin.exe, DLL, terminal 폴더 및 terminal_host.py를 함께 유지합니다. 앱 제어가 적용되는 장치에서는 해당 정책에서 허용하는 서명이나 배포 승인이 필요합니다.

터미널 화면은 xterm.js 5.5.0과 addon-fit 0.10.0을 사용합니다. 실제 터미널은 전용 WebView2와 앱 자식 프로세스의 표준 입출력을 통해 연결됩니다. 웹 브라우저로 강의여백에 접속하면 기존 임시 Bash를 사용합니다.
