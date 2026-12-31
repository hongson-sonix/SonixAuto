# Folder picker (Windows Explorer style). Input: env SX_TITLE, SX_DIR. Output: chosen path (UTF-8), empty when cancelled.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[ComImport, Guid("DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7")] class SxOpenDialog {}
[ComImport, Guid("43826d1e-e718-42ee-bc55-a1e261c37bfe"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface SxItem {
  void BindToHandler(IntPtr a, ref Guid b, ref Guid c, out IntPtr d);
  void GetParent(out SxItem a);
  void GetDisplayName(uint kind, [MarshalAs(UnmanagedType.LPWStr)] out string name);
}
[ComImport, Guid("42f85136-db7e-439c-85f1-e4075d135fc8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface SxDialog {
  [PreserveSig] int Show(IntPtr owner);
  void SetFileTypes(uint n, IntPtr a);
  void SetFileTypeIndex(uint i);
  void GetFileTypeIndex(out uint i);
  void Advise(IntPtr a, out uint b);
  void Unadvise(uint a);
  void SetOptions(uint o);
  void GetOptions(out uint o);
  void SetDefaultFolder(SxItem i);
  void SetFolder(SxItem i);
  void GetFolder(out SxItem i);
  void GetCurrentSelection(out SxItem i);
  void SetFileName([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetFileName(out IntPtr s);
  void SetTitle([MarshalAs(UnmanagedType.LPWStr)] string s);
  void SetOkButtonLabel([MarshalAs(UnmanagedType.LPWStr)] string s);
  void SetFileNameLabel([MarshalAs(UnmanagedType.LPWStr)] string s);
  void GetResult(out SxItem i);
}
public static class SxPick {
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string p, IntPtr b, ref Guid g, out SxItem i);
  public static string Pick(IntPtr owner, string title, string dir) {
    SxDialog d = (SxDialog)new SxOpenDialog();
    uint o; d.GetOptions(out o); d.SetOptions(o | 0x20u | 0x40u);
    if (!String.IsNullOrEmpty(title)) d.SetTitle(title);
    if (!String.IsNullOrEmpty(dir)) {
      try { Guid g = typeof(SxItem).GUID; SxItem f; SHCreateItemFromParsingName(dir, IntPtr.Zero, ref g, out f); d.SetFolder(f); } catch (Exception) {}
    }
    int hr = d.Show(owner);
    if (hr == unchecked((int)0x800704C7)) return "";
    if (hr != 0) Marshal.ThrowExceptionForHR(hr);
    SxItem r; d.GetResult(out r);
    string s; r.GetDisplayName(0x80058000u, out s); return s;
  }
}
'@
$f = New-Object System.Windows.Forms.Form
$f.TopMost = $true; $f.ShowInTaskbar = $false; $f.Opacity = 0; $f.Width = 1; $f.Height = 1; $f.StartPosition = 'CenterScreen'
$f.Show(); $f.Activate()
[Console]::Out.Write([SxPick]::Pick($f.Handle, $env:SX_TITLE, $env:SX_DIR))
$f.Close()
