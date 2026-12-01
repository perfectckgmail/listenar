; ---------------------------------------------------------------------------
; Listenar installer hooks for the Windows NSIS setup.
;
; Tauri includes this file into the generated installer.nsi right after the
; stock NSIS includes, so LogicLib (${If} / ${ElseIf} / ${EndIf}) and the
; NSIS plugins that ship with NSIS (NSISdl) are available here already.
;
; The installer runs with administrator rights because
; bundle.windows.nsis.installMode is "perMachine". That is what lets the
; Visual C++ runtime be installed without the user ever seeing a prompt.
;
; The strings below are ASCII on purpose. The generated script is written as
; UTF-8 with a BOM, but plain NSIS strings are rendered with the build
; machine's code page, and an English message can never be mangled. The
; installer's own user interface language comes from
; bundle.windows.nsis.languages (Simplified Chinese first).
; ---------------------------------------------------------------------------

; Microsoft's permanent link for the 64-bit Visual C++ 2015-2022
; redistributable. It always points at the newest servicing release.
!define LISTENAR_VC_REDIST_URL "https://aka.ms/vs/17/release/vc_redist.x64.exe"

; Windows 10 1507 is build 10240. WebView2 - and therefore the app - needs
; Windows 10 or newer.
!define LISTENAR_MIN_WINDOWS_BUILD 10240

Var ListenarVcRuntimePresent
Var ListenarVcRedistExitCode

; Look for the "Microsoft Visual C++ 2015-2022 Redistributable (x64)".
; A missing runtime is not fatal - the frozen Python sidecar carries its own
; copies of the C runtime DLLs - but several native wheels resolve those DLLs
; from the system directory, so we install the runtime when we can.
!macro ListenarDetectVcRuntime
  StrCpy $ListenarVcRuntimePresent 0

  ClearErrors
  StrCpy $0 0
  ReadRegDWORD $0 HKLM "SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" "Installed"
  ${If} $0 == 1
    StrCpy $ListenarVcRuntimePresent 1
  ${EndIf}

  ClearErrors
  StrCpy $0 0
  ReadRegDWORD $0 HKLM "SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" "Installed"
  ${If} $0 == 1
    StrCpy $ListenarVcRuntimePresent 1
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREINSTALL
  ; --- Windows version ------------------------------------------------------
  ; The build number tells us the Windows version without pulling in another
  ; NSIS include file. An unreadable value is not treated as "too old" -
  ; refusing to install on a machine we merely cannot read would be worse.
  ClearErrors
  StrCpy $0 ""
  ReadRegStr $0 HKLM "SOFTWARE\Microsoft\Windows NT\CurrentVersion" "CurrentBuildNumber"
  ${If} $0 != ""
    IntOp $1 $0 - ${LISTENAR_MIN_WINDOWS_BUILD}
    IntFmt $2 "%d" $1
    ; IntFmt renders a negative number with a leading minus sign, so a
    ; prefix match on "-" means the machine is older than Windows 10.
    StrCmp $2 "-*" ListenarOldWindows
  ${EndIf}
  Goto ListenarWindowsChecked

  ListenarOldWindows:
    MessageBox MB_OK|MB_ICONSTOP "Listenar needs Windows 10 (build 10240) or newer. This computer reports an older version, so the installer cannot continue."
    Quit

  ListenarWindowsChecked:

  ; --- Visual C++ runtime --------------------------------------------------
  !insertmacro ListenarDetectVcRuntime
  ${If} $ListenarVcRuntimePresent == 1
    DetailPrint "Visual C++ runtime: already installed."
  ${Else}
    DetailPrint "Visual C++ runtime: not found, installing it now (no user interaction needed)."
    Delete "$TEMP\vc_redist.x64.exe"
    NSISdl::download "${LISTENAR_VC_REDIST_URL}" "$TEMP\vc_redist.x64.exe"
    Pop $0
    ${If} $0 == "success"
      ExecWait '"$TEMP\vc_redist.x64.exe" /install /quiet /norestart' $ListenarVcRedistExitCode
      ${If} $ListenarVcRedistExitCode == 0
        DetailPrint "Visual C++ runtime: installed."
      ${ElseIf} $ListenarVcRedistExitCode == 1638
        ; 1638: another (newer) version is already installed
        DetailPrint "Visual C++ runtime: a newer version is already installed."
      ${ElseIf} $ListenarVcRedistExitCode == 3010
        ; 3010: installed, a restart is recommended
        DetailPrint "Visual C++ runtime: installed, restart Windows later to finish."
      ${ElseIf} $ListenarVcRedistExitCode == 5100
        ; 5100: a newer version is already installed
        DetailPrint "Visual C++ runtime: a newer version is already installed."
      ${Else}
        DetailPrint "Visual C++ runtime: could not be installed (code $ListenarVcRedistExitCode). Listenar ships its own copy, so it still works."
      ${EndIf}
      Delete "$TEMP\vc_redist.x64.exe"
    ${Else}
      DetailPrint "Visual C++ runtime: could not be downloaded. Listenar ships its own copy, so it still works."
    ${EndIf}
  ${EndIf}
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ; Everything is in place now. Say so in the details pane so the user can
  ; tell that the installer did its job and that no further step is needed.
  DetailPrint "Environment is ready. Voice models are downloaded on first use."
!macroend
