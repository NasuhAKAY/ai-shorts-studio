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
    page_title="Shorts Fabrikası — Yerel AI Stüdyo",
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
GECMIS_DOSYASI = CIKTI_KLASORU / "gecmis_isler.json"

GORSEL_STILLERI = {
    "Gerçekçi Sinematik (Cami & Manevi)": {
        "dna": (
            "Shot on ARRI Alexa 35mm cinema camera, natural real-world physics and gravity, "
            "inside and around a historic Ottoman stone mosque at dawn, warm golden sunrise rays "
            "filtering through arched stained-glass windows, authentic textures, Kodak Portra color grading, "
            "hyper-realistic, photorealistic, vertical 9:16, 8k"
        ),
        "motion_dna": (
            "Continuous fluid 24fps cinema camera tracking shot, natural realistic physics, "
            "gentle dust motes drifting in sunbeams, natural water ripples, smooth unbroken motion"
        ),
        "negatif": (
            "cartoon, anime, 3d render, illustration, painting, CGI, floating objects, levitating, "
            "impossible physics, surreal, distorted geometry, morphing, jerky motion, blurry, watermark, text, ugly"
        ),
    },
    "3D Çizgi Film (Pixar / Disney Tarzı)": {
        "dna": (
            "Consistent character design: cute 9-year-old Muslim boy wearing a clean white knitted prayer cap takke "
            "and a modest light-beige cotton tunic shirt with rolled-up sleeves, anatomically accurate hands and fingers, "
            "realistic water physics, 3D Pixar and Disney animation movie style, stylized cute 3D render, "
            "vibrant warm morning lighting, soft global illumination, vertical 9:16, masterpiece 3D animation"
        ),
        "motion_dna": (
            "Fluid Pixar feature-film character animation, natural continuous motion, "
            "realistic flowing water droplets, smooth camera glide, no sudden jumps"
        ),
        "negatif": (
            "photorealistic, real photo, live action, changing outfit, extra fingers, distorted hands, "
            "floating objects, impossible physics, morphing limbs, dark horror, blurry, watermark, text, ugly, deformed"
        ),
    },
    "2D İllüstrasyon (Hikaye Kitabı)": {
        "dna": (
            "Warm storybook 2D digital illustration, soft watercolor and gouache textures, golden light, "
            "grounded realistic composition, peaceful Islamic art aesthetic, clean linework, vertical 9:16, high detail"
        ),
        "motion_dna": (
            "Smooth parallax 2D animation motion, gentle swaying light and leaves, steady fluid camera pan"
        ),
        "negatif": "photorealistic, 3d render, photo, surreal, floating objects, distorted anatomy, blurry, watermark, text, ugly",
    },
    "Serbest (DNA Ekleme — Sadece Prompt)": {
        "dna": "",
        "motion_dna": "Smooth fluid natural motion, realistic physics, steady camera movement",
        "negatif": "floating objects, impossible physics, distorted anatomy, morphing, blurry, watermark, text, ugly, low quality",
    },
}

KATI_YASAKLI_KELIMELER = [
    "woman", "female", "girl", "yoga", "meditation", "stretching",
    "person", "people", "man", "men", "boy", "child", "face", "portrait", "statue"
]

ESNEK_YASAKLI_KELIMELER = [
    "woman", "female", "girl", "yoga", "meditation", "stretching",
    "leggings", "tight clothes", "uncovered hair", "statue", "nude"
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
    """PyTorch VRAM, Python RAM ve istege bagli olarak ComfyUI model bellegini bosaltir."""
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
    """Uretim sirasinda yanlislikla tarayici yenileme/kapatma islemini onay penceresiyle engeller."""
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
    return temiz[:45] or "shorts_video"


def prompt_guvenlik_filtrele(prompt_metni, filtre_modu):
    if filtre_modu == "Kapalı (Hiç Dokunma)":
        return prompt_metni.strip()

    liste = KATI_YASAKLI_KELIMELER if filtre_modu == "Katı (İnsan Figürü Tamamen Yasak)" else ESNEK_YASAKLI_KELIMELER
    temiz = prompt_metni
    for kelime in liste:
        temiz = re.sub(rf"\b{kelime}\b", "", temiz, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", temiz).strip(" ,")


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
    """Ses suresini asan veya Whisper halusinasyonu iceren kelimeleri ayiklar."""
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


def sosyal_medya_metni_uret(baslik, dis_ses):
    """Ollama kullanarak Instagram Reels ve TikTok icin paylasim metni ve hashtag uretir."""
    prompt = f"""
    Aşağıdaki dikey video (Reels / TikTok) içeriği için yüksek etkileşimli Türkçe sosyal medya açıklamaları hazırla.
    Video Başlığı: "{baslik}"
    Video Metni: "{dis_ses}"

    KURALLAR:
    1. Instagram Reels açıklaması: Merak uyandıran 1 giriş cümlesi, 2 cümlelik anlamlı özet, izleyiciden yorum isteyen samimi bir kapanış sorusu ve 10-12 adet ilgili Türkçe/İngilizce hashtag.
    2. TikTok açıklaması: Kısa, akıcı 1-2 cümle ve keşfete uygun 6-8 adet etiket.
    3. Abartısız, doğal, samimi ve edebi bir dil kullan.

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
            "instagram": f"{baslik}\n\n{dis_ses}\n\nDüşüncelerini yorumlarda paylaşabilirsin.\n\n#islam #maneviyat #huzur #reels #kesfet",
            "tiktok": f"{baslik} #islam #maneviyat #kesfet #fyp",
            "hata": str(e),
        }


def ollama_senaryo_uret(konu, stil_adi):
    cizgi_film_mi = "Çizgi Film" in stil_adi or "İllüstrasyon" in stil_adi
    gorsel_kural = (
        "3D Pixar/Disney animasyon tarzında, eğitici ve aile dostu sahneler yaz."
        if cizgi_film_mi
        else "Görsel promptlarda insan, kadın, erkek, yoga, spor geçmesin; cami mimarisi, şadırvan suyu, seccade, tespih, Kur'an ve sabah ışığı kullanılsın."
    )

    prompt = f"""
    Sen İslami değerlere ve edebe tam bağlı, maneviyatı yüksek YouTube Shorts / Reels videoları yazan usta bir senaristsin.
    Konu: "{konu}"

    KESİN KURALLAR:
    1. Dış ses metni (dis_ses) 45 ile 52 kelime arasında olmalı (22-24 saniyelik videoya tam sığmalı).
    2. İlk cümle izleyiciyi durduran etkileyici bir kanca (Hook) olsun.
    3. Tam 6 sahne olacak ve tek bir film/hikaye akışı gibi birbirini takip edecek.
    4. FİZİKSEL GERÇEKLİK KURALI: Havada uçan nesneler, yerçekimine aykırı görüntüler, gerçek hayatta imkansız olaylar KESİNLİKLE yazılmayacak; her sahne doğal, mantıklı ve gerçekçi fizik kurallarına uygun olacak.
    5. {gorsel_kural}

    Yanıtı SADECE geçerli JSON formatında ver:
    {{
        "baslik": "Video başlığı",
        "dis_ses": "45-52 kelimelik Türkçe metin...",
        "sahneler": [
            {{
                "sahne_no": 1,
                "image_prompt": "English visual prompt...",
                "motion_prompt": "Slow realistic continuous camera movement..."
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
            "options": {"num_ctx": 4096, "temperature": 0.6},
        },
        timeout=240,
    )
    res.raise_for_status()
    ham = res.json()["response"].strip()
    if ham.startswith("```"):
        ham = ham.strip("`").replace("json", "", 1).strip()
    return json.loads(ham)


async def _edge_tts_kaydet(metin, ses_sanatcisi, ses_hizi, cikti_mp3):
    communicate = edge_tts.Communicate(metin, ses_sanatcisi, rate=ses_hizi)
    await communicate.save(cikti_mp3)


def tek_video_uret(senaryo, is_klasoru, ayarlar, durum_kutusu, ilerleme_cubugu, log_alani):
    is_klasoru.mkdir(parents=True, exist_ok=True)
    baslik = senaryo.get("baslik", "Manevi Shorts")
    dis_ses = senaryo["dis_ses"].strip()
    sahneler = senaryo["sahneler"]

    def log_ekle(mesaj):
        zaman = datetime.now().strftime("%H:%M:%S")
        st.session_state["loglar"].append(f"[{zaman}] {mesaj}")
        log_alani.code("\n".join(st.session_state["loglar"][-20:]), language="text")

    try:
        # 1. ADIM: SES ÜRETİMİ
        durum_kutusu.info(f"🎙️ **[1/5] Dış Ses Üretiliyor:** {baslik}")
        ilerleme_cubugu.progress(8)
        log_ekle(f"Başlıyor: {baslik} | Stil: {ayarlar['stil_adi']} | Sahne Sayısı: {len(sahneler)}")

        gecici_mp3 = is_klasoru / "gecici.mp3"
        ses_wav = is_klasoru / "ses.wav"
        asyncio.run(_edge_tts_kaydet(dis_ses, ayarlar["ses_sanatcisi"], ayarlar["ses_hizi"], str(gecici_mp3)))
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(gecici_mp3), "-ar", "44100", "-ac", "1", str(ses_wav)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )
        gecici_mp3.unlink(missing_ok=True)
        ses_suresi = librosa.get_duration(path=str(ses_wav))
        log_ekle(f"[OK] Ses üretildi. Gerçek ses süresi: {ses_suresi:.2f} saniye")

        # 2. ADIM: ALTYAZI ÜRETİMİ (HIZLI MEDIUM MODEL + HALÜSİNASYON FİLTRELİ)
        durum_kutusu.info("📝 **[2/5] Faster-Whisper (Medium) ile Altyazı Çıkarılıyor...**")
        ilerleme_cubugu.progress(16)
        ses_dizisi, _ = librosa.load(str(ses_wav), sr=16000, mono=True)

        try:
            model = WhisperModel("medium", device="cuda", compute_type="float16")
        except Exception as e:
            log_ekle(f"[UYARI] CUDA Whisper yerine CPU moduna geçildi: {e}")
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
        tam_bellek_temizle(comfy_modelleri_bosalt=True)
        log_ekle(f"[OK] Altyazı hazır ve halüsinasyonlardan temizlendi ({ayarlar['altyazi_stili']}).")

        # 3. ADIM: COMFYUI SAHNE ÜRETİMİ (KUYRUK VE HATA KONTROLLÜ)
        if not comfyui_durum_kontrol():
            raise RuntimeError("ComfyUI sunucusu (127.0.0.1:8188) kapalı görünüyor! Önce ComfyUI'yi başlatın.")

        with open("workflow_api.json", "r", encoding="utf-8") as f:
            sablon = json.load(f)

        stil_bilgi = GORSEL_STILLERI[ayarlar["stil_adi"]]
        dna_metni = stil_bilgi["dna"]
        motion_dna = stil_bilgi["motion_dna"]
        negatif_ek = stil_bilgi["negatif"]

        video_dosyalari = []
        ortak_seed = random.randint(100000, 999999)
        toplam_sahne = len(sahneler)

        for idx, sahne in enumerate(sahneler, start=1):
            ilerleme = 20 + int((idx - 1) / toplam_sahne * 60)
            ilerleme_cubugu.progress(ilerleme)
            durum_kutusu.info(f"🎬 **[3/5] ComfyUI Sahne {idx}/{toplam_sahne} Üretiliyor...**")

            temiz_img_prompt = prompt_guvenlik_filtrele(sahne["image_prompt"], ayarlar["filtre_modu"])
            pozitif_prompt = f"{temiz_img_prompt}, {dna_metni}".strip(" ,") if dna_metni else temiz_img_prompt

            ham_motion = sahne.get("motion_prompt", "Slow smooth cinematic camera push-in")
            pozitif_motion = f"{ham_motion}, {motion_dna}".strip(" ,")

            wf = json.loads(json.dumps(sablon))
            sahne_seed = ortak_seed + idx
            wf["3"]["inputs"]["text"] = pozitif_prompt
            if "21" in wf:
                wf["21"]["inputs"]["text"] = f"inappropriate, adult content, yoga, {negatif_ek}"
            wf["6"]["inputs"]["seed"] = sahne_seed
            wf["12"]["inputs"]["text"] = pozitif_motion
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

                # Kuyruk kontrolu ve canli sure bildirimi
                if gecen_sn > 0 and gecen_sn % 15 == 0:
                    q_durum = requests.get(f"{COMFY_URL}/queue", timeout=5).json()
                    if not q_durum.get("queue_running") and not q_durum.get("queue_pending"):
                        raise RuntimeError(
                            f"ComfyUI Sahne {idx} kuyruktan düştü (Olası 16GB VRAM taşması veya ComfyUI hatası). "
                            "ComfyUI terminalini kontrol edin."
                        )
                    durum_kutusu.info(f"🎬 **[3/5] ComfyUI Sahne {idx}/{toplam_sahne} İşleniyor... ({gecen_sn} sn)**")

                if gecen_sn > 300:
                    raise RuntimeError(f"Sahne {idx} 300 saniye zaman aşımına uğradı. ComfyUI yanıt vermiyor.")

                time.sleep(3)

        # ComfyUI VRAM modellerini tamamen bosalt
        tam_bellek_temizle(comfy_modelleri_bosalt=True)
        log_ekle("[OK] ComfyUI VRAM modelleri temizlendi.")

        # 4. ADIM: FFMPEG AKIŞKAN KARE ENTERPOLASYONU + SÜRE SENKRONU + KURGU
        durum_kutusu.info("🎞️ **[4/5] FFmpeg ile Akıcı Kare Harmanlama (30fps) ve Kurgu Yapılıyor...**")
        ilerleme_cubugu.progress(84)

        n = len(video_dosyalari)
        girdiler = []
        gercek_sureler = []
        for v in video_dosyalari:
            girdiler.extend(["-i", v])
            gercek_sureler.append(librosa.get_duration(path=v))

        filtre_parcalari = []
        for i in range(n):
            filtre_parcalari.append(
                f"[{i}:v]scale=1080:1920:flags=lanczos,minterpolate=fps=30:mi_mode=blend,format=yuv420p[v{i}];"
            )

        gecis_haritasi = {
            "Yumuşak Erime (Fade)": ("fade", 0.5),
            "Sola Kaydırma (Slide Left)": ("slideleft", 0.4),
            "Keskin Geçiş (Cut)": ("fade", 0.01),
        }
        gecis_tipi, gecis_suresi = gecis_haritasi[ayarlar["gecis_efekti"]]

        onceki = "[v0]"
        birikimli_sure = gercek_sureler[0]
        for i in range(1, n):
            offset = max(0.1, birikimli_sure - gecis_suresi)
            cikis = f"[vx{i}]" if i < n - 1 else "[vmerged]"
            filtre_parcalari.append(
                f"{onceki}[v{i}]xfade=transition={gecis_tipi}:duration={gecis_suresi}:offset={offset:.2f}{cikis};"
            )
            onceki = cikis
            birikimli_sure = offset + gercek_sureler[i]

        ham_video_suresi = birikimli_sure
        hedef_sure = ses_suresi + 0.35
        hiz_carpani = max(1.0, hedef_sure / max(ham_video_suresi, 1.0))
        log_ekle(f"Akıcı Süre Senkronu: Ham {ham_video_suresi:.1f}sn -> Ses {ses_suresi:.1f}sn (Çarpan: {hiz_carpani:.2f}x)")

        altyazi_ffmpeg_yol = str(altyazi_yolu).replace("\\", "/")
        if ayarlar["altyazi_stili"] == "Karaoke (Altın Sarısı Vurgulu .ass)":
            altyazi_filtresi = f"ass='{altyazi_ffmpeg_yol}'"
        else:
            altyazi_filtresi = (
                f"subtitles='{altyazi_ffmpeg_yol}':force_style='Alignment=2,MarginV=80,FontName=Arial,FontSize=15,"
                f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1'"
            )

        filtre_parcalari.append(f"[vmerged]setpts={hiz_carpani:.4f}*PTS,{altyazi_filtresi}[vfinal]")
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
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-shortest",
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
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p", "-shortest",
                    str(final_dosya),
                ]
            )

        subprocess.run(komut, check=True)
        log_ekle(f"[OK] Final video render edildi: {final_dosya.name}")

        # 5. ADIM: INSTAGRAM REELS & TIKTOK PAYLAŞIM METİNLERİ
        durum_kutusu.info("📱 **[5/5] Instagram Reels ve TikTok Paylaşım Metinleri Oluşturuluyor...**")
        ilerleme_cubugu.progress(94)
        sosyal_postlar = sosyal_medya_metni_uret(baslik, dis_ses)
        log_ekle("[OK] Instagram Reels ve TikTok paylaşım metinleri hazırlandı.")

        gecmis_kayit = {
            "id": zaman_damgasi,
            "tarih": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "baslik": baslik,
            "video_yolu": str(final_dosya),
            "stil": ayarlar["stil_adi"],
            "senaryo": senaryo,
            "ayarlar": ayarlar,
            "sosyal_postlar": sosyal_postlar,
        }
        gecmis_kaydet(gecmis_kayit)

        shutil.rmtree(is_klasoru, ignore_errors=True)
        ilerleme_cubugu.progress(100)
        log_ekle("[TAMAMLANDI] Tüm işlemler bitti, geçici dosyalar ve bellek temizlendi.")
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

st.title("🎬 Shorts Fabrikası — Yerel AI Video Stüdyosu")

if st.session_state["uretim_aktif"]:
    st.warning("⚠️ **Üretim Devam Ediyor:** Sayfayı yenilemeyin veya kapatmayın; yanlışlıkla basılırsa tarayıcı onay penceresi uyaracaktır.")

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
    st.subheader("🎨 Görsel & Güvenlik Ayarları")
    stil_adi = st.selectbox(
        "Görsel Stili (DNA)",
        list(GORSEL_STILLERI.keys()),
        index=0,
    )

    varsayilan_filtre_idx = 1 if ("Çizgi Film" in stil_adi or "İllüstrasyon" in stil_adi) else 0
    filtre_modu = st.selectbox(
        "İçerik Güvenlik Filtresi",
        [
            "Katı (İnsan Figürü Tamamen Yasak)",
            "Esnek (Çizgi Film Karakter İzinli, Uygunsuz Yasak)",
            "Kapalı (Hiç Dokunma)",
        ],
        index=varsayilan_filtre_idx,
    )

    gecis_efekti = st.selectbox(
        "Sahne Geçiş Efekti",
        ["Yumuşak Erime (Fade)", "Sola Kaydırma (Slide Left)", "Keskin Geçiş (Cut)"],
        index=0,
    )

    st.divider()
    st.subheader("🎙️ Ses & Altyazı Ayarları")
    ses_sanatcisi = st.selectbox(
        "Seslendirmen",
        ["tr-TR-AhmetNeural", "tr-TR-EmelNeural"],
        index=0,
    )
    ses_hizi = st.select_slider(
        "Okuma Hızı",
        options=["-15%", "-10%", "-5%", "+0%", "+5%", "+10%"],
        value="-5%",
    )
    altyazi_stili = st.selectbox(
        "Altyazı Stili",
        ["Karaoke (Altın Sarısı Vurgulu .ass)", "Klasik Beyaz (.srt)"],
        index=0,
    )

    fon_muzik_aktif = st.checkbox("Arka Plan Fon Müziği Ekle", value=os.path.exists(ARKA_PLAN_MUZIK))
    fon_muzik_seviye = st.slider("Fon Müziği Ses Seviyesi (%)", 5, 30, 12, disabled=not fon_muzik_aktif)

aktif_ayarlar = {
    "stil_adi": stil_adi,
    "filtre_modu": filtre_modu,
    "gecis_efekti": gecis_efekti,
    "ses_sanatcisi": ses_sanatcisi,
    "ses_hizi": ses_hizi,
    "altyazi_stili": altyazi_stili,
    "fon_muzik_aktif": fon_muzik_aktif,
    "fon_muzik_seviye": fon_muzik_seviye,
}

col_sol, col_sag = st.columns([1.3, 1])

with col_sol:
    tab_elle, tab_json, tab_ollama, tab_gecmis = st.tabs([
        "✍️ 1. Elle Giriş",
        "📋 2. ChatGPT JSON",
        "🤖 3. Ollama Üretim",
        "📚 4. Geçmiş İşler",
    ])

    # --- SEKME 1: ELLE GİRİŞ ---
    with tab_elle:
        elle_baslik = st.text_input("Video Başlığı", value="Sabah Namazı: Kalbin Dirilişi")
        elle_dis_ses = st.text_area(
            "Türkçe Dış Ses Metni (İdeal: 42 - 52 kelime)",
            height=130,
            value=(
                "Gecenin en derin sessizliğinde herkes uyurken, seni yatağından kaldıran o gizli çağrıyı hiç düşündün mü? "
                "Abdest suyu yüzüne değdiğinde sadece uykun değil, kalbinin üzerindeki tüm ağırlıklar da akıp gider. "
                "Çünkü sabah namazı, güne dünyadan önce Rabbinle başlama şerefidir."
            ),
        )
        kelime_sayisi = len(elle_dis_ses.split())
        tahmini_sn = kelime_sayisi * 0.46
        st.caption(f"Kelime Sayısı: **{kelime_sayisi}** | Tahmini Ses Süresi: **~{tahmini_sn:.1f} saniye**")

        st.markdown("**6 Sahne Görsel ve Hareket Promptları (İngilizce):**")
        varsayilan_sahneler = [
            ("Wide shot of a serene Ottoman mosque courtyard at dawn, crescent minaret silhouette against deep blue and amber sky", "Slow continuous cinema camera push-in forward, gentle morning mist"),
            ("Close-up of crystal clear water flowing from a carved marble mosque fountain tap for ablution, warm dawn reflection", "Smooth camera tilt down toward realistic water ripples"),
            ("Grand carved wooden mosque entrance doors slowly opening to reveal warm golden morning light inside", "Smooth forward dolly movement through the doorway"),
            ("Sunbeams streaming through high arched stained-glass mosque windows illuminating floating dust motes", "Slow upward camera tilt toward the illuminated dome"),
            ("Handwoven traditional prayer rug laid on soft mosque carpet with an amber prayer beads tasbih resting beside it", "Slow continuous orbit around the prayer rug and tasbih"),
            ("Ornate tiled mihrab niche bathed in peaceful golden sunrise glow, serene empty prayer hall", "Slow steady push-in toward the mihrab"),
        ]

        elle_sahneler = []
        for i in range(6):
            with st.expander(f"Sahne {i+1}", expanded=(i < 2)):
                img_p = st.text_input(f"Sahne {i+1} Görsel Promptu", value=varsayilan_sahneler[i][0], key=f"img_{i}")
                mot_p = st.text_input(f"Sahne {i+1} Hareket Promptu", value=varsayilan_sahneler[i][1], key=f"mot_{i}")
                elle_sahneler.append({"sahne_no": i + 1, "image_prompt": img_p, "motion_prompt": mot_p})

        if st.button(
            "🚀 Bu Senaryoyu Üret",
            type="primary",
            use_container_width=True,
            key="btn_elle",
            disabled=st.session_state["uretim_aktif"],
        ):
            st.session_state["kuyruk"] = [{
                "baslik": elle_baslik,
                "dis_ses": elle_dis_ses,
                "sahneler": elle_sahneler,
            }]
            st.rerun()

    # --- SEKME 2: CHATGPT JSON (TEKLİ VEYA ÇOKLU) ---
    with tab_json:
        st.markdown(
            "ChatGPT'den aldığın **tek bir JSON objesini** `{ ... }` veya arka arkaya üretilecek "
            "**çoklu JSON listesini** `[ { ... }, { ... } ]` aşağıya yapıştırabilirsin."
        )
        json_metni = st.text_area(
            "JSON İçeriği",
            height=320,
            placeholder='[\n  {\n    "baslik": "Adım Adım Abdest",\n    "dis_ses": "...",\n    "sahneler": [...]\n  }\n]',
        )

        if st.button(
            "📥 JSON Kuyruğunu Başlat (Tekli / Çoklu)",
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

    # --- SEKME 3: OLLAMA OTOMATİK ---
    with tab_ollama:
        konu_girdi = st.text_input("Video Konusu", value="Sabah namazına uyanmanın huzuru ve kalbe verdiği dinginlik")
        if st.button(
            "✨ Ollama ile Senaryo Oluştur ve Üret",
            type="primary",
            use_container_width=True,
            key="btn_ollama",
            disabled=st.session_state["uretim_aktif"],
        ):
            with st.spinner("Ollama senaryo yazıyor..."):
                senaryo_veri = ollama_senaryo_uret(konu_girdi, stil_adi)
                st.session_state["kuyruk"] = [senaryo_veri]
                st.rerun()

    # --- SEKME 4: GEÇMİŞ İŞLER & ARAMA & YENİDEN ÜRET ---
    with tab_gecmis:
        st.subheader("📚 Oluşturulan İş Geçmişi")
        gecmis_listesi = gecmis_yukle()
        arama_terimi = st.text_input("🔍 Başlık, metin veya stil içinde ara...", placeholder="Örn: abdest, sabah namazı, çizgi film")

        filtrelenmis = [
            g for g in gecmis_listesi
            if not arama_terimi
            or arama_terimi.lower() in g.get("baslik", "").lower()
            or arama_terimi.lower() in g.get("stil", "").lower()
            or arama_terimi.lower() in g.get("senaryo", {}).get("dis_ses", "").lower()
        ]

        st.caption(f"Toplam **{len(filtrelenmis)}** kayıt gösteriliyor.")
        for kayit in filtrelenmis[:20]:
            with st.expander(f"🎬 {kayit['baslik']}  |  {kayit['tarih']}  ({kayit['stil']})"):
                st.write(f"**Dış Ses Metni:** {kayit['senaryo'].get('dis_ses', '')}")
                v_yol = kayit.get("video_yolu", "")
                if v_yol and os.path.exists(v_yol):
                    st.video(v_yol)
                else:
                    st.info("Video dosyası diskte taşınmış veya silinmiş, ancak senaryo kaydı mevcut.")

                if kayit.get("sosyal_postlar"):
                    col_ig, col_tt = st.columns(2)
                    with col_ig:
                        st.text_area("Instagram Reels Metni", value=kayit["sosyal_postlar"].get("instagram", ""), height=130, key=f"ig_h_{kayit['id']}")
                    with col_tt:
                        st.text_area("TikTok Metni", value=kayit["sosyal_postlar"].get("tiktok", ""), height=130, key=f"tt_h_{kayit['id']}")

                col_b1, col_b2 = st.columns(2)
                with col_b1:
                    if st.button(
                        "🔄 Aynı Senaryoyu Yeniden Üret",
                        key=f"re_{kayit['id']}",
                        use_container_width=True,
                        disabled=st.session_state["uretim_aktif"],
                    ):
                        st.session_state["kuyruk"] = [kayit["senaryo"]]
                        st.rerun()
                with col_b2:
                    st.download_button(
                        "📥 Senaryo JSON İndir",
                        data=json.dumps(kayit["senaryo"], ensure_ascii=False, indent=2),
                        file_name=f"{dosya_adi_temizle(kayit['baslik'])}.json",
                        mime="application/json",
                        key=f"dl_{kayit['id']}",
                        use_container_width=True,
                    )

# --- SAĞ PANEL: ADIM ADIM CANLI İZLEME & ÇIKTI VİDEO + SOSYAL MEDYA POSTLARI ---
with col_sag:
    st.subheader("📊 Adım Adım Canlı Üretim Durumu")
    genel_durum = st.empty()
    durum_kutusu = st.empty()
    ilerleme_cubugu = st.progress(0)
    st.markdown("**İşlem Günlüğü (Canlı Log):**")
    log_alani = st.empty()
    log_alani.code("\n".join(st.session_state["loglar"][-20:]) or "Henüz üretim başlatılmadı...", language="text")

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
            durum_kutusu.success(f"🎉 Tüm üretim tamamlandı! ({toplam_is} video hazır ve bellek boşaltıldı)")
        except Exception as hata:
            durum_kutusu.error(f"❌ Hata oluştu: {hata}")
        finally:
            st.session_state["uretim_aktif"] = False
            sayfa_yenileme_korumasi(False)
            tam_bellek_temizle(comfy_modelleri_bosalt=True)

    if st.session_state["son_kayitlar"]:
        st.divider()
        st.subheader("🎥 Son Üretilen Videolar & Sosyal Medya Postları")
        for kayit in st.session_state["son_kayitlar"][:2]:
            v_yol = kayit["video_yolu"]
            if os.path.exists(v_yol):
                st.markdown(f"#### 🎬 {kayit['baslik']}")
                st.caption(f"Dosya: `{v_yol}`")
                st.video(v_yol)

                sosyal = kayit.get("sosyal_postlar", {})
                if sosyal:
                    with st.expander("📱 Instagram Reels & TikTok Paylaşım Metinleri (Kopyala)", expanded=True):
                        st.markdown("**📸 Instagram Reels Açıklaması & Hashtagler:**")
                        st.code(sosyal.get("instagram", ""), language="text")
                        st.markdown("**🎵 TikTok Açıklaması & Etiketler:**")
                        st.code(sosyal.get("tiktok", ""), language="text")