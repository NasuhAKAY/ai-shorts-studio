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
    page_title="Işık ve Hakikat — AI Sinema & Animasyon Stüdyosu",
    page_icon="🎬",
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
TASLAK_KLASORU = CIKTI_KLASORU / "taslak_sahneler"
TASLAK_KLASORU.mkdir(exist_ok=True)
GECMIS_DOSYASI = CIKTI_KLASORU / "gecmis_isler.json"

# --- VARSAYILAN ÇOCUK SERİSİ KARAKTER DNA KARTLARI ---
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
    "Otomatik (Senaryo / Prompt Stiline Uyum Sağla)": {
        "kalkan_varsayilan": False,
        "wan_shift": 6.2,
        "dna": "masterpiece, cinematic lighting, shallow depth of field, high detail, vertical 9:16, 8k",
        "motion_dna": "Smooth cinematic camera movement, natural realistic motion, fluid physics, no morphing",
        "negatif": (
            "deformed hands, extra fingers, fused fingers, cross-eyed, melting face, morphing, "
            "distorted anatomy, watermark, text, blurry, low quality, ugly"
        ),
        "wan_negatif": (
            "deformed hands, extra fingers, melting face, morphing, static frozen pose, jerky motion, "
            "distorted geometry, blurry, watermark, text, ugly, flickering"
        ),
    },
    "Fotogerçekçi Sinema (ARRI Alexa 85mm / Gerçek İnsan & Mekan)": {
        "kalkan_varsayilan": False,
        "wan_shift": 6.0,
        "dna": (
            "Photorealistic live-action cinema film still, shot on ARRI Alexa Mini LF with 85mm f/1.4 prime lens, "
            "natural skin texture and pores, authentic fabric weave, moody volumetric cinematic lighting, "
            "subtle natural film grain, 100% real-world physics, zero CGI, vertical 9:16, 8k"
        ),
        "motion_dna": (
            "Subtle natural human micro-expressions, natural breathing and blinking, wind moving hair and coat, "
            "smooth cinematic Steadicam dolly movement, 100% real-world physics, no morphing"
        ),
        "negatif": (
            "cartoon, anime, 3d render, CGI, pixar, illustration, painting, plastic skin, deformed hands, "
            "extra fingers, uncanny face, morphing, floating objects, blurry, watermark, text, ugly"
        ),
        "wan_negatif": (
            "cartoon, anime, 3d CGI, deformed hands, extra fingers, melting face, morphing, "
            "jerky motion, blurry, watermark, text, flickering"
        ),
    },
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
    "Sinematik Çözülme (Dissolve — Fotogerçekçi Film İçin İdeal)": [("dissolve", 0.60)],
    "Pürüzsüz Yana Kaydırma (Smooth Slide)": [("smoothleft", 0.55)],
    "Dairesel Masal Açılışı (Circle Open)": [("circleopen", 0.60)],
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
                e.returnValue = 'Video üretimi devam ediyor! Sayfayı yenilerseniz işlem yarıda kesilecek.';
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
    return temiz[:55] or "ai_sinema_bolum"


def prompttan_sure_cikar(prompt_metni, varsayilan_sn=60):
    """Kullanicinin promptundan '30 saniyelik', '45 sn', '2 dakikalik' gibi sure talebini otomatik okur."""
    dk_eslesme = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:dakika|dk)\w*", prompt_metni, flags=re.IGNORECASE)
    if dk_eslesme:
        deger = float(dk_eslesme.group(1).replace(",", "."))
        return max(10, min(180, int(deger * 60)))

    sn_eslesme = re.search(r"(\d+)\s*(?:saniye|sn)\w*", prompt_metni, flags=re.IGNORECASE)
    if sn_eslesme:
        deger = int(sn_eslesme.group(1))
        return max(6, min(180, deger))

    return varsayilan_sn


def karakter_ve_mekan_enjekte_et(prompt_metni, karakterler_sozlugu, mekan_dna):
    sonuc = prompt_metni
    if karakterler_sozlugu:
        for etiket, dna_tanimi in karakterler_sozlugu.items():
            if not dna_tanimi or not str(dna_tanimi).strip():
                continue
            temiz_etiket = etiket.strip("[]")
            kalip = re.compile(rf"\[?{re.escape(temiz_etiket)}\]?", flags=re.IGNORECASE)
            if kalip.search(sonuc):
                sonuc = kalip.sub(f"({str(dna_tanimi).strip()})", sonuc)

    if mekan_dna and str(mekan_dna).strip():
        mekan_kalip = re.compile(r"\[?MEKAN\]?", flags=re.IGNORECASE)
        if mekan_kalip.search(sonuc):
            sonuc = mekan_kalip.sub(f"({str(mekan_dna).strip()})", sonuc)
        else:
            sonuc = f"{sonuc.strip(' ,')}, set in {str(mekan_dna).strip()}"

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
    Aşağıdaki kısa film / sinematik video (YouTube Shorts / Instagram Reels / TikTok) için izleyici etkileşimi yüksek Türkçe paylaşım açıklamaları hazırla.
    Video Başlığı: "{baslik}"
    İçerik Özeti: "{tum_metin[:1200]}"

    KURALLAR:
    1. Instagram Reels açıklaması: İzleyiciyi durduran 1 çarpıcı giriş cümlesi, 2 cümlelik atmosferik/anlamlı özet, samimi bir soru ve 10-12 ilgili Türkçe/İngilizce hashtag.
    2. TikTok / YouTube Shorts açıklaması: Kısa, merak uyandıran 1-2 cümle ve keşfet etiketleri.

    Yanıtı SADECE aşağıdaki JSON formatında ver:
    {{
        "instagram": "Instagram Reels açıklama metni ve hashtagler...",
        "tiktok": "TikTok açıklama metni ve hashtagler..."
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
            "instagram": f"{baslik}\n\n{tum_metin}\n\nDüşüncelerini yorumlarda paylaş!\n\n#sinema #kisafilm #reels #kesfet #aiart",
            "tiktok": f"{baslik} #sinema #kisafilm #kesfet #fyp",
            "hata": str(e),
        }


def ollama_serbest_yonetmen_uret(kullanici_promptu, hedef_sure_sn=30, seslendirme_modu="Otomatik (Prompta Göre Karar Ver)"):
    """
    Kullanicinin verdigi herhangi bir yaratici prompta gore (fotogercekci sinema, anime, Pixar, doga vb.)
    karakter DNA'si, mekan DNA'si, sureye uygun sahne sayisi ve kamera hareketlerini sifirdan uretir.
    """
    hedef_sahne_sayisi = max(3, min(18, round(hedef_sure_sn / 5.5)))

    if seslendirme_modu == "Sessiz Sinematik (Sadece Görsel + Fon Müziği)":
        ses_talimati = (
            "SESSİZ SİNEMATİK MOD: Videoda konuşma veya dış ses olmayacak! "
            "Tüm sahnelerde `metin` alanını boş string (`\"\"`) bırak ve `rol` alanını `\"sessiz\"` yap."
        )
    elif seslendirme_modu == "Dış Ses / Diyalog Olsun":
        ses_talimati = (
            f"SESLENDİRMELİ MOD: Toplam video süresi yaklaşık {hedef_sure_sn} saniye olacak şekilde "
            f"her sahneye atmosferik, akıcı Türkçe dış ses veya diyalog (`metin`, sahne başı 8-14 kelime) yaz."
        )
    else:
        ses_talimati = (
            f"OTOMATİK SES KARARI: Kullanıcının promptunda bir hikâye, anlatım veya konuşma isteniyorsa "
            f"yaklaşık {hedef_sure_sn} saniyeye sığacak Türkçe `metin` yaz. "
            f"Eğer kullanıcı sadece görsel/atmosferik bir sahne tarif etmişse (ör. 'Karlı Paris'te yürüyen kadın sinematik video'), "
            f"zorlama konuşma uydurma ve `metin` alanını boş (`\"\"`), `rol` alanını `\"sessiz\"` bırak!"
        )

    prompt = f"""
    Sen dünya çapında ödüllü bir sinema yönetmeni, görüntü yönetmeni (DOP) ve AI video prodüksiyon uzmanısın.
    Görevin, kullanıcının verdiği aşağıdaki komutu (promptu) HİÇ SAPMADAN, birebir onun istediği atmosfer, etnik köken, yaş, kıyafet, mekân, görsel stil ve süreye göre eksiksiz bir sahne planına dönüştürmektir.

    KULLANICI KOMUTU (PROMPT):
    "{kullanici_promptu}"

    HEDEF SÜRE VE SAHNE PLANI:
    - Hedef Video Süresi: {hedef_sure_sn} saniye
    - Üretilecek Sahne Sayısı: Tam {hedef_sahne_sayisi} sahne (her sahne ortalama ~5-6 saniye sürecek şekilde kurgulanmalı)
    - {ses_talimati}

    ZORUNLU YÖNETMENLİK KURALLARI:
    1. KARAKTER YARATMA & SABİTLEME (CHARACTER DNA):
       - Kullanıcının istediği karakteri (yaş, etnik köken, yüz hatları, saç rengi/modeli, vücut yapısı, kıyafet dokusu ve renkleri) çok detaylı biçimde İngilizce olarak `karakterler` -> `CHAR_1` (ve varsa `CHAR_2`) altında tanımla.
       - Kullanıcının "sen belirle" dediği tüm fiziksel özellikleri (yüz, saç, vücut, kıyafet) sen en estetik ve gerçekçi biçimde yarat.
       - Her sahnenin `image_prompt` metninde bu karakter geçiyorsa mutlaka `[CHAR_1]` etiketini kullan ki tüm sahnelerde aynı yüz ve kıyafet korunsun!
    2. MEKÂN & IŞIK SÜREKLİLİĞİ (`mekan_dna`):
       - Kullanıcının tarif ettiği ortamı, hava durumunu, saat dilimini ve ışık atmosferini (ör. karlı Paris, mavi alacakaranlık, sokak lambaları) İngilizce olarak `mekan_dna` alanına yaz ve sahnelerde `[MEKAN]` etiketini kullan.
    3. STİL SADAKATİ:
       - Kullanıcı "fotogerçekçi / sinematik" dediyse `image_prompt` ve `stil_ipucu` mutlaka gerçek sinema kamerası (ARRI Alexa, 50mm/85mm lens, natural skin texture, photorealistic) dilinde olsun; ASLA çizgi film veya 3D render kelimesi kullanma!
       - Kullanıcı "animasyon / Pixar / anime" dediyse o stile uygun terimler kullan.
    4. SİNEMATİK SAHNE AKIŞI ({hedef_sahne_sayisi} SAHNE):
       - Sahne 1: Etkileyici açılış planı (Establishing / Medium shot — ortam ve karakter tanıtımı).
       - Orta Sahneler: Farklı kamera açılarıyla (Over-the-shoulder, Close-up yüz detayı, Tracking side walk, Low-angle) kesintisiz görsel akış.
       - Son Sahne: Duygusal ve estetik kapanış planı (Close-up bakış veya geniş açı uzaklaşma).
    5. WAN 2.1 HAREKET PROMPTLARI (`motion_prompt`):
       - Her sahnede sadece TEK bir akıcı fiziksel hareket ve kamera hareketi yaz (ör: "Soft snowflakes falling, woman slowly turning her head toward camera with a subtle gentle expression, wind softly moving her hair, smooth Steadicam tracking shot").

    Yanıtı SADECE geçerli JSON formatında ver:
    {{
        "baslik": "Prompta uygun kısa ve etkileyici Türkçe başlık",
        "hedef_sure_sn": {hedef_sure_sn},
        "onerilen_stil": "fotogercekci",
        "mekan_dna": "Detailed English description of the exact location, weather, lighting and color palette",
        "karakterler": {{
            "CHAR_1": "Detailed English physical appearance, ethnicity, face, hair, body build, and exact outfit of the main character"
        }},
        "sahneler": [
            {{
                "sahne_no": 1,
                "rol": "sessiz",
                "metin": "",
                "image_prompt": "Cinematic medium shot of [CHAR_1] in [MEKAN], shot on ARRI Alexa 85mm lens, photorealistic...",
                "motion_prompt": "Gentle snow falling, subtle natural breathing and hair movement in breeze, slow Steadicam push-in"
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
            "options": {"num_ctx": 8192, "num_predict": 4096, "temperature": 0.65},
        },
        timeout=360,
    )
    res.raise_for_status()
    ham = res.json()["response"].strip()
    if ham.startswith("```"):
        ham = ham.strip("`").replace("json", "", 1).strip()
    veri = json.loads(ham)
    veri["hedef_sure_sn"] = hedef_sure_sn
    return veri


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


def sessiz_ana_ses_olustur(cikis_wav, toplam_sn):
    """Konusma olmayan sinematik videolar icin tam sureli temiz ses kanali olusturur."""
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
            "-t", f"{toplam_sn:.3f}", str(cikis_wav),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )


def sahne_sesleri_uret(senaryo, is_klasoru, ayarlar, log_ekle):
    sahneler = senaryo["sahneler"]
    n_sahne = max(len(sahneler), 1)
    hedef_toplam_sn = float(senaryo.get("hedef_sure_sn", ayarlar.get("varsayilan_hedef_sn", 30)))
    if ayarlar.get("sadece_ilk_sahne_test"):
        hedef_toplam_sn = min(hedef_toplam_sn, 6.0)

    sahne_metinleri_var = any(
        s.get("metin", "").strip() and s.get("rol", "").lower() != "sessiz"
        for s in sahneler
    )
    eski_dis_ses = senaryo.get("dis_ses", "").strip()

    ses_wav = is_klasoru / "ses.wav"

    # 1. DURUM: SESSİZ SİNEMATİK VİDEO (Konuşma yok, sadece görüntü + fon müziği)
    if not sahne_metinleri_var and not eski_dis_ses:
        sessiz_ana_ses_olustur(ses_wav, hedef_toplam_sn)
        sahne_basi_sure = hedef_toplam_sn / n_sahne
        sahne_sureleri = [sahne_basi_sure for _ in sahneler]
        log_ekle(f"[OK] Sessiz sinematik kurgu modu: {n_sahne} sahne, toplam {hedef_toplam_sn:.1f} sn.")
        return ses_wav, hedef_toplam_sn, sahne_sureleri, "", False

    # 2. DURUM: SAHNE BAZLI KONUŞMA / DIŞ SES VAR
    if sahne_metinleri_var:
        parca_wavlar = []
        sahne_sureleri = []
        tum_metin_parcalari = []

        for idx, s in enumerate(sahneler, start=1):
            metin = s.get("metin", "").strip()
            rol = s.get("rol", "anlatici").lower().strip()
            parca_wav = is_klasoru / f"s_{idx}.wav"

            if not metin or rol == "sessiz":
                bos_sure = max(3.5, hedef_toplam_sn / n_sahne)
                sessiz_ana_ses_olustur(parca_wav, bos_sure)
                sahne_sureleri.append(bos_sure)
                parca_wavlar.append(parca_wav)
                continue

            tum_metin_parcalari.append(metin)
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

            asyncio.run(_edge_tts_kaydet(metin, sanatci, hiz, perde, str(gecici_mp3)))
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(gecici_mp3), "-ar", "44100", "-ac", "1", str(ham_wav)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
            )
            gecici_mp3.unlink(missing_ok=True)
            sessiz_nefes_payi_ekle(ham_wav, parca_wav, 0.40)
            ham_wav.unlink(missing_ok=True)

            sure = librosa.get_duration(path=str(parca_wav))
            sahne_sureleri.append(sure)
            parca_wavlar.append(parca_wav)

        ham_toplam = sum(sahne_sureleri)
        if not ayarlar.get("sadece_ilk_sahne_test") and ham_toplam < hedef_toplam_sn:
            eksik_sure = hedef_toplam_sn - ham_toplam
            sahne_basi_ek = eksik_sure / n_sahne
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

        toplam_ses_suresi = min(librosa.get_duration(path=str(ses_wav)), 180.0)
        tam_metin = " ".join(tum_metin_parcalari)
        return ses_wav, toplam_ses_suresi, sahne_sureleri, tam_metin, True

    # 3. DURUM: ESKİ TEK PARÇA DIŞ SES FORMATI
    gecici_mp3 = is_klasoru / "gecici.mp3"
    ham_wav = is_klasoru / "gecici_ham.wav"
    asyncio.run(_edge_tts_kaydet(eski_dis_ses, ayarlar["ses_sanatcisi"], ayarlar["ses_hizi"], "+0Hz", str(gecici_mp3)))
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(gecici_mp3), "-ar", "44100", "-ac", "1", str(ham_wav)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    gecici_mp3.unlink(missing_ok=True)
    ham_sure = librosa.get_duration(path=str(ham_wav))
    if not ayarlar.get("sadece_ilk_sahne_test") and ham_sure < hedef_toplam_sn:
        sessiz_nefes_payi_ekle(ham_wav, ses_wav, hedef_toplam_sn - ham_sure)
        ham_wav.unlink(missing_ok=True)
    else:
        shutil.move(str(ham_wav), str(ses_wav))

    toplam_ses_suresi = min(librosa.get_duration(path=str(ses_wav)), 180.0)
    sahne_sureleri = [toplam_ses_suresi / n_sahne for _ in sahneler]
    return ses_wav, toplam_ses_suresi, sahne_sureleri, eski_dis_ses, True


def stil_otomatik_sec(senaryo, secili_stil_adi):
    """Kullanici 'Otomatik' sectiyse senaryo icerigine gore Fotogercekci veya Pixar stilini secer."""
    if secili_stil_adi != "Otomatik (Senaryo / Prompt Stiline Uyum Sağla)":
        return GORSEL_STILLERI[secili_stil_adi], secili_stil_adi

    birlesik_metin = json.dumps(senaryo, ensure_ascii=False).lower()
    if any(k in birlesik_metin for k in ["pixar", "3d animated", "disney", "cartoon", "anime", "ghibli"]):
        if "ghibli" in birlesik_metin or "anime" in birlesik_metin:
            ad = "Ghibli / Sulu Boya Masal Dünyası"
        else:
            ad = "Pixar 3D Çocuk Animasyonu (Sıcak & Neşeli)"
    elif any(k in birlesik_metin for k in ["kubrick", "symmetrical one-point"]):
        ad = "Stanley Kubrick Yönetmenlik (İnsansız Mekân Belgesel)"
    else:
        ad = "Fotogerçekçi Sinema (ARRI Alexa 85mm / Gerçek İnsan & Mekan)"

    return GORSEL_STILLERI[ad], ad


def tek_video_uret(senaryo, is_klasoru, ayarlar, durum_kutusu, ilerleme_cubugu, log_alani):
    is_klasoru.mkdir(parents=True, exist_ok=True)
    baslik = senaryo.get("baslik", "AI Sinematik Kısa Film")
    karakterler_sozlugu = senaryo.get("karakterler", {})
    mekan_dna = senaryo.get("mekan_dna", "")

    calisma_senaryosu = json.loads(json.dumps(senaryo))
    if ayarlar.get("sadece_ilk_sahne_test"):
        calisma_senaryosu["sahneler"] = calisma_senaryosu["sahneler"][:1]
        baslik = f"[TEST-1-SAHNE] {baslik}"

    bolum_taslak_dir = TASLAK_KLASORU / dosya_adi_temizle(baslik)
    bolum_taslak_dir.mkdir(parents=True, exist_ok=True)

    sahneler = calisma_senaryosu["sahneler"]

    def log_ekle(mesaj):
        zaman = datetime.now().strftime("%H:%M:%S")
        st.session_state["loglar"].append(f"[{zaman}] {mesaj}")
        log_alani.code("\n".join(st.session_state["loglar"][-22:]), language="text")

    try:
        stil_bilgi, etkin_stil_adi = stil_otomatik_sec(calisma_senaryosu, ayarlar["stil_adi"])

        # 1. ADIM: SESLENDİRME VEYA SESSİZ SİNEMATİK SÜRE PLANI
        durum_kutusu.info(f"🎙️ **[1/5] Ses & Zamanlama Planlanıyor:** {baslik}")
        ilerleme_cubugu.progress(6)
        log_ekle(f"Başlıyor: {baslik} | Etkin Stil: {etkin_stil_adi} | Sahne: {len(sahneler)}")

        ses_wav, ses_suresi, hedef_sahne_sureleri, tam_metin, konusma_var = sahne_sesleri_uret(
            calisma_senaryosu, is_klasoru, ayarlar, log_ekle
        )
        log_ekle(f"[OK] Zamanlama hazır. Toplam Süre: {ses_suresi:.2f} sn | Konuşma: {'Var' if konusma_var else 'Yok (Sessiz Sinematik)'}")

        # 2. ADIM: ALTYAZI ÜRETİMİ (Sadece konuşma varsa)
        altyazi_yolu = None
        if konusma_var and tam_metin.strip():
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
        else:
            log_ekle("[ATLANDI] Konuşma metni olmadığı için altyazı katmanı eklenmedi.")

        # 3. ADIM: COMFYUI SAHNE ÜRETİMİ (CHECKPOINT / RESUME + GPU SOĞUMA)
        with open("workflow_api.json", "r", encoding="utf-8") as f:
            sablon = json.load(f)

        dna_metni = stil_bilgi["dna"]
        motion_dna = stil_bilgi["motion_dna"]
        negatif_ek = stil_bilgi["negatif"]
        wan_negatif_ek = stil_bilgi.get("wan_negatif", negatif_ek)
        wan_shift = stil_bilgi.get("wan_shift", 6.2)
        wan_kare_sayisi = ayarlar.get("wan_kare_sayisi", 81)
        checkpoint_aktif = ayarlar.get("checkpoint_aktif", True)

        video_dosyalari = []
        ortak_seed = random.randint(100000, 999999)
        toplam_sahne = len(sahneler)

        for idx, sahne in enumerate(sahneler, start=1):
            ilerleme = 15 + int((idx - 1) / toplam_sahne * 68)
            ilerleme_cubugu.progress(ilerleme)

            kalici_sahne_yolu = (bolum_taslak_dir / f"sahne_{idx}.mp4").resolve()

            if checkpoint_aktif and kalici_sahne_yolu.exists() and kalici_sahne_yolu.stat().st_size > 100_000:
                video_dosyalari.append(str(kalici_sahne_yolu))
                log_ekle(f"[ATLANDI - MEVCUT] Sahne {idx}/{toplam_sahne} taslaklardan yüklendi ({kalici_sahne_yolu.name}).")
                continue

            if not comfyui_durum_kontrol():
                raise RuntimeError("ComfyUI sunucusu (127.0.0.1:8188) kapalı görünüyor! Önce ComfyUI'yi başlatın.")

            durum_kutusu.info(f"🎬 **[3/5] ComfyUI Sahne {idx}/{toplam_sahne} Üretiliyor ({wan_kare_sayisi} kare)...**")

            karakterli_prompt = karakter_ve_mekan_enjekte_et(
                sahne["image_prompt"], karakterler_sozlugu, mekan_dna
            )
            temiz_img_prompt = prompt_gercekcilik_filtrele(karakterli_prompt, ayarlar["gercekcilik_kalkani"])
            pozitif_prompt = f"{temiz_img_prompt}, {dna_metni}".strip(" ,") if dna_metni else temiz_img_prompt

            rol = sahne.get("rol", "sessiz").lower().strip()
            konusma_mimigi = (
                "character speaking warmly with expressive animated facial expressions and gentle lip movement, "
                if rol in ("cocuk", "yasli", "kadin", "erkek") and sahne.get("metin", "").strip()
                else ""
            )
            ham_motion = sahne.get("motion_prompt", "Smooth cinematic camera push-in, natural subtle movement")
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
                    shutil.copy2(kaynak_yol, kalici_sahne_yolu)
                    video_dosyalari.append(str(kalici_sahne_yolu))
                    log_ekle(f"[OK] Sahne {idx}/{toplam_sahne} kalıcı kaydedildi ({gecen_sn} sn).")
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

            if idx < toplam_sahne:
                tam_bellek_temizle(comfy_modelleri_bosalt=False)
                time.sleep(4)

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

            carpan = min(1.25, max(1.0, hedef_s / ham_s))
            oynatma_s = ham_s * carpan
            bekleme_s = max(0.0, hedef_s - oynatma_s)
            toplam_sahne_s = oynatma_s + bekleme_s
            senkron_sureler.append(toplam_sahne_s)

            if "Optik Akış" in kare_enterpolasyon:
                fps_filtresi = "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1"
            else:
                fps_filtresi = "fps=30"

            tpad_ek = f",tpad=stop_mode=clone:stop_duration={bekleme_s:.3f}" if bekleme_s > 0.02 else ""

            filtre_parcalari.append(
                f"[{i}:v]scale=1080:1920:flags=lanczos,setpts={carpan:.4f}*PTS,{fps_filtresi}{tpad_ek},"
                f"eq=contrast=1.04:saturation=1.06,format=yuv420p[v{i}];"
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

        if altyazi_yolu and os.path.exists(altyazi_yolu):
            altyazi_ffmpeg_yol = str(altyazi_yolu).replace("\\", "/")
            if ayarlar["altyazi_stili"] == "Karaoke (Altın Sarısı Vurgulu .ass)":
                altyazi_filtresi = f",ass='{altyazi_ffmpeg_yol}'"
            else:
                altyazi_filtresi = (
                    f",subtitles='{altyazi_ffmpeg_yol}':force_style='Alignment=2,MarginV=80,FontName=Arial,FontSize=15,"
                    f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1'"
                )
        else:
            altyazi_filtresi = ""

        filtre_parcalari.append(f"{giris_etiketi}null{altyazi_filtresi}[vfinal]")
        filter_complex = "".join(filtre_parcalari)

        zaman_damgasi = datetime.now().strftime("%Y%m%d_%H%M%S")
        final_dosya = CIKTI_KLASORU / f"{dosya_adi_temizle(baslik)}_{zaman_damgasi}.mp4"

        # Sessiz videolarda fon muzigi varsa sesi daha belirgin (%25) yap
        fon_aktif = (ayarlar["fon_muzik_aktif"] or not konusma_var) and os.path.exists(ARKA_PLAN_MUZIK)
        if fon_aktif:
            ses_index = n
            muzik_index = n + 1
            vol = (ayarlar["fon_muzik_seviye"] / 100.0) if konusma_var else 0.25
            filter_complex += f";[{muzik_index}:a]volume={vol:.2f}[bg];[{ses_index}:a][bg]amix=inputs=2:duration=first[afinal]"
            komut = (
                ["ffmpeg", "-y", "-threads", "0"]
                + girdiler
                + ["-i", str(ses_wav), "-stream_loop", "-1", "-i", ARKA_PLAN_MUZIK]
                + [
                    "-filter_complex", filter_complex,
                    "-map", "[vfinal]", "-map", "[afinal]",
                    "-t", "180.00",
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
                    "-t", "180.00",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p", "-shortest",
                    str(final_dosya),
                ]
            )

        subprocess.run(komut, check=True)
        final_sure = video_suresi_al(final_dosya)
        log_ekle(f"[OK] Final video render edildi: {final_dosya.name} (Süre: {final_sure:.1f} sn)")

        # 5. ADIM: PAYLAŞIM METİNLERİ
        durum_kutusu.info("📱 **[5/5] YouTube, Instagram Reels & TikTok Açıklamaları Oluşturuluyor...**")
        ilerleme_cubugu.progress(95)
        ozet_metin = tam_metin if tam_metin.strip() else json.dumps(calisma_senaryosu.get("karakterler", {}), ensure_ascii=False)
        sosyal_postlar = sosyal_medya_metni_uret(baslik, ozet_metin)
        log_ekle("[OK] Sosyal medya açıklamaları hazırlandı.")

        gecmis_kayit = {
            "id": zaman_damgasi,
            "tarih": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "baslik": baslik,
            "sure_sn": round(final_sure, 1),
            "video_yolu": str(final_dosya),
            "stil": etkin_stil_adi,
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

st.title("🎬 Işık ve Hakikat — AI Sinema & Animasyon Stüdyosu")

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
    st.subheader("🎨 Görsel Stil & Kalite")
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
    )

    gecis_efekti = st.selectbox(
        "Sinematik Sahne Geçişi",
        list(GECIS_PRESETLERI.keys()),
        index=0,
    )

    wan_kare_secimi = st.selectbox(
        "Sahne Başı Kare Uzunluğu (Wan 2.1)",
        [
            "81 Kare (~5.1 sn ham klip — Sinematik Akıcı)",
            "65 Kare (~4.1 sn ham klip — Dengeli Hız)",
            "49 Kare (~3.1 sn ham klip — Hızlı Render)",
        ],
        index=0,
    )
    wan_kare_sayisi = int(wan_kare_secimi.split()[0])

    checkpoint_aktif = st.checkbox(
        "♻️ Kaldığı Sahneden Devam Et (Checkpoint Koruması)",
        value=True,
    )

    kalkan_varsayilan = GORSEL_STILLERI[stil_adi]["kalkan_varsayilan"]
    gercekcilik_kalkani = st.checkbox(
        "🛡️ İnsansız Mekân Kalkanı (Sadece Kubrick Belgesel İçin)",
        value=kalkan_varsayilan,
    )

    sadece_ilk_sahne_test = st.checkbox(
        "⚡ Hızlı Tek Sahne Testi",
        value=False,
    )

    st.divider()
    st.subheader("🎙️ Ses & Altyazı Ayarları")
    coklu_ses_aktif = st.checkbox(
        "🎭 Çoklu Karakter Seslendirmesi (Rol Bazlı Otomatik Ses)",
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
    "checkpoint_aktif": checkpoint_aktif,
    "gercekcilik_kalkani": gercekcilik_kalkani,
    "sadece_ilk_sahne_test": sadece_ilk_sahne_test,
    "coklu_ses_aktif": coklu_ses_aktif,
    "ses_sanatcisi": ses_sanatcisi,
    "ses_hizi": ses_hizi,
    "altyazi_stili": altyazi_stili,
    "fon_muzik_aktif": fon_muzik_aktif,
    "fon_muzik_seviye": fon_muzik_seviye,
    "varsayilan_hedef_sn": 30,
}

col_sol, col_sag = st.columns([1.3, 1])

with col_sol:
    tab_ollama, tab_json, tab_seri, tab_gecmis = st.tabs([
        "🤖 1. Prompt ile Yönetmen (Ollama)",
        "📋 2. JSON Senaryo",
        "🌙 3. Manuel Sahne Editörü",
        "📚 4. Geçmiş Videolar",
    ])

    # --- SEKME 1: SERBEST PROMPT ODAKLI OLLAMA YÖNETMEN ---
    with tab_ollama:
        st.markdown("**İstediğiniz sahneyi, karakteri, stili ve süreyi doğrudan yazın; Ollama sıfırdan kurgulasın:**")
        kullanici_promptu = st.text_area(
            "Yönetmen Komutu (Prompt)",
            height=130,
            value=(
                "Karlı Paris'te, alacakaranlığın maviye büründüğü bir ortamda, fotogerçekçi 30 saniyelik sinematik bir video oluşturun. "
                "Herhangi bir kadın yarat, yüzünü, saçını, vücudunu ve kıyafetini sen belirle. Etnik Köken Orta asyalı olsun."
            ),
        )

        c_p1, c_p2 = st.columns(2)
        with c_p1:
            varsayilan_sure_secim = st.number_input(
                "Varsayılan Hedef Süre (Saniye — Promptta yazmıyorsa kullanılır)",
                min_value=10,
                max_value=180,
                value=30,
                step=5,
            )
        with c_p2:
            seslendirme_modu = st.selectbox(
                "Seslendirme / Anlatım Tercihi",
                [
                    "Otomatik (Prompta Göre Karar Ver)",
                    "Sessiz Sinematik (Sadece Görsel + Fon Müziği)",
                    "Dış Ses / Diyalog Olsun",
                ],
                index=0,
            )

        algilanan_sure = prompttan_sure_cikar(kullanici_promptu, varsayilan_sure_secim)
        tahmini_sahne = max(3, min(18, round(algilanan_sure / 5.5)))
        st.caption(f"🎯 Algılanan Hedef Süre: **{algilanan_sure} saniye** (~{tahmini_sahne} sinematik plan)")

        if st.button(
            "🎬 Promptu Senaryolaştır ve Videoyu Üret",
            type="primary",
            use_container_width=True,
            key="btn_ollama",
            disabled=st.session_state["uretim_aktif"],
        ):
            with st.spinner("Ollama karakter DNA'sını, mekân ışığını ve kamera planlarını oluşturuyor..."):
                senaryo_veri = ollama_serbest_yonetmen_uret(
                    kullanici_promptu,
                    hedef_sure_sn=algilanan_sure,
                    seslendirme_modu=seslendirme_modu,
                )
                st.session_state["son_ollama_senaryo"] = senaryo_veri
                st.session_state["kuyruk"] = [senaryo_veri]
                st.rerun()

        if st.session_state.get("son_ollama_senaryo"):
            with st.expander("🔍 Ollama'nın Ürettiği Son Senaryo & Karakter DNA'sı", expanded=False):
                st.json(st.session_state["son_ollama_senaryo"])

    # --- SEKME 2: JSON ---
    with tab_json:
        json_metni = st.text_area(
            "JSON Senaryo İçeriği (Tekli veya Çoklu Liste)",
            height=340,
            placeholder='{\n  "baslik": "...",\n  "hedef_sure_sn": 30,\n  "mekan_dna": "...",\n  "karakterler": {"CHAR_1": "..."},\n  "sahneler": [\n    {"sahne_no": 1, "rol": "sessiz", "metin": "", "image_prompt": "[CHAR_1] ...", "motion_prompt": "..."}\n  ]\n}',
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

    # --- SEKME 3: MANUEL EDİTÖR ---
    with tab_seri:
        k_baslik = st.text_input("Video Başlığı", value="Ömer ve Pamuk'un Şükür Bahçesi")
        manuel_hedef_sn = st.number_input("Hedef Süre (Saniye)", min_value=10, max_value=180, value=60, step=5)
        mekan_dna_girdi = st.text_input(
            "🏛️ Sabit Mekân & Işık Kilidi ([MEKAN])",
            value=VARSAYILAN_MEKAN_DNA,
        )

        c_dna1, c_dna2, c_dna3 = st.columns(3)
        with c_dna1:
            char1_dna = st.text_area("Karakter 1 [CHAR_1]", height=100, value=VARSAYILAN_KARAKTERLER["CHAR_1"])
        with c_dna2:
            char2_dna = st.text_area("Karakter 2 [CHAR_2]", height=100, value=VARSAYILAN_KARAKTERLER["CHAR_2"])
        with c_dna3:
            char3_dna = st.text_area("Karakter 3 [CHAR_3]", height=100, value=VARSAYILAN_KARAKTERLER["CHAR_3"])

        sahne_sayisi_manuel = st.slider("Manuel Sahne Sayısı", 3, 18, 6)
        manuel_sahneler = []
        for i in range(sahne_sayisi_manuel):
            with st.expander(f"Sahne {i+1}", expanded=(i < 2)):
                s_rol = st.selectbox("Ses Rolü", ["sessiz"] + list(SES_ROLLERI.keys()), index=0, key=f"rol_{i}")
                s_metin = st.text_input("Türkçe Konuşma / Anlatım (Boş bırakılırsa sessiz sinematik)", value="", key=f"metin_{i}")
                s_img = st.text_input(
                    "Görsel Kompozisyon ([CHAR_1/2/3] ve [MEKAN] kullan)",
                    value="Medium cinematic shot of [CHAR_1] in [MEKAN]",
                    key=f"k_img_{i}",
                )
                s_mot = st.text_input(
                    "Kamera & Hareket",
                    value="Subtle natural movement, smooth Steadicam camera push-in",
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
            "🚀 Manuel Videoyu Üret",
            type="primary",
            use_container_width=True,
            key="btn_seri",
            disabled=st.session_state["uretim_aktif"],
        ):
            st.session_state["kuyruk"] = [{
                "baslik": k_baslik,
                "hedef_sure_sn": manuel_hedef_sn,
                "mekan_dna": mekan_dna_girdi,
                "karakterler": {"CHAR_1": char1_dna, "CHAR_2": char2_dna, "CHAR_3": char3_dna},
                "sahneler": manuel_sahneler,
            }]
            st.rerun()

    # --- SEKME 4: GEÇMİŞ VİDEOLAR ---
    with tab_gecmis:
        st.subheader("📚 Oluşturulan Videolar")
        gecmis_listesi = gecmis_yukle()
        arama_terimi = st.text_input("🔍 Başlık veya metin içinde ara...")

        filtrelenmis = [
            g for g in gecmis_listesi
            if not arama_terimi
            or arama_terimi.lower() in g.get("baslik", "").lower()
            or arama_terimi.lower() in g.get("senaryo", {}).get("dis_ses", "").lower()
            or any(arama_terimi.lower() in s.get("metin", "").lower() for s in g.get("senaryo", {}).get("sahneler", []))
        ]

        for kayit in filtrelenmis[:20]:
            sure_bilgi = f" | {kayit['sure_sn']} sn" if kayit.get("sure_sn") else ""
            with st.expander(f"🎬 {kayit['baslik']}  |  {kayit['tarih']}{sure_bilgi}"):
                sen = kayit.get("senaryo", {})
                if sen.get("karakterler"):
                    st.json(sen["karakterler"])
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
                genel_durum.markdown(f"### 🎞️ Kuyruk İlerlemesi: Video **{idx} / {toplam_is}**")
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
            durum_kutusu.success(f"🎉 Video üretimi tamamlandı! ({toplam_is} video hazır)")
        except Exception as hata:
            durum_kutusu.error(f"❌ Hata oluştu: {hata}")
        finally:
            st.session_state["uretim_aktif"] = False
            sayfa_yenileme_korumasi(False)
            tam_bellek_temizle(comfy_modelleri_bosalt=True)

    if st.session_state["son_kayitlar"]:
        st.divider()
        st.subheader("🎥 Son Üretilen Videolar")
        for kayit in st.session_state["son_kayitlar"][:2]:
            v_yol = kayit["video_yolu"]
            if os.path.exists(v_yol):
                st.markdown(f"#### 🎬 {kayit['baslik']}")
                st.video(v_yol)
                sosyal = kayit.get("sosyal_postlar", {})
                if sosyal:
                    with st.expander("📱 YouTube, Instagram Reels & TikTok Açıklamaları", expanded=True):
                        st.code(sosyal.get("instagram", ""), language="text")
                        st.code(sosyal.get("tiktok", ""), language="text")