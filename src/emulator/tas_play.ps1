# Bring Eden to the front and press Ctrl+F6 (reload TAS script) then Ctrl+F5 (play).
# Eden only re-reads script0-1.txt at the end of a run or on reset, so reset first.
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class TasKeys {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, IntPtr p);
  [DllImport("user32.dll")] public static extern bool AttachThreadInput(uint a, uint b, bool f);
  [DllImport("kernel32.dll")] public static extern uint GetCurrentThreadId();
  [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
}
"@
$p = Get-Process eden -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $p) { "no eden window"; exit 1 }
$h = $p.MainWindowHandle
$fg = [TasKeys]::GetForegroundWindow()
$t1 = [TasKeys]::GetWindowThreadProcessId($fg, [IntPtr]::Zero)
$t2 = [TasKeys]::GetCurrentThreadId()
[TasKeys]::AttachThreadInput($t2, $t1, $true) | Out-Null
[TasKeys]::ShowWindow($h, 5) | Out-Null
[TasKeys]::SetForegroundWindow($h) | Out-Null
[TasKeys]::AttachThreadInput($t2, $t1, $false) | Out-Null
Start-Sleep -Milliseconds 150
if ([TasKeys]::GetForegroundWindow() -ne $h) { "eden not in front"; exit 2 }
function Press($vk) {
  [TasKeys]::keybd_event(0x11, 0, 0, [UIntPtr]::Zero)      # ctrl down
  [TasKeys]::keybd_event($vk, 0, 0, [UIntPtr]::Zero)
  Start-Sleep -Milliseconds 40
  [TasKeys]::keybd_event($vk, 0, 2, [UIntPtr]::Zero)
  [TasKeys]::keybd_event(0x11, 0, 2, [UIntPtr]::Zero)      # ctrl up
}
Press 0x75   # F6: reset / reload
Start-Sleep -Milliseconds 300
Press 0x74   # F5: play
"played"
