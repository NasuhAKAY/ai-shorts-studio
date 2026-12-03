import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import asyncio
import subprocess
from pathlib import Path
import edge_tts
import librosa
from faster_whisper import WhisperModel

COMFY_OUTPUT_DIR = Path(r"C:\ShortsFabrikasi\ComfyUI\output")
CIKTI_DIR = Path("cikti")
CIKTI_DIR.mkdir(exist_ok=True)
ARKA_PLAN_MUZIK = "ney_ambiyans.mp3"

DIS_SES_METNI = (
    "Abdest, sadece suyla temizlenmek değil, hem bedeni hem de kalbi huzura hazırlayan eşsiz bir ibadettir. "
    "Gelin şimdi adım adım en doğru şekilde abdest almayı öğrenelim. Önce kalbimizle niyet edip besmele çekerek "
    "ellerimizi bileklere kadar parmak aralarıyla birlikte üç kez güzelce yıkıyoruz. Ardından sağ avucumuzla "
    "ağzımıza üç kez su alıp çalkalıyor, burnumuza da üç kez su çekip sol elimizle temizliyoruz. Sonra alnımızdan "
    "çene altına ve kulak yumuşaklarına kadar yüzümüzün her yerini üç kez yıkıyoruz. Sıra kollarımıza geldiğinde "
    "önce sağ, sonra sol kolumuzu dirseklerimizle beraber üçer kez yıkıyoruz. Islak ellerimizle başımızın tamamını "
    "mesh edip serçe parmaklarımızla kulak içlerini, başparmaklarımızla kulak arkalarını temizliyoruz. "
    "Ellerimizin dışıyla boynumuzu da mesh ettikten sonra, önce sağ, ardından sol ayağımızı parmak araları ve "
    "topuklarla birlikte üçer kez yıkayarak abdestimizi tamamlıyoruz. Rabbim tüm ibadetlerimizi kabul eylesin."
)


def video_suresi_al(video_yolu):
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(video_yolu),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    return float(res.stdout.strip())


def format_zaman_ass(saniye):
    saat = int(saniye // 3600)
    dakika = int((saniye % 3600) // 60)
    sn = int(saniye % 60)
    cs = int((saniye - int(saniye)) * 100)
    return f"{saat}:{dakika:02d}:{sn:02d}.{cs:02d}"


def ass_karaoke_olustur(segment_listesi, ass_yolu, max_ses_suresi):
    baslik_blok = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 1

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,64,&H00FFFFFF,&H0000D7FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,260,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    kelimeler = []
    for seg in segment_listesi:
        for k in (seg.words or []):
            if k.start < max_ses_suresi - 0.05 and k.word.strip():
                kelimeler.append(k)

    satirlar = [baslik_blok]
    for i in range(0, len(kelimeler), 3):
        grup = kelimeler[i : i + 3]
        for aktif_idx, aktif_kelime in enumerate(grup):
            bas = format_zaman_ass(aktif_kelime.start)
            bit = format_zaman_ass(min(aktif_kelime.end, max_ses_suresi))
            parcalar = []
            for idx, k in enumerate(grup):
                kelime_str = k.word.strip().upper()
                if idx == aktif_idx:
                    parcalar.append(r"{\c&H0000D7FF&\fscx110\fscy110}" + kelime_str + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    parcalar.append(kelime_str)
            satirlar.append(f"Dialogue: 0,{bas},{bit},Default,,0,0,0,,{' '.join(parcalar)}\n")

    with open(ass_yolu, "w", encoding="utf-8") as f:
        f.writelines(satirlar)


async def ses_uret(metin, cikti_mp3):
    comm = edge_tts.Communicate(metin, "tr-TR-AhmetNeural", rate="-5%")
    await comm.save(cikti_mp3)


def main():
    # 1. ComfyUI output klasorundeki en son 10 sahne videosunu zamana gore bul ve sirala
    tum_mp4 = sorted(COMFY_OUTPUT_DIR.glob("shorts_sahne*.mp4"), key=os.path.getmtime)
    if len(tum_mp4) < 10:
        raise RuntimeError(f"Klasörde {len(tum_mp4)} adet sahne videosu bulundu (10 bekleniyordu).")
    son_10 = tum_mp4[-10:]
    print("Birleştirilecek 10 sahne bulundu:")
    for idx, p in enumerate(son_10, 1):
        print(f"  Sahne {idx}: {p.name}")

    # 2. Ses ve Altyazi uret
    gecici_mp3 = CIKTI_DIR / "kurtarma_gecici.mp3"
    ses_wav = CIKTI_DIR / "kurtarma_ses.wav"
    ass_yolu = CIKTI_DIR / "kurtarma_altyazi.ass"

    print("\n1/3 Dış ses üretiliyor...")
    asyncio.run(ses_uret(DIS_SES_METNI, str(gecici_mp3)))
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(gecici_mp3), "-ar", "44100", "-ac", "1", str(ses_wav)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True
    )
    gecici_mp3.unlink(missing_ok=True)
    ses_suresi = librosa.get_duration(path=str(ses_wav))
    print(f"Ses süresi: {ses_suresi:.2f} sn")

    print("2/3 Altyazı çıkarılıyor (Whisper Medium)...")
    ses_dizisi, _ = librosa.load(str(ses_wav), sr=16000, mono=True)
    model = WhisperModel("medium", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(
        ses_dizisi, language="tr", word_timestamps=True,
        condition_on_previous_text=False, no_speech_threshold=0.6
    )
    ass_karaoke_olustur(list(segments), ass_yolu, ses_suresi)
    del model

    # 3. FFmpeg ile 10 sahneyi birlestir + 30fps akici harmanlama + altyazi
    print("3/3 FFmpeg ile 10 sahne birleştiriliyor...")
    n = len(son_10)
    girdiler = []
    gercek_sureler = []
    for v in son_10:
        girdiler.extend(["-i", str(v)])
        gercek_sureler.append(video_suresi_al(v))

    filtre_parcalari = []
    for i in range(n):
        filtre_parcalari.append(
            f"[{i}:v]scale=1080:1920:flags=lanczos,minterpolate=fps=30:mi_mode=blend,format=yuv420p[v{i}];"
        )

    gecis_suresi = 0.5
    onceki = "[v0]"
    birikimli_sure = gercek_sureler[0]
    for i in range(1, n):
        offset = max(0.1, birikimli_sure - gecis_suresi)
        cikis = f"[vx{i}]" if i < n - 1 else "[vmerged]"
        filtre_parcalari.append(
            f"{onceki}[v{i}]xfade=transition=fade:duration={gecis_suresi}:offset={offset:.2f}{cikis};"
        )
        onceki = cikis
        birikimli_sure = offset + gercek_sureler[i]

    hedef_sure = ses_suresi + 0.35
    hiz_carpani = max(1.0, hedef_sure / max(birikimli_sure, 1.0))
    ass_ffmpeg = str(ass_yolu).replace("\\", "/")
    filtre_parcalari.append(f"[vmerged]setpts={hiz_carpani:.4f}*PTS,ass='{ass_ffmpeg}'[vfinal]")
    filter_complex = "".join(filtre_parcalari)

    final_dosya = CIKTI_DIR / "adim_adim_dogru_abdest_final.mp4"
    if os.path.exists(ARKA_PLAN_MUZIK):
        filter_complex += f";[{n+1}:a]volume=0.12[bg];[{n}:a][bg]amix=inputs=2:duration=first[afinal]"
        komut = (
            ["ffmpeg", "-y", "-threads", "0"] + girdiler
            + ["-i", str(ses_wav), "-stream_loop", "-1", "-i", ARKA_PLAN_MUZIK]
            + ["-filter_complex", filter_complex, "-map", "[vfinal]", "-map", "[afinal]",
               "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", "-shortest", str(final_dosya)]
        )
    else:
        komut = (
            ["ffmpeg", "-y", "-threads", "0"] + girdiler
            + ["-i", str(ses_wav)]
            + ["-filter_complex", filter_complex, "-map", "[vfinal]", "-map", f"{n}:a",
               "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p", "-shortest", str(final_dosya)]
        )

    subprocess.run(komut, check=True)
    ses_wav.unlink(missing_ok=True)
    ass_yolu.unlink(missing_ok=True)
    print(f"\nTAMAMLANDI! Final videon hazır: {final_dosya.resolve()}")


if __name__ == "__main__":
    main()