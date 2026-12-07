; Inno Setup 6 script — 공장 생산라인 결함 감지 에이전트 설치 파일
; installer\build.ps1 이 installer\build\app 을 만든 뒤 이 파일을 컴파일한다.
; 관리자 권한 없이 사용자 폴더(%LOCALAPPDATA%\Programs)에 설치 — 검사 대장·보고서(outputs\)를 프로그램 폴더에 쓰기 때문.

#define AppName "공장 생산라인 결함 감지"
#define AppNameEn "Factory Defect Detection"
#define AppVersion "1.0.0"
#define Pyw "{app}\python\pythonw.exe"

[Setup]
AppId={{8106F5AB-929A-4092-AA76-F4C545C10595}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=rlseok
AppPublisherURL=https://github.com/rlseok/factory-defect-detection
DefaultDirName={localappdata}\Programs\FactoryDefectDetection
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=output
OutputBaseFilename=FactoryDefectDetection-Setup
SetupIconFile=..\assets\demo_dashboard.ico
UninstallDisplayIcon={app}\assets\demo_dashboard.ico
UninstallDisplayName={#AppName} ({#AppNameEn})
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0

[Languages]
#if FileExists(AddBackslash(CompilerPath) + "Languages\Korean.isl")
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
#endif
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "build\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Dirs]
Name: "{app}\outputs"

[Icons]
Name: "{group}\결함 감지 - 대시보드"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" dash"; WorkingDir: "{app}"; IconFilename: "{app}\assets\demo_dashboard.ico"
Name: "{group}\결함 감지 - 채팅"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" chat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\demo_chat.ico"
Name: "{group}\결함 감지 - 실시간 검사"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" live"; WorkingDir: "{app}"; IconFilename: "{app}\assets\demo_dashboard.ico"
Name: "{group}\초기 설정 다시 열기"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" setup"; WorkingDir: "{app}"
Name: "{group}\검사 서버 끄기"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" stop"; WorkingDir: "{app}"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\결함 감지 - 대시보드"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" dash"; WorkingDir: "{app}"; IconFilename: "{app}\assets\demo_dashboard.ico"; Tasks: desktopicon
Name: "{autodesktop}\결함 감지 - 채팅"; Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" chat"; WorkingDir: "{app}"; IconFilename: "{app}\assets\demo_chat.ico"; Tasks: desktopicon

[Run]
; 설치가 끝나면 초기 설정 화면(브라우저)을 연다
Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" setup"; WorkingDir: "{app}"; Description: "초기 설정 시작 (PyTorch · 언어 모델 내려받기)"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{#Pyw}"; Parameters: """{app}\launcher.py"" stop"; WorkingDir: "{app}"; RunOnceId: "StopServers"; Flags: runhidden waituntilterminated

[UninstallDelete]
; 첫 실행 때 내려받은 라이브러리(site-packages)와 캐시. 검사 대장·보고서(outputs)는 남긴다.
; Ollama 와 Qwen 모델은 다른 프로그램도 쓸 수 있어 지우지 않는다 (Windows 설정 > 앱에서 따로 제거).
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\first_run\__pycache__"
Type: filesandordirs; Name: "{app}\agent\__pycache__"
Type: filesandordirs; Name: "{app}\live\__pycache__"
Type: filesandordirs; Name: "{app}\__pycache__"
