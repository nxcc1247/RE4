param([UInt64]$NcaOffset = 0x1850000, [int]$Count = 80, [string]$OutFile = 'D:\RE4\work\codex\crm-p3-r3\animation-assets\anim-r3-romfs-header.bin')
$ErrorActionPreference = 'Stop'
# Read-only bounded decryption from the user's original NSP. Key material stays in memory.
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Security.Cryptography;
public static class AnimR3Ctr {
 public static byte[] Read(byte[] key, string path, ulong ncaOff, int length) {
  ulong begin=ncaOff&~15UL; int delta=(int)(ncaOff-begin); int total=(length+delta+15)&~15;
  byte[] data=new byte[total], result=new byte[length];
  using(var f=File.OpenRead(path)){f.Position=(long)(0xb90+begin); int got=0,n; while(got<total&&(n=f.Read(data,got,total-got))>0)got+=n; if(got!=total)throw new Exception("Short NSP read");}
  using(var aes=Aes.Create()) { aes.Mode=CipherMode.ECB;aes.Padding=PaddingMode.None;aes.Key=key;
   using(var enc=aes.CreateEncryptor()){byte[] ctr=new byte[16],stream=new byte[16];ctr[3]=2;
    for(int p=0;p<total;p+=16){ulong block=(begin+(ulong)p)>>4;for(int i=0;i<8;i++)ctr[15-i]=(byte)(block>>(i*8));enc.TransformBlock(ctr,0,16,stream,0);for(int j=0;j<16;j++)data[p+j]^=stream[j];}
   }
  }
  Array.Copy(data,delta,result,0,length);return result;
 }
}
'@
$line = Get-Content -LiteralPath 'D:\REA\Tools\switch\prod.keys' | Where-Object { $_ -match '^titlekek_06\s*=' }
if (@($line).Count -ne 1) { throw 'Expected existing title key-encryption key was not found.' }
$hex = ($line -split '=',2)[1].Trim()
$kek = [byte[]]::new(16)
for($i=0;$i -lt 16;$i++) { $kek[$i]=[Convert]::ToByte($hex.Substring($i*2,2),16) }
$ticket = [IO.File]::ReadAllBytes('D:\RE4\work\codex\crm-p3-r3\animation-assets\anim-r3-base.tik')
$aes=[Security.Cryptography.Aes]::Create();$aes.Mode='ECB';$aes.Padding='None';$aes.Key=$kek
$dec=$aes.CreateDecryptor();$key=$dec.TransformFinalBlock($ticket,0x180,16);$dec.Dispose();$aes.Dispose()
try { $data=[AnimR3Ctr]::Read($key,'D:\RE4\game\base_v0.nsp',$NcaOffset,$Count);[IO.File]::WriteAllBytes($OutFile,$data) }
finally { [Array]::Clear($key,0,$key.Length);[Array]::Clear($kek,0,$kek.Length) }
Write-Output ('Read {0} bytes at NCA offset {1:X}' -f $Count,$NcaOffset)
