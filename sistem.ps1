$ErrorActionPreference = "Continue"
$ts = Get-Date -Format "yyyy-MM-dd_HH-mm"
$logFile = "C:\ShortsFabrikasi\otomasyon\sistem_kontrol_log_$ts.txt"

function Yaz($metin) {
    Write-Host $metin
    Add-Content -Path $logFile -Value $metin -Encoding UTF8
}

Yaz "============================================================================"
Yaz " SHORTS FABRIKASI - DONANIM, GUC, BELLEK VE COKME ANALIZ RAPORU"
Yaz " Tarih / Saat: $ts"
Yaz "============================================================================"
Yaz ""

# 1. Yonetici kontrolu
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
    Yaz "[OK] Yonetici yetkisi dogrulandi."
} else {
    Yaz "[UYARI] Yonetici yetkisi yok! GPU guc limiti ve Pagefile ayarlari icin .bat dosyasina SAG TIKLAYIP 'Yonetici olarak calistir' secin."
}
Yaz ""

# 2. Windows Olay Gunlukleri (Kernel-Power 41, BugCheck 1001, WHEA 18/19, nvlddmkm 4101)
Yaz "--- [1] SON KRITIK SISTEM VE DONANIM OLAYLARI ---"
try {
    $events = Get-WinEvent -FilterHashtable @{LogName='System'; Id=41,1001,4101,18,19} -MaxEvents 5 -ErrorAction Stop
    foreach ($ev in $events) {
        Yaz "Zaman: $($ev.TimeCreated) | ID: $($ev.Id) | Kaynak: $($ev.ProviderName)"
        Yaz "Mesaj: $($ev.Message)"
        Yaz "----------------------------------------"
    }
} catch {
    Yaz "Belirtilen ID'lerde yeni kritik olay bulunamadi veya erisim kisitli."
}
Yaz ""

# 3. Minidump (Mavi Ekran) Kontrolu
Yaz "--- [2] MINIDUMP (BSOD) KONTROLU ---"
$dumps = Get-ChildItem "C:\Windows\Minidump\*.dmp" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending
if ($dumps) {
    foreach ($d in $dumps) { Yaz "$($d.LastWriteTime) - $($d.FullName)" }
} else {
    Yaz "Minidump dosyasi yok (Kapanma BSOD degil, ani guc kesintisi veya kilitlenme kaynakli)."
}
Yaz ""

# 4. RTX 5080 Durum ve %85 Guc Limiti Korumasi
Yaz "--- [3] NVIDIA RTX 5080 DURUM VE GUC LIMITI ---"
try {
    $smi = nvidia-smi --query-gpu=name,temperature.gpu,power.draw,power.limit,power.default_limit,memory.used,memory.total --format=csv
    Yaz ($smi -join "`n")

    $defWattRaw = nvidia-smi --query-gpu=power.default_limit --format=csv,noheader,nounits
    $defWatt = [int][double]($defWattRaw.Trim())
    $safeWatt = [int]($defWatt * 0.85)
    Yaz "Varsayilan Limit: ${defWatt}W -> Hedef %85 Guvenli Limit: ${safeWatt}W"

    if ($isAdmin) {
        $plOut = nvidia-smi -pl $safeWatt 2>&1
        Yaz "nvidia-smi -pl sonucu: $plOut"
    }
} catch {
    Yaz "nvidia-smi calistirilamadi: $_"
}
Yaz ""

# 5. RAM ve Sanal Bellek (Pagefile) Kontrolu & 32GB-64GB Sabitleme
Yaz "--- [4] RAM VE SANAL BELLEK (PAGEFILE) ---"
$os = Get-CimInstance Win32_OperatingSystem
$totRam = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
$freeRam = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
Yaz "Toplam Fiziksel RAM: ${totRam} GB | Bos RAM: ${freeRam} GB"

if ($isAdmin) {
    try {
        $cs = Get-CimInstance Win32_ComputerSystem
        if ($cs.AutomaticManagedPagefile) {
            Set-CimInstance -InputObject $cs -Property @{AutomaticManagedPagefile=$false}
        }
        $pf = Get-CimInstance Win32_PageFileSetting -Filter "Name='C:\\pagefile.sys'"
        if ($pf) {
            Set-CimInstance -InputObject $pf -Property @{InitialSize=32768; MaximumSize=65536}
        } else {
            New-CimInstance -ClassName Win32_PageFileSetting -Property @{Name='C:\pagefile.sys'; InitialSize=32768; MaximumSize=65536} | Out-Null
        }
        Yaz "[OK] C:\pagefile.sys 32768 MB - 65536 MB olarak ayarlandi (Yeniden baslatmada aktif olur)."
    } catch {
        Yaz "Pagefile guncelleme uyarisi: $_"
    }
}
Yaz ""

# 6. Yarim Kalan Sahne Dosyalarini Listele ve Gecici Klasorleri Temizle
Yaz "--- [5] KURTARILABILIR SAHNELER VE GECICI TEMIZLIK ---"
$sahneler = Get-ChildItem "C:\ShortsFabrikasi\ComfyUI\output\shorts_sahne*.mp4" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending
if ($sahneler) {
    Yaz "ComfyUI output icindeki sahneler:"
    foreach ($s in $sahneler) { Yaz "  $($s.LastWriteTime) | $($s.Name) ($([math]::Round($s.Length/1MB,2)) MB)" }
} else {
    Yaz "ComfyUI output icinde bekleyen shorts_sahne dosyasi yok."
}

$geciciler = Get-ChildItem "C:\ShortsFabrikasi\otomasyon\cikti\gecici_is_*" -Directory -ErrorAction SilentlyContinue
foreach ($g in $geciciler) {
    Remove-Item -Path $g.FullName -Recurse -Force -ErrorAction SilentlyContinue
    Yaz "[TEMIZLENDI] Yarim kalan klasor silindi: $($g.FullName)"
}
Yaz ""

# 7. Disk Bos Alan Kontrolu
Yaz "--- [6] C: SURUCUSU BOS ALAN ---"
$drv = Get-PSDrive C
Yaz "Kullanilan: $([math]::Round($drv.Used/1GB,2)) GB | Bos Alan: $([math]::Round($drv.Free/1GB,2)) GB"
Yaz ""
Yaz "============================================================================"
Yaz " KONTROL TAMAMLANDI."
Yaz "============================================================================"

Start-Process notepad.exe $logFile