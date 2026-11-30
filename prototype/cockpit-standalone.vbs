' cockpit-standalone.vbs -- permanent standalone 3D cockpit window.
' Opens Chrome --app (no address bar) with an ISOLATED profile, so this window
' is independent of the daily Chrome: closing daily Chrome does not kill it,
' and vice versa. The page polls /api/session-stream/auto every 1.5s and grows
' nodes as the WorkBuddy conversation advances -- no per-turn re-open needed.
' Keep ASCII only - non-ASCII text corrupts VBS on GBK systems.
Option Explicit
Dim ws, chrome, url, args
Set ws = CreateObject("WScript.Shell")
chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
url = "http://127.0.0.1:8770/?stream=auto&tail=6&tools=2&standalone=1"
args = "--app=" & Chr(34) & url & Chr(34) & _
       " --user-data-dir=" & Chr(34) & "C:\Users\smith\.workbuddy\cockpit-standalone-profile" & Chr(34) & _
       " --window-position=2480,80 --window-size=1320,1400" & _
       " --no-first-run --no-default-browser-check --disable-features=Translate"
ws.Run Chr(34) & chrome & Chr(34) & " " & args, 1, False
Set ws = Nothing
