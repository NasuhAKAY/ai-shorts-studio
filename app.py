import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import gc
import re
import json
import time
import random
import shutil
import asyncio
import requests
import subprocess
from pathlib import Path
from datetime import datetime

import edge_tts
import librosa
import torch
import streamlit as st
import streamlit.components.v1 as components
from faster_whisper import WhisperModel

# --- SAYFA AYARLARI ---
st.set_page_config(
    page_title="Işık ve Hakikat — Çocuk Animasyon & Kısa Film Stüdyosu",
    page_icon="🌙",
    layout="wide",
)

# --- SABİTLER ---
OLLAMA_MODEL = "qwen2.5-coder:14b"
OLLAMA_URL = "http://localhost:11434/api/generate"
COMFY_URL = "http://127.0.0.1:8188"
COMFY_OUTPUT_DIR = r"C:\ShortsFabrikasi\ComfyUI\output"
ARKA_PLAN_MUZIK = "ney_ambiyans.mp3"
CIKTI_KLASORU = Path("cikti")
CIKTI_KLASORU.mkdir(exist_ok=True)
GECMIS_DOSYASI = CIKTI_KLASORU / "gecmis_isler.json"

MIN_VIDEO_SURESI = 60.0   # Minimum 1 dakika
MAX_VIDEO_SURESI = 180.0  # Maksimum 3 dakika

# --- IŞIK VE HAKİKAT EVRENİ: SABİT KARAKTER DNA KARTLARI ---
VARSAYILAN_KARAKTERLER = {
    "CHAR_1": (
        "7-year-old Turkish boy named Omer, short neat wavy dark brown hair, big bright warm hazel eyes, "
        "friendly freckled nose, wearing a sky-blue cotton knit sweater over a white collared shirt, "
        "beige chino pants, and brown leather shoes, Pixar 3D animated character design, expressive joyful face, soft subsurface scattering"
    ),
    "CHAR_2": (
        "Kind-hearted 68-year-old Turkish grandfather named Mustafa Dede with a neatly trimmed snowy white beard, "
        "gentle crinkles around warm brown eyes, wearing a traditional cream linen shirt, an olive-green wool cardigan vest, "
        "dark grey trousers, and holding wooden amber prayer beads, Pixar 3D animated character design, warm wise expression"
    ),
    "CHAR_3": (
        "Small chubby fluffy cream-and-cinnamon tabby kitten named Pamuk with oversized curious emerald-green eyes, "
        "pink nose, white paws, and a tiny woven teal collar with a small brass bell, Pixar 3D animated animal character, soft detailed fur"
    ),
}

VARSAYILAN_MEKAN_DNA = (
    "Sunlit traditional Ottoman stone courtyard with warm honey-colored limestone arches, "
    "carved marble fountain, blooming red geranium pots, and golden morning sunlight beams"
)

# --- ÇOKLU SESLENDİRME PROFİLLERİ ---
SES_ROLLERI = {
    "anlatici": {"ses": "tr-TR-EmelNeural", "pitch": "-2Hz", "rate_fark": -4},
    "cocuk": {"ses": "tr-TR-EmelNeural", "pitch": "+24Hz", "rate_fark": 4},
    "yasli": {"ses": "tr-TR-AhmetNeural", "pitch": "-12Hz", "rate_fark": -8},
    "erkek": {"ses": "tr-TR-AhmetNeural", "pitch": "+0Hz", "rate_fark": 0},
    "kadin": {"ses": "tr-TR-EmelNeural", "pitch": "+2Hz", "rate_fark": 0},
}

# --- GÖRSEL STİL MOTORU ---
GORSEL_STILLERI = {
    "Pixar 3D Çocuk Animasyonu (Sıcak & Neşeli)": {
        "kalkan_varsayilan": False,
        "wan_shift": 6.5,
        "dna": (
            "Pixar and Disney 3D animated feature film style, expressive emotive eyes, "
            "soft subsurface scattering skin and fur texture, warm golden cinematic rim lighting, "
            "shallow depth of field, 35mm virtual cinema lens, vibrant child-friendly warm color palette, "
            "consistent character design, high detail 3D CGI render, vertical 9:16, 8k"
        ),
        "motion_dna": (
            "Expressive Pixar character animation, natural eye blinking and lively facial reaction, "
            "smooth cinematic camera push-in, gentle hair and cloth physics, fluid 3D motion, no morphing"
        ),
        "negatif": (
            "scary, dark horror, gloomy, photorealistic live action, uncanny valley, deformed hands, "
            "extra fingers, fused fingers, cross-eyed, melting face, morphing, distorted anatomy, watermark, text, blurry, low quality"
        ),
        "wan_negatif": (
            "deformed hands, extra fingers, melting face, morphing, static frozen pose, jerky motion, "
            "distorted geometry, scary face, blurry, watermark, text, ugly, flickering"
        ),
    },
    "Ghibli / Sulu Boya Masal Dünyası": {
        "kalkan_varsayilan": False,
        "wan_shift": 6.2,
        "dna": (
            "Studio Ghibli and Makoto Shinkai inspired theatrical anime film style, "
            "hand-painted warm watercolor background, expressive cel-shaded character art, "
            "dappled sunlight through leaves, peaceful whimsical atmosphere, vertical 9:16, 8k"
        ),
        "motion_dna": (
            "Fluid hand-drawn anime movement, gentle breeze blowing hair and clothes, sparkling expressive eyes, "
            "smooth cinematic camera pan, warm sunlight shimmer, no morphing"
        ),
        "negatif": (
            "3d CGI, photorealistic, dark horror, deformed hands, extra fingers, messy lineart, "
            "morphing, distorted face, watermark, text, blurry, ugly"
        ),
        "wan_negatif": (
            "3d CGI, photorealistic, deformed hands, extra fingers, morphing, melting, jerky choppy animation, "
            "blurry, watermark, text, flickering"
        ),
    },
    "Stanley Kubrick Yönetmenlik (İnsansız Mekân Belgesel)": {
        "kalkan_varsayilan": True,
        "wan_shift": 5.0,
        "dna": (
            "Directed by Stanley Kubrick, strict symmetrical one-point perspective composition, "
            "shot on Panavision 70mm camera with wide-angle Zeiss 18mm prime lens, "
            "Barry Lyndon natural light cinematography, dramatic chiaroscuro light and shadow contrast, "
            "historic Ottoman stone mosque in Istanbul at dawn, 100% real-world physics, hyper-realistic, vertical 9:16, 8k"
        ),
        "motion_dna": (
            "Hypnotic slow symmetrical Steadicam dolly push-in along the central axis, "
            "100% realistic real-world physics, natural flowing water or subtle light shift, no morphing"
        ),
        "negatif": (
            "cartoon, anime, 3d render, CGI, human hands, fingers, face, person, deformed anatomy, "
            "floating objects, impossible physics, morphing, distorted, blurry, watermark, text, ugly"
        ),
        "wan_negatif": (
            "cartoon, anime, 3d render, CGI, deformed hands, extra fingers, morphing, melting, "
            "jerky, choppy, blurry, watermark, text, flickering"
        ),
    },
}

# --- SİNEMATİK GEÇİŞ KÜTÜPHANESİ ---
GECIS_PRESETLERI = {
    "Sinematik Dinamik Karışım (Önerilen — Canlı Hikâye Akışı)": [
        ("smoothleft", 0.55),
        ("dissolve", 0.50),
        ("circleopen", 0.60),
        ("smoothright", 0.55),
        ("wipeleft", 0.50),
        ("fadewhite", 0.55),
    ],
    "Pürüzsüz Yana Kaydırma (Smooth Slide)": [("smoothleft", 0.55)],
    "Dairesel Masal Açılışı (Circle Open)": [("circleopen", 0.60)],
    "Sinematik Çözülme (Dissolve)": [("dissolve", 0.55)],
    "Altın Işık Parlaması (Warm White Flash)": [("fadewhite", 0.55)],
    "Keskin Sinema Kesmesi (Sharp Cut)": [("fade", 0.05)],
}

GERCEKCI_FILTRE_KELIMELERI = [
    "woman", "female", "girl", "boy", "child", "man", "men", "person", "people",
    "hand", "hands", "finger", "fingers", "foot", "feet", "face", "portrait",
    "3d pixar", "pixar", "disney", "cartoon", "animated", "animation", "cute", "stylized"
]

WHISPER_HALUSINASYONLAR = [
    r"altyazı\s*m\.?\s*k\.?",
    r"altyazı\s*[:\-].*",
    r"izlediğiniz\s*için\s*teşekkür.*",
    r"abone\s*olmayı\s*unutmayın.*",
    r"çeviri\s*[:\-].*",
    r"m\.?\s*k\.?$",
]


# --- BELLEK VE SİSTEM YÖNETİMİ ---
def tam_bellek_temizle(comfy_modelleri_bosalt=True):
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.ipc_collect()
    if comfy_modelleri_bosalt:
        try:
            requests.post(
                f"{COMFY_URL}/free",
                json={"unload_models": True, "free_memory": True},
                timeout=3,
            )
        except requests.RequestException:
            pass
    gc.collect()


def sayfa_yenileme_korumasi(aktif: bool):
    if aktif:
        components.html(
            """
            <script>
            window.parent.onbeforeunload = function(e) {
                e.preventDefault();
                e.returnValue = 'Animasyon üretimi devam ediyor! Sayfayı yenilerseniz işlem yarıda kesilecek.';
                return e.returnValue;
            };
            </script>
            """,
            height=0,
        )
    else:
        components.html(
            """
            <script>
            window.parent.onbeforeunload = null;
            </script>
            """,
            height=0,
        )


def comfyui_durum_kontrol():
    try:
        r = requests.get(f"{COMFY_URL}/system_stats", timeout=2)
        return r.status_code == 200
    except requests.RequestException:
        return False


def video_suresi_al(video_yolu):
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(video_yolu),
    ]
    sonuc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    return float(sonuc.stdout.strip())


def gecmis_yukle():
    if GECMIS_DOSYASI.exists():
        try:
            with open(GECMIS_DOSYASI, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def gecmis_kaydet(kayit):
    liste = gecmis_yukle()
    liste.insert(0, kayit)
    with open(GECMIS_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False, indent=2)


def dosya_adi_temizle(baslik):
    temiz = re.sub(r"[^\w\s-]", "", baslik, flags=re.UNICODE).strip().lower()
    temiz = re.sub(r"[-\s]+", "_", temiz)
    return temiz[:45] or "isik_ve_hakikat_bolum"


def karakter_ve_mekan_enjekte_et(prompt_metni, karakterler_sozlugu, mekan_dna):
    sonuc = prompt_metni
    if karakterler_sozlugu:
        for etiket, dna_tanimi in karakterler_sozlugu.items():
            if not dna_tanimi.strip():
                continue
            temiz_etiket = etiket.strip("[]")
            kalip = re.compile(rf"\[?{re.escape(temiz_etiket)}\]?", flags=re.IGNORECASE)
            if kalip.search(sonuc):
                sonuc = kalip.sub(f"({dna_tanimi.strip()})", sonuc)

    if mekan_dna and mekan_dna.strip():
        mekan_kalip = re.compile(r"\[?MEKAN\]?", flags=re.IGNORECASE)
        if mekan_kalip.search(sonuc):
            sonuc = mekan_kalip.sub(f"({mekan_dna.strip()})", sonuc)
        else:
            sonuc = f"{sonuc.strip(' ,')}, set in {mekan_dna.strip()}"

    return sonuc


def prompt_gercekcilik_filtrele(prompt_metni, kalkan_aktif):
    if not kalkan_aktif:
        return prompt_metni.strip()

    temiz = prompt_metni
    for kelime in GERCEKCI_FILTRE_KELIMELERI:
        temiz = re.sub(rf"\b{kelime}\b", "", temiz, flags=re.IGNORECASE)
    temiz = re.sub(r"\s+", " ", temiz).strip(" ,")
    if len(temiz) < 15:
        temiz = "Symmetrical one-point perspective of an Ottoman mosque stone courtyard and marble fountain with flowing water at dawn"
    return temiz


def altyazi_metni_temizle(metin):
    temiz = metin.strip()
    for kalip in WHISPER_HALUSINASYONLAR:
        temiz = re.sub(kalip, "", temiz, flags=re.IGNORECASE).strip()
    return temiz


def format_zaman_srt(saniye):
    saat = int(saniye // 3600)
    dakika = int((saniye % 3600) // 60)
    sn = int(saniye % 60)
    ms = int((saniye - int(saniye)) * 1000)
    return f"{saat:02d}:{dakika:02d}:{sn:02d},{ms:03d}"


def format_zaman_ass(saniye):
    saat = int(saniye // 3600)
    dakika = int((saniye % 3600) // 60)
    sn = int(saniye % 60)
    cs = int((saniye - int(saniye)) * 100)
    return f"{saat}:{dakika:02d}:{sn:02d}.{cs:02d}"


def kelimeleri_filtrele(segment_listesi, max_ses_suresi):
    temiz_kelimeler = []
    for segment in segment_listesi:
        seg_temiz = altyazi_metni_temizle(segment.text or "")
        if not seg_temiz:
            continue
        for k in (segment.words or []):
            if k.start >= max_ses_suresi - 0.05:
                continue
            kelime_txt = altyazi_metni_temizle(k.word or "")
            if kelime_txt:
                temiz_kelimeler.append(k)
    return temiz_kelimeler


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
    kelimeler = kelimeleri_filtrele(segment_listesi, max_ses_suresi)
    satirlar = [baslik_blok]

    for i in range(0, len(kelimeler), 3):
        grup = kelimeler[i : i + 3]
        for aktif_idx, aktif_kelime in enumerate(grup):
            bas = format_zaman_ass(aktif_kelime.start)
            bit = format_zaman_ass(min(aktif_kelime.end, max_ses_suresi))
            parcalar = []
            for idx, k in enumerate(grup):
                kelime_str = altyazi_metni_temizle(k.word or "").upper()
                if idx == aktif_idx:
                    parcalar.append(r"{\c&H0000D7FF&\fscx110\fscy110}" + kelime_str + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                else:
                    parcalar.append(kelime_str)
            satir_metni = " ".join(parcalar)
            satirlar.append(f"Dialogue: 0,{bas},{bit},Default,,0,0,0,,{satir_metni}\n")

    with open(ass_yolu, "w", encoding="utf-8") as f:
        f.writelines(satirlar)


def srt_klasik_olustur(segment_listesi, srt_yolu, max_ses_suresi):
    kelimeler = kelimeleri_filtrele(segment_listesi, max_ses_suresi)
    with open(srt_yolu, "w", encoding="utf-8") as f:
        sayac = 1
        for i in range(0, len(kelimeler), 3):
            grup = kelimeler[i : i + 3]
            baslangic = format_zaman_srt(grup[0].start)
            bitis = format_zaman_srt(min(grup[-1].end, max_ses_suresi))
            metin = " ".join([altyazi_metni_temizle(k.word or "") for k in grup]).upper()
            f.write(f"{sayac}\n{baslangic} --> {bitis}\n{metin}\n\n")
            sayac += 1


def sosyal_medya_metni_uret(baslik, tum_metin):
    prompt = f"""
    Aşağıdaki "Işık ve Hakikat" çocuk animasyon bölümü (YouTube / Instagram Reels / TikTok) için ailelerin ve çocukların ilgisini çekecek sıcak, samimi Türkçe paylaşım açıklamaları hazırla.
    Video Başlığı: "{baslik}"
    Hikâye Özeti: "{tum_metin[:1200]}"

    KURALLAR:
    1. Instagram Reels açıklaması: Ebeveynleri ve çocukları yakalayan 1 sıcak giriş cümlesi, hikâyenin verdiği güzel ahlak mesajını anlatan 2 kısa cümle, çocuklara ve ailelere yönelik samimi bir soru ve 10-12 ilgili Türkçe/İngilizce hashtag (#isikvehakikat #cocukhikayeleri #degerleregitimi #animasyon vb.).
    2. YouTube / TikTok açıklaması: Kısa, merak uyandıran 1-2 cümle ve keşfet etiketleri.
    3. Korkutucu veya yargılayıcı değil, sevgi dolu ve pedagojik bir dil kullan.

    Yanıtı SADECE aşağıdaki JSON formatında ver:
    {{
        "instagram": "Instagram Reels açıklama metni ve hashtagler...",
        "tiktok": "YouTube ve TikTok açıklama metni ve hashtagler..."
    }}
    """
    try:
        res = requests.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "format": "json",
                "stream": False,
                "keep_alive": 0,
                "options": {"num_ctx": 2048, "temperature": 0.6},
            },
            timeout=90,
        )
        res.raise_for_status()
        ham = res.json()["response"].strip()
        if ham.startswith("```"):
            ham = ham.strip("`").replace("json", "", 1).strip()
        return json.loads(ham)
    except Exception as e:
        return {
            "instagram": f"{baslik}\n\nSiz bu hikâyeden ne öğrendiniz? Yorumlarda buluşalım.\n\n#isikvehakikat #cocukhikayeleri #degerleregitimi #islamicforkids #animasyon #reels",
            "tiktok": f"{baslik} #isikvehakikat #cocukhikayeleri #animasyon #kesfet",
            "hata": str(e),
        }


def ollama_uzun_bolum_uret(konu, deger_temasi, hedef_sahne_sayisi=13):
    prompt = f"""
    Sen çocuklara İslami değerleri ve güzel ahlakı sevdirmek için Pixar kalitesinde 1.5 - 2 dakikalık animasyon bölümleri yazan ödüllü bir çocuk edebiyatı yazarı ve animasyon yönetmenisin.
    Kanal Adı: Işık ve Hakikat
    Konu: "{konu}"
    Ana Değer Teması: "{deger_temasi}"
    Sahne Sayısı: Tam {hedef_sahne_sayisi} sahne.

    SÜRE VE UZUNLUK KURALI:
    - Bu bölüm en az 65 saniye, en fazla 150 saniye sürmelidir!
    - Bu nedenle her sahnenin Türkçe diyalog/anlatım metni (`metin`) **13 ile 20 kelime** uzunluğunda (2 akıcı cümle) olmalı; toplam metin 180-260 kelime arasında tutmalıdır.

    PEDAGOJİK VE İZLENEBİLİRLİK KURALLARI:
    1. SEVGİ DİLİ (KORKUTMAK YASAK): Çocuklara parmak sallayan, korkutan veya ceza vurgusu yapan hiçbir ifade kullanma. Merak, şefkat, neşe, paylaşma ve Allah sevgisini doğal bir olay örgüsüyle hissettir.
    2. SABİT EVREN KARAKTERLERİ: Hikâyede mutlaka aşağıdaki karakter etiketlerini kullan ve her karede en fazla 2 karakter göster:
       - `[CHAR_1]`: 7 yaşındaki meraklı ve neşeli çocuk Ömer (rol: "cocuk")
       - `[CHAR_2]`: 68 yaşındaki şefkatli ve bilge Mustafa Dede (rol: "yasli")
       - `[CHAR_3]`: Sevimli tekir yavru kedi Pamuk (konuşmaz, sevimli tepkiler verir)
    3. MEKÂN SÜREKLİLİĞİ: Tüm sahneler aynı huzurlu mekânda geçsin ve `mekan_dna` alanında bu mekânı İngilizce tanımla.
    4. BÖLÜM KURGU YAYI ({hedef_sahne_sayisi} SAHNE):
       - Sahne 1-2 (GİRİŞ & KANCA): Ömer ve kedisi Pamuk'un neşeli bir oyunu veya merak uyandıran keşfi.
       - Sahne 3-5 (SORU & MERAK): Ömer'in günlük hayatta karşılaştığı küçük bir ikilem veya Mustafa Dede'ye sorduğu meraklı soru.
       - Sahne 6-9 (DEDENİN HİKMETLİ ANLATIMI): Mustafa Dede'nin sıcak bir tebessüm ve kısa bir örnekle İslam'ın güzelliğini açıklaması.
       - Sahne 10-12 (UYGULAMA & İYİLİK): Ömer'in öğrendiği güzel davranışı hemen neşeyle hayata geçirmesi.
       - Sahne 13-{hedef_sahne_sayisi} (SICAK FİNAL): Ömer, Mustafa Dede ve Pamuk'un huzurlu, gülümseten kapanış sahneleri.
    5. GÖRSEL VE HAREKET PROMPTLARI: Her `image_prompt` kamera açısı + `[CHAR_X]` etiketi + yüz ifadesi içersin. Her `motion_prompt` tek bir net mimik ve kamera hareketi içersin.

    Yanıtı SADECE geçerli JSON formatında ver:
    {{
        "baslik": "Çocuklar için sıcak ve merak uyandıran bölüm başlığı",
        "mekan_dna": "{VARSAYILAN_MEKAN_DNA}",
        "karakterler": {{
            "CHAR_1": "{VARSAYILAN_KARAKTERLER['CHAR_1']}",
            "CHAR_2": "{VARSAYILAN_KARAKTERLER['CHAR_2']}",
            "CHAR_3": "{VARSAYILAN_KARAKTERLER['CHAR_3']}"
        }},
        "sahneler": [
            {{
                "sahne_no": 1,
                "rol": "anlatici",
                "metin": "Sabahın altın ışıkları taş avluyu ısıtırken, küçük Ömer kedisi Pamuk ile birlikte bahçedeki çiçekleri merakla inceliyordu.",
                "image_prompt": "Close-up Pixar 3D shot of [CHAR_1] kneeling playfully beside [CHAR_3] next to blooming red geranium pots in [MEKAN], big curious hazel eyes, warm morning rim light",
                "motion_prompt": "Omer smiling warmly and pointing gently at a flower, Pamuk blinking big emerald-green eyes and twitching ears, slow camera push-in"
            }}
        ]
    }}
    """
    res = requests.post(
        OLLAMA_URL,
        json={
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "format": "json",
            "stream": False,
            "keep_alive": 0,
            "options": {"num_ctx": 8192, "num_predict": 4096, "temperature": 0.55},
        },
        timeout=360,
    )
    res.raise_for_status()
    ham = res.json()["response"].strip()
    if ham.startswith("```"):
        ham = ham.strip("`").replace("json", "", 1).strip()
    return json.loads(ham)


async def _edge_tts_kaydet(metin, ses_sanatcisi, ses_hizi, ses_perdesi, cikti_mp3):
    communicate = edge_tts.Communicate(metin, ses_sanatcisi, rate=ses_hizi, pitch=ses_perdesi)
    await communicate.save(cikti_mp3)


def hiz_etiketi_hesapla(baz_hiz_str, fark_int):
    try:
        baz = int(baz_hiz_str.replace("%", "").replace("+", ""))
    except ValueError:
        baz = 0
    toplam = max(-30, min(30, baz + fark_int))
    return f"{toplam:+d}%"


def sessiz_nefes_payi_ekle(giris_wav, cikis_wav, ekstra_sn):
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(giris_wav),
            "-af", f"apad=pad_dur={ekstra_sn:.3f}",
            "-ar", "44100", "-ac", "1", str(cikis_wav),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def sahne_sesleri_uret(senaryo, is_klasoru, ayarlar, log_ekle):
    sahneler = senaryo["sahneler"]
    sahne_metinleri_var = any(s.get("metin", "").strip() for s in sahneler)

    ses_wav = is_klasoru / "ses.wav"
    parca_wavlar = []
    sahne_sureleri = []
    tum_metin_parcalari = []

    if sahne_metinleri_var:
        for idx, s in enumerate(sahneler, start=1):
            metin = s.get("metin", "").strip() or "..."
            tum_metin_parcalari.append(metin)
            rol = s.get("rol", "anlatici").lower().strip()
            rol_bilgi = SES_ROLLERI.get(rol, SES_ROLLERI["anlatici"])

            if ayarlar.get("coklu_ses_aktif", True):
                sanatci = rol_bilgi["ses"]
                perde = rol_bilgi["pitch"]
                hiz = hiz_etiketi_hesapla(ayarlar["ses_hizi"], rol_bilgi["rate_fark"])
            else:
                sanatci = ayarlar["ses_sanatcisi"]
                perde = "+0Hz"
                hiz = ayarlar["ses_hizi"]

            gecici_mp3 = is_klasoru / f"s_{idx}.mp3"
            ham_wav = is_klasoru / f"s_ham_{idx}.wav"
            parca_wav = is_klasoru / f"s_{idx}.wav"

            asyncio.run(_edge_tts_kaydet(metin, sanatci, hiz, perde, str(gecici_mp3)))
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(gecici_mp3), "-ar", "44100", "-ac", "1", str(ham_wav)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            gecici_mp3.unlink(missing_ok=True)

            sessiz_nefes_payi_ekle(ham_wav, parca_wav, 0.45)
            ham_wav.unlink(missing_ok=True)

            sure = librosa.get_duration(path=str(parca_wav))
            sahne_sureleri.append(sure)
            parca_wavlar.append(parca_wav)

        ham_toplam = sum(sahne_sureleri)

        if not ayarlar.get("sadece_ilk_sahne_test") and ham_toplam < MIN_VIDEO_SURESI:
            eksik_sure = (MIN_VIDEO_SURESI + 1.5) - ham_toplam
            sahne_basi_ek = eksik_sure / max(len(parca_wavlar), 1)
            log_ekle(
                f"Süre dengeleme: Ham ses {ham_toplam:.1f} sn -> Minimum 60 sn hedefi için "
                f"sahne başı +{sahne_basi_ek:.2f} sn atmosfer duraksaması ekleniyor."
            )
            yeni_parcalar = []
            yeni_sureler = []
            for idx, pw in enumerate(parca_wavlar, start=1):
                uzatilmis_wav = is_klasoru / f"s_uzun_{idx}.wav"
                sessiz_nefes_payi_ekle(pw, uzatilmis_wav, sahne_basi_ek)
                pw.unlink(missing_ok=True)
                yeni_parcalar.append(uzatilmis_wav)
                yeni_sureler.append(librosa.get_duration(path=str(uzatilmis_wav)))
            parca_wavlar = yeni_parcalar
            sahne_sureleri = yeni_sureler

        if len(parca_wavlar) == 1:
            shutil.copy2(parca_wavlar[0], ses_wav)
        else:
            liste_txt = is_klasoru / "ses_liste.txt"
            with open(liste_txt, "w", encoding="utf-8") as f:
                for pw in parca_wavlar:
                    f.write(f"file '{pw.resolve().as_posix()}'\n")
            subprocess.run(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(liste_txt), "-c", "copy", str(ses_wav)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )

        toplam_ses_suresi = librosa.get_duration(path=str(ses_wav))
        if toplam_ses_suresi > MAX_VIDEO_SURESI:
            log_ekle(f"Uyarı: Toplam süre {toplam_ses_suresi:.1f} sn, maksimum 180 sn sınırına kırpılacak.")
            toplam_ses_suresi = MAX_VIDEO_SURESI

        tam_metin = " ".join(tum_metin_parcalari)
        return ses_wav, toplam_ses_suresi, sahne_sureleri, tam_metin

    else:
        dis_ses = senaryo.get("dis_ses", "").strip()
        gecici_mp3 = is_klasoru / "gecici.mp3"
        ham_wav = is_klasoru / "gecici_ham.wav"
        asyncio.run(_edge_tts_kaydet(dis_ses, ayarlar["ses_sanatcisi"], ayarlar["ses_hizi"], "+0Hz", str(gecici_mp3)))
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(gecici_mp3), "-ar", "44100", "-ac", "1", str(ham_wav)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        gecici_mp3.unlink(missing_ok=True)
        ham_sure = librosa.get_duration(path=str(ham_wav))

        if not ayarlar.get("sadece_ilk_sahne_test") and ham_sure < MIN_VIDEO_SURESI:
            sessiz_nefes_payi_ekle(ham_wav, ses_wav, (MIN_VIDEO_SURESI + 1.5) - ham_sure)
            ham_wav.unlink(missing_ok=True)
        else:
            shutil.move(str(ham_wav), str(ses_wav))

        toplam_ses_suresi = min(librosa.get_duration(path=str(ses_wav)), MAX_VIDEO_SURESI)
        esit_sure = toplam_ses_suresi / max(len(sahneler), 1)
        sahne_sureleri = [esit_sure for _ in sahneler]
        return ses_wav, toplam_ses_suresi, sahne_sureleri, dis_ses


def tek_video_uret(senaryo, is_klasoru, ayarlar, durum_kutusu, ilerleme_cubugu, log_alani):
    is_klasoru.mkdir(parents=True, exist_ok=True)
    baslik = senaryo.get("baslik", "Işık ve Hakikat Animasyon")
    karakterler_sozlugu = senaryo.get("karakterler", VARSAYILAN_KARAKTERLER)
    mekan_dna = senaryo.get("mekan_dna", "")

    calisma_senaryosu = json.loads(json.dumps(senaryo))
    if ayarlar.get("sadece_ilk_sahne_test"):
        calisma_senaryosu["sahneler"] = calisma_senaryosu["sahneler"][:1]
        baslik = f"[TEST-1-SAHNE] {baslik}"

    sahneler = calisma_senaryosu["sahneler"]

    def log_ekle(mesaj):
        zaman = datetime.now().strftime("%H:%M:%S")
        st.session_state["loglar"].append(f"[{zaman}] {mesaj}")
        log_alani.code("\n".join(st.session_state["loglar"][-22:]), language="text")

    try:
        # 1. ADIM: ÇOKLU KARAKTER SESLENDİRME & 1-3 DK SÜRE DENGELEME
        durum_kutusu.info(f"🎙️ **[1/5] Karakter Seslendirmeleri Üretiliyor:** {baslik}")
        ilerleme_cubugu.progress(6)
        log_ekle(f"Başlıyor: {baslik} | Stil: {ayarlar['stil_adi']} | Sahne: {len(sahneler)}")

        ses_wav, ses_suresi, hedef_sahne_sureleri, tam_metin = sahne_sesleri_uret(
            calisma_senaryosu, is_klasoru, ayarlar, log_ekle
        )
        log_ekle(f"[OK] Seslendirme hazır. Toplam Süre: {ses_suresi:.2f} sn ({ses_suresi/60:.2f} dk)")

        # 2. ADIM: ALTYAZI ÜRETİMİ
        durum_kutusu.info("📝 **[2/5] Faster-Whisper ile Altyazı Çıkarılıyor...**")
        ilerleme_cubugu.progress(12)
        ses_dizisi, _ = librosa.load(str(ses_wav), sr=16000, mono=True)

        model = WhisperModel("medium", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(
            ses_dizisi,
            language="tr",
            word_timestamps=True,
            condition_on_previous_text=False,
            no_speech_threshold=0.6,
        )
        segment_listesi = list(segments)

        if ayarlar["altyazi_stili"] == "Karaoke (Altın Sarısı Vurgulu .ass)":
            altyazi_yolu = is_klasoru / "altyazi.ass"
            ass_karaoke_olustur(segment_listesi, altyazi_yolu, ses_suresi)
        else:
            altyazi_yolu = is_klasoru / "altyazi.srt"
            srt_klasik_olustur(segment_listesi, altyazi_yolu, ses_suresi)

        del model
        tam_bellek_temizle(comfy_modelleri_bosalt=False)
        log_ekle(f"[OK] Altyazı hazır ({ayarlar['altyazi_stili']}).")

        # 3. ADIM: COMFYUI SAHNE ÜRETİMİ
        if not comfyui_durum_kontrol():
            raise RuntimeError("ComfyUI sunucusu (127.0.0.1:8188) kapalı görünüyor! Önce ComfyUI'yi başlatın.")

        with open("workflow_api.json", "r", encoding="utf-8") as f:
            sablon = json.load(f)

        stil_bilgi = GORSEL_STILLERI[ayarlar["stil_adi"]]
        dna_metni = stil_bilgi["dna"]
        motion_dna = stil_bilgi["motion_dna"]
        negatif_ek = stil_bilgi["negatif"]
        wan_negatif_ek = stil_bilgi.get("wan_negatif", negatif_ek)
        wan_shift = stil_bilgi.get("wan_shift", 6.5)
        wan_kare_sayisi = ayarlar.get("wan_kare_sayisi", 81)

        video_dosyalari = []
        ortak_seed = random.randint(100000, 999999)
        toplam_sahne = len(sahneler)

        for idx, sahne in enumerate(sahneler, start=1):
            ilerleme = 15 + int((idx - 1) / toplam_sahne * 68)
            ilerleme_cubugu.progress(ilerleme)
            durum_kutusu.info(f"🎬 **[3/5] ComfyUI Sahne {idx}/{toplam_sahne} Üretiliyor ({wan_kare_sayisi} kare)...**")

            karakterli_prompt = karakter_ve_mekan_enjekte_et(
                sahne["image_prompt"], karakterler_sozlugu, mekan_dna
            )
            temiz_img_prompt = prompt_gercekcilik_filtrele(karakterli_prompt, ayarlar["gercekcilik_kalkani"])
            pozitif_prompt = f"{temiz_img_prompt}, {dna_metni}".strip(" ,") if dna_metni else temiz_img_prompt

            rol = sahne.get("rol", "anlatici").lower().strip()
            konusma_mimigi = (
                "character speaking warmly with expressive animated facial expressions and gentle lip movement, "
                if rol in ("cocuk", "yasli", "kadin", "erkek")
                else ""
            )
            ham_motion = sahne.get("motion_prompt", "Expressive subtle movement, smooth cinematic camera push-in")
            pozitif_motion = f"{konusma_mimigi}{ham_motion}, {motion_dna}".strip(" ,")

            wf = json.loads(json.dumps(sablon))
            sahne_seed = ortak_seed + idx
            wf["3"]["inputs"]["text"] = pozitif_prompt
            if "21" in wf:
                wf["21"]["inputs"]["text"] = negatif_ek
            wf["6"]["inputs"]["seed"] = sahne_seed
            wf["12"]["inputs"]["text"] = pozitif_motion
            if "13" in wf:
                wf["13"]["inputs"]["text"] = wan_negatif_ek
            if "16" in wf:
                wf["16"]["inputs"]["length"] = wan_kare_sayisi
            if "17" in wf:
                wf["17"]["inputs"]["shift"] = wan_shift
            wf["18"]["inputs"]["seed"] = sahne_seed

            res = requests.post(f"{COMFY_URL}/prompt", json={"prompt": wf}, timeout=10)
            if res.status_code != 200:
                raise RuntimeError(f"ComfyUI API Hatası: {res.text}")
            prompt_id = res.json()["prompt_id"]
            log_ekle(f"Sahne {idx}/{toplam_sahne} kuyruğa alındı (ID: {prompt_id[:8]})...")

            baslangic_zamani = time.time()
            while True:
                gecen_sn = int(time.time() - baslangic_zamani)
                history = requests.get(f"{COMFY_URL}/history/{prompt_id}", timeout=5).json()

                if prompt_id in history:
                    kayit = history[prompt_id]
                    if kayit.get("status", {}).get("status_str") == "error":
                        raise RuntimeError(f"ComfyUI Sahne {idx} hatası: {kayit['status']}")

                    cikti_bilgi = kayit["outputs"]["20"]["gifs"][0]
                    kaynak_yol = os.path.join(COMFY_OUTPUT_DIR, cikti_bilgi.get("subfolder", ""), cikti_bilgi["filename"])
                    hedef_yol = (is_klasoru / f"sahne_{idx}.mp4").resolve()
                    shutil.copy2(kaynak_yol, hedef_yol)
                    video_dosyalari.append(str(hedef_yol))
                    log_ekle(f"[OK] Sahne {idx}/{toplam_sahne} tamamlandı ({gecen_sn} sn).")
                    break

                if gecen_sn > 0 and gecen_sn % 15 == 0:
                    q_durum = requests.get(f"{COMFY_URL}/queue", timeout=5).json()
                    if not q_durum.get("queue_running") and not q_durum.get("queue_pending"):
                        raise RuntimeError(
                            f"ComfyUI Sahne {idx} kuyruktan düştü. ComfyUI terminalini kontrol edin."
                        )
                    durum_kutusu.info(f"🎬 **[3/5] ComfyUI Sahne {idx}/{toplam_sahne} İşleniyor... ({gecen_sn} sn)**")

                if gecen_sn > 1200:
                    raise RuntimeError(f"Sahne {idx} 1200 saniye zaman aşımına uğradı.")

                time.sleep(3)

        tam_bellek_temizle(comfy_modelleri_bosalt=True)
        log_ekle("[OK] ComfyUI VRAM modelleri temizlendi.")

        # 4. ADIM: SIFIR HAYALET GÖLGE + SİNEMATİK GEÇİŞLERLE KURGU
        durum_kutusu.info("🎞️ **[4/5] FFmpeg ile Kristal Netlikte Sinematik Kurgu Yapılıyor...**")
        ilerleme_cubugu.progress(86)

        n = len(video_dosyalari)
        girdiler = []
        gercek_sureler = []
        for v in video_dosyalari:
            girdiler.extend(["-i", v])
            gercek_sureler.append(video_suresi_al(v))

        secili_gecis_listesi = GECIS_PRESETLERI[ayarlar["gecis_efekti"]]
        kare_enterpolasyon = ayarlar.get("kare_enterpolasyon", "Kristal Netlik (Sıfır Hayalet Gölge — Önerilen)")

        filtre_parcalari = []
        senkron_sureler = []
        for i in range(n):
            gecis_sure_i = secili_gecis_listesi[i % len(secili_gecis_listesi)][1] if i < n - 1 else 0.30
            hedef_s = hedef_sahne_sureleri[i] + gecis_sure_i
            ham_s = max(gercek_sureler[i], 0.5)

            # Karakter hareketini sündürmemek için maksimum 1.25x doğal esneme; kalan süreyi temiz son kare bekleyişiyle tamamla
            carpan = min(1.25, max(1.0, hedef_s / ham_s))
            oynatma_s = ham_s * carpan
            bekleme_s = max(0.0, hedef_s - oynatma_s)
            toplam_sahne_s = oynatma_s + bekleme_s
            senkron_sureler.append(toplam_sahne_s)

            if "Optik Akış" in kare_enterpolasyon:
                fps_filtresi = "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
            else:
                # mi_mode=blend KULLANILMAZ -> karakterlerde çift yüz / hayalet gölgelenme (ghosting) sıfırlanır
                fps_filtresi = "fps=30"

            tpad_ek = f",tpad=stop_mode=clone:stop_duration={bekleme_s:.3f}" if bekleme_s > 0.02 else ""

            filtre_parcalari.append(
                f"[{i}:v]scale=1080:1920:flags=lanczos,setpts={carpan:.4f}*PTS,{fps_filtresi}{tpad_ek},"
                f"eq=contrast=1.04:saturation=1.07,format=yuv420p[v{i}];"
            )

        onceki = "[v0]"
        birikimli_sure = senkron_sureler[0]
        for i in range(1, n):
            gecis_tipi, gecis_suresi = secili_gecis_listesi[(i - 1) % len(secili_gecis_listesi)]
            offset = max(0.1, birikimli_sure - gecis_suresi)
            cikis = f"[vx{i}]" if i < n - 1 else "[vmerged]"
            filtre_parcalari.append(
                f"{onceki}[v{i}]xfade=transition={gecis_tipi}:duration={gecis_suresi:.2f}:offset={offset:.2f}{cikis};"
            )
            onceki = cikis
            birikimli_sure = offset + senkron_sureler[i]

        giris_etiketi = "[v0]" if n == 1 else "[vmerged]"

        altyazi_ffmpeg_yol = str(altyazi_yolu).replace("\\", "/")
        if ayarlar["altyazi_stili"] == "Karaoke (Altın Sarısı Vurgulu .ass)":
            altyazi_filtresi = f"ass='{altyazi_ffmpeg_yol}'"
        else:
            altyazi_filtresi = (
                f"subtitles='{altyazi_ffmpeg_yol}':force_style='Alignment=2,MarginV=80,FontName=Arial,FontSize=15,"
                f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1'"
            )

        filtre_parcalari.append(f"{giris_etiketi}{altyazi_filtresi}[vfinal]")
        filter_complex = "".join(filtre_parcalari)

        zaman_damgasi = datetime.now().strftime("%Y%m%d_%H%M%S")
        final_dosya = CIKTI_KLASORU / f"{dosya_adi_temizle(baslik)}_{zaman_damgasi}.mp4"

        if ayarlar["fon_muzik_aktif"] and os.path.exists(ARKA_PLAN_MUZIK):
            ses_index = n
            muzik_index = n + 1
            vol = ayarlar["fon_muzik_seviye"] / 100.0
            filter_complex += f";[{muzik_index}:a]volume={vol:.2f}[bg];[{ses_index}:a][bg]amix=inputs=2:duration=first[afinal]"
            komut = (
                ["ffmpeg", "-y", "-threads", "0"]
                + girdiler
                + ["-i", str(ses_wav), "-stream_loop", "-1", "-i", ARKA_PLAN_MUZIK]
                + [
                    "-filter_complex", filter_complex,
                    "-map", "[vfinal]", "-map", "[afinal]",
                    "-t", f"{MAX_VIDEO_SURESI:.2f}",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", "-shortest",
                    str(final_dosya),
                ]
            )
        else:
            ses_index = n
            komut = (
                ["ffmpeg", "-y", "-threads", "0"]
                + girdiler
                + ["-i", str(ses_wav)]
                + [
                    "-filter_complex", filter_complex,
                    "-map", "[vfinal]", "-map", f"{ses_index}:a",
                    "-t", f"{MAX_VIDEO_SURESI:.2f}",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", "-shortest",
                    str(final_dosya),
                ]
            )

        subprocess.run(komut, check=True)
        final_sure = video_suresi_al(final_dosya)
        log_ekle(f"[OK] Final bölüm render edildi: {final_dosya.name} (Süre: {final_sure:.1f} sn / {final_sure/60:.2f} dk)")

        # 5. ADIM: PAYLAŞIM METİNLERİ
        durum_kutusu.info("📱 **[5/5] YouTube, Instagram Reels & TikTok Açıklamaları Oluşturuluyor...**")
        ilerleme_cubugu.progress(95)
        sosyal_postlar = sosyal_medya_metni_uret(baslik, tam_metin)
        log_ekle("[OK] Sosyal medya açıklamaları hazırlandı.")

        gecmis_kayit = {
            "id": zaman_damgasi,
            "tarih": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "baslik": baslik,
            "sure_sn": round(final_sure, 1),
            "video_yolu": str(final_dosya),
            "stil": ayarlar["stil_adi"],
            "senaryo": senaryo,
            "ayarlar": ayarlar,
            "sosyal_postlar": sosyal_postlar,
        }
        gecmis_kaydet(gecmis_kayit)

        shutil.rmtree(is_klasoru, ignore_errors=True)
        ilerleme_cubugu.progress(100)
        log_ekle("[TAMAMLANDI] Tüm işlemler bitti, bellek temizlendi.")
        return gecmis_kayit

    finally:
        tam_bellek_temizle(comfy_modelleri_bosalt=True)


# --- SESSION STATE BAŞLATMA ---
if "loglar" not in st.session_state:
    st.session_state["loglar"] = []
if "son_kayitlar" not in st.session_state:
    st.session_state["son_kayitlar"] = []
if "uretim_aktif" not in st.session_state:
    st.session_state["uretim_aktif"] = False

if st.session_state.get("kuyruk"):
    st.session_state["uretim_aktif"] = True

sayfa_yenileme_korumasi(st.session_state["uretim_aktif"])

st.title("🌙 Işık ve Hakikat — Çocuk Animasyon & Kısa Film Stüdyosu (1–3 Dk)")

if st.session_state["uretim_aktif"]:
    st.warning("⚠️ **Üretim Devam Ediyor:** Sayfayı yenilemeyin veya kapatmayın.")

# --- SOL KONTROL PANELİ ---
with st.sidebar:
    st.header("⚙️ Stüdyo Seçenekleri")
    comfy_aktif = comfyui_durum_kontrol()
    if comfy_aktif:
        st.success("🟢 ComfyUI Aktif (8188)")
    else:
        st.error("🔴 ComfyUI Kapalı (127.0.0.1:8188)")

    if st.button("🧹 RAM & GPU VRAM Temizle", use_container_width=True, disabled=st.session_state["uretim_aktif"]):
        tam_bellek_temizle(comfy_modelleri_bosalt=True)
        st.toast("RAM ve ekran kartı VRAM belleği boşaltıldı!", icon="✅")

    st.divider()
    st.subheader("🎨 Animasyon & Görüntü Netliği")
    stil_adi = st.selectbox(
        "Görsel Stil (DNA)",
        list(GORSEL_STILLERI.keys()),
        index=0,
    )

    kare_enterpolasyon = st.selectbox(
        "Kare İşleme Modu (Hayalet Gölge Koruması)",
        [
            "Kristal Netlik (Sıfır Hayalet Gölge — Önerilen)",
            "Optik Akış 30fps (MCI Hareket Telafili — Yavaş Render)",
        ],
        index=0,
        help="Eski 'blend' modundaki çift yüz/gölge sorununu tamamen ortadan kaldırır.",
    )

    gecis_efekti = st.selectbox(
        "Sinematik Sahne Geçişi",
        list(GECIS_PRESETLERI.keys()),
        index=0,
    )

    wan_kare_secimi = st.selectbox(
        "Sahne Başı Kare Uzunluğu (Wan 2.1)",
        [
            "81 Kare (~5.1 sn ham klip — 1-3 Dk Akıcı Önerilen)",
            "65 Kare (~4.1 sn ham klip — Dengeli Hız)",
            "49 Kare (~3.1 sn ham klip — Hızlı Render)",
        ],
        index=0,
    )
    wan_kare_sayisi = int(wan_kare_secimi.split()[0])

    kalkan_varsayilan = GORSEL_STILLERI[stil_adi]["kalkan_varsayilan"]
    gercekcilik_kalkani = st.checkbox(
        "🛡️ İnsansız Mekân Kalkanı (Sadece Kubrick Belgesel İçin)",
        value=kalkan_varsayilan,
    )

    sadece_ilk_sahne_test = st.checkbox(
        "⚡ Hızlı Tek Sahne Testi (1-3 Dk kuralını atlar)",
        value=False,
    )

    st.divider()
    st.subheader("🎙️ Karakter Sesleri & Altyazı")
    coklu_ses_aktif = st.checkbox(
        "🎭 Çoklu Karakter Seslendirmesi (Ömer / Dede / Anlatıcı)",
        value=True,
    )
    ses_sanatcisi = st.selectbox(
        "Varsayılan Anlatıcı Sesi",
        ["tr-TR-EmelNeural", "tr-TR-AhmetNeural"],
        index=0,
    )
    ses_hizi = st.select_slider(
        "Temel Konuşma Hızı",
        options=["-15%", "-10%", "-5%", "+0%", "+5%", "+10%"],
        value="-5%",
    )
    altyazi_stili = st.selectbox(
        "Altyazı Stili",
        ["Karaoke (Altın Sarısı Vurgulu .ass)", "Klasik Beyaz (.srt)"],
        index=0,
    )

    fon_muzik_aktif = st.checkbox("Arka Plan Fon Müziği Ekle", value=os.path.exists(ARKA_PLAN_MUZIK))
    fon_muzik_seviye = st.slider("Fon Müziği Ses Seviyesi (%)", 5, 30, 10, disabled=not fon_muzik_aktif)

aktif_ayarlar = {
    "stil_adi": stil_adi,
    "kare_enterpolasyon": kare_enterpolasyon,
    "gecis_efekti": gecis_efekti,
    "wan_kare_sayisi": wan_kare_sayisi,
    "gercekcilik_kalkani": gercekcilik_kalkani,
    "sadece_ilk_sahne_test": sadece_ilk_sahne_test,
    "coklu_ses_aktif": coklu_ses_aktif,
    "ses_sanatcisi": ses_sanatcisi,
    "ses_hizi": ses_hizi,
    "altyazi_stili": altyazi_stili,
    "fon_muzik_aktif": fon_muzik_aktif,
    "fon_muzik_seviye": fon_muzik_seviye,
}

col_sol, col_sag = st.columns([1.3, 1])

with col_sol:
    tab_ollama, tab_seri, tab_json, tab_gecmis = st.tabs([
        "🤖 1. 1-3 Dk Bölüm Senaristi (Ollama)",
        "🌙 2. Manuel Bölüm Editörü",
        "📋 3. JSON Senaryo",
        "📚 4. Geçmiş Bölümler",
    ])

    # --- SEKME 1: OLLAMA 1-3 DAKİKALIK PEDAGOJİK SENARİST ---
    with tab_ollama:
        st.info("🎯 **Hedef Süre:** Minimum **60 saniye (1 dk)** — Maksimum **180 saniye (3 dk)** (12–18 sahne)")
        deger_temasi = st.selectbox(
            "Kazandırılacak Güzel Ahlak / Manevi Değer",
            [
                "Paylaşmak ve Cömertlik",
                "Şükür ve Nimetlerin Kıymetini Bilmek",
                "Hayvanlara ve Doğaya Merhamet",
                "Namaz ve Ezan Sevgisi",
                "Dürüstlük ve Emanete Sahip Çıkmak",
                "Anne-Babaya ve Büyüklere Saygı",
                "Selamlaşmak ve Tebessüm Etmek",
            ],
            index=0,
        )
        konu_girdi = st.text_input(
            "Bölüm Konusu (Ömer, Mustafa Dede ve Kedi Pamuk)",
            value="Ezan okunduğunda oyuna ara verip dedesiyle abdest almanın ve Allah'a teşekkür etmenin neşesini keşfeden Ömer",
        )
        ollama_sahne_sayisi = st.slider("Bölüm Sahne Sayısı (12 sahne ≈ 75 sn, 16 sahne ≈ 110 sn)", 10, 18, 13)

        if st.button(
            "✨ 1-3 Dakikalık Bölüm Senaryosu Yaz ve Üret",
            type="primary",
            use_container_width=True,
            key="btn_ollama",
            disabled=st.session_state["uretim_aktif"],
        ):
            with st.spinner("Ollama 1-3 dakikalık tam bölüm senaryosunu ve kamera açılarını kurguluyor..."):
                senaryo_veri = ollama_uzun_bolum_uret(
                    konu_girdi, deger_temasi, hedef_sahne_sayisi=ollama_sahne_sayisi
                )
                st.session_state["kuyruk"] = [senaryo_veri]
                st.rerun()

    # --- SEKME 2: MANUEL BÖLÜM EDİTÖRÜ ---
    with tab_seri:
        k_baslik = st.text_input("Bölüm Başlığı", value="Ömer ve Pamuk'un Şükür Bahçesi")
        mekan_dna_girdi = st.text_input(
            "🏛️ Sabit Mekân & Işık Kilidi ([MEKAN])",
            value=VARSAYILAN_MEKAN_DNA,
        )

        c_dna1, c_dna2, c_dna3 = st.columns(3)
        with c_dna1:
            char1_dna = st.text_area("Ömer [CHAR_1]", height=100, value=VARSAYILAN_KARAKTERLER["CHAR_1"])
        with c_dna2:
            char2_dna = st.text_area("Mustafa Dede [CHAR_2]", height=100, value=VARSAYILAN_KARAKTERLER["CHAR_2"])
        with c_dna3:
            char3_dna = st.text_area("Kedi Pamuk [CHAR_3]", height=100, value=VARSAYILAN_KARAKTERLER["CHAR_3"])

        sahne_sayisi_manuel = st.slider("Manuel Sahne Sayısı", 8, 18, 12)
        manuel_sahneler = []
        for i in range(sahne_sayisi_manuel):
            with st.expander(f"Sahne {i+1}", expanded=(i < 2)):
                s_rol = st.selectbox("Konuşmacı Rolü", list(SES_ROLLERI.keys()), index=0, key=f"rol_{i}")
                s_metin = st.text_input("Türkçe Konuşma / Anlatım (13-20 kelime önerilir)", value="", key=f"metin_{i}")
                s_img = st.text_input(
                    "Görsel Kompozisyon ([CHAR_1/2/3] ve [MEKAN] kullan)",
                    value="Medium Pixar 3D shot of [CHAR_1] and [CHAR_3] smiling warmly in [MEKAN]",
                    key=f"k_img_{i}",
                )
                s_mot = st.text_input(
                    "Mimik & Kamera Hareketi",
                    value="Expressive warm smile and natural blinking, smooth camera push-in",
                    key=f"k_mot_{i}",
                )
                manuel_sahneler.append({
                    "sahne_no": i + 1,
                    "rol": s_rol,
                    "metin": s_metin,
                    "image_prompt": s_img,
                    "motion_prompt": s_mot,
                })

        if st.button(
            "🚀 Manuel Bölümü Üret (Min 1 Dk)",
            type="primary",
            use_container_width=True,
            key="btn_seri",
            disabled=st.session_state["uretim_aktif"],
        ):
            st.session_state["kuyruk"] = [{
                "baslik": k_baslik,
                "mekan_dna": mekan_dna_girdi,
                "karakterler": {"CHAR_1": char1_dna, "CHAR_2": char2_dna, "CHAR_3": char3_dna},
                "sahneler": manuel_sahneler,
            }]
            st.rerun()

    # --- SEKME 3: JSON ---
    with tab_json:
        json_metni = st.text_area(
            "JSON Senaryo İçeriği (12-18 sahnelik 1-3 dk bölüm formatı)",
            height=340,
            placeholder='{\n  "baslik": "...",\n  "mekan_dna": "...",\n  "karakterler": {"CHAR_1": "...", "CHAR_2": "...", "CHAR_3": "..."},\n  "sahneler": [\n    {"sahne_no": 1, "rol": "cocuk", "metin": "...", "image_prompt": "[CHAR_1] ...", "motion_prompt": "..."}\n  ]\n}',
        )

        if st.button(
            "📥 JSON Kuyruğunu Başlat",
            type="primary",
            use_container_width=True,
            key="btn_json",
            disabled=st.session_state["uretim_aktif"],
        ):
            try:
                temiz_json = json_metni.strip()
                if temiz_json.startswith("```"):
                    temiz_json = temiz_json.strip("`").replace("json", "", 1).strip()
                veri = json.loads(temiz_json)
                if isinstance(veri, dict):
                    veri = [veri]
                if not isinstance(veri, list) or not veri:
                    st.error("Geçerli bir senaryo objesi veya listesi bulunamadı.")
                else:
                    st.session_state["kuyruk"] = veri
                    st.rerun()
            except json.JSONDecodeError as e:
                st.error(f"JSON sözdizimi hatası: {e}")

    # --- SEKME 4: GEÇMİŞ BÖLÜMLER ---
    with tab_gecmis:
        st.subheader("📚 Oluşturulan Animasyon Bölümleri")
        gecmis_listesi = gecmis_yukle()
        arama_terimi = st.text_input("🔍 Bölüm başlığı veya konuşma içinde ara...")

        filtrelenmis = [
            g for g in gecmis_listesi
            if not arama_terimi
            or arama_terimi.lower() in g.get("baslik", "").lower()
            or arama_terimi.lower() in g.get("senaryo", {}).get("dis_ses", "").lower()
            or any(arama_terimi.lower() in s.get("metin", "").lower() for s in g.get("senaryo", {}).get("sahneler", []))
        ]

        for kayit in filtrelenmis[:20]:
            sure_bilgi = f" | {kayit['sure_sn']} sn" if kayit.get("sure_sn") else ""
            with st.expander(f"🌙 {kayit['baslik']}  |  {kayit['tarih']}{sure_bilgi}"):
                sen = kayit.get("senaryo", {})
                if sen.get("sahneler"):
                    for s in sen["sahneler"]:
                        if s.get("metin"):
                            st.write(f"**Sahne {s.get('sahne_no')} ({s.get('rol', 'anlatici')}):** {s.get('metin')}")
                v_yol = kayit.get("video_yolu", "")
                if v_yol and os.path.exists(v_yol):
                    st.video(v_yol)
                if st.button(
                    "🔄 Yeniden Üret",
                    key=f"re_{kayit['id']}",
                    use_container_width=True,
                    disabled=st.session_state["uretim_aktif"],
                ):
                    st.session_state["kuyruk"] = [kayit["senaryo"]]
                    st.rerun()

# --- SAĞ PANEL ---
with col_sag:
    st.subheader("📊 Adım Adım Canlı Üretim Durumu")
    genel_durum = st.empty()
    durum_kutusu = st.empty()
    ilerleme_cubugu = st.progress(0)
    st.markdown("**İşlem Günlüğü (Canlı Log):**")
    log_alani = st.empty()
    log_alani.code("\n".join(st.session_state["loglar"][-22:]) or "Henüz üretim başlatılmadı...", language="text")

    if st.session_state.get("kuyruk"):
        kuyruk = st.session_state.pop("kuyruk")
        toplam_is = len(kuyruk)
        try:
            for idx, senaryo in enumerate(kuyruk, start=1):
                genel_durum.markdown(f"### 🎞️ Kuyruk İlerlemesi: Bölüm **{idx} / {toplam_is}**")
                is_klasoru = CIKTI_KLASORU / f"gecici_is_{idx}_{int(time.time())}"
                yeni_kayit = tek_video_uret(
                    senaryo,
                    is_klasoru,
                    aktif_ayarlar,
                    durum_kutusu,
                    ilerleme_cubugu,
                    log_alani,
                )
                st.session_state["son_kayitlar"].insert(0, yeni_kayit)
            durum_kutusu.success(f"🎉 Animasyon bölümü tamamlandı! ({toplam_is} video hazır)")
        except Exception as hata:
            durum_kutusu.error(f"❌ Hata oluştu: {hata}")
        finally:
            st.session_state["uretim_aktif"] = False
            sayfa_yenileme_korumasi(False)
            tam_bellek_temizle(comfy_modelleri_bosalt=True)

    if st.session_state["son_kayitlar"]:
        st.divider()
        st.subheader("🎥 Son Üretilen Bölümler")
        for kayit in st.session_state["son_kayitlar"][:2]:
            v_yol = kayit["video_yolu"]
            if os.path.exists(v_yol):
                st.markdown(f"#### 🌙 {kayit['baslik']}")
                st.video(v_yol)
                sosyal = kayit.get("sosyal_postlar", {})
                if sosyal:
                    with st.expander("📱 YouTube, Instagram Reels & TikTok Açıklamaları", expanded=True):
                        st.code(sosyal.get("instagram", ""), language="text")
                        st.code(sosyal.get("tiktok", ""), language="text")