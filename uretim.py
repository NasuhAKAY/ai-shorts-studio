import os
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

import json
import time
import random
import shutil
import asyncio
import requests
import subprocess
from pathlib import Path
import edge_tts
import librosa
import torch
from faster_whisper import WhisperModel

# --- AYARLAR ---
KONU = "Sabah namazına uyanmanın huzuru ve kalbe verdiği dinginlik"
OLLAMA_MODEL = "qwen2.5-coder:14b"
OLLAMA_URL = "http://localhost:11434/api/generate"
COMFY_URL = "http://127.0.0.1:8188"
COMFY_OUTPUT_DIR = r"C:\ShortsFabrikasi\ComfyUI\output"
SES_SANATCISI = "tr-TR-AhmetNeural"  # Tok, net, diksiyonu kusursuz Turkce erkek sesi
SES_HIZI = "-5%"  # Manevi/belgesel anlatimina uygun hafif agir ve vakur tempo
ARKA_PLAN_MUZIK = "ney_ambiyans.mp3"

# Tum sahnelerde ortak mekan ve sinematografi kimligi (slayt hissini yok eder, film butunlugu saglar)
GORSEL_DNA = (
    "Inside and around a historic Ottoman stone mosque at dawn, warm golden sunrise rays "
    "filtering through arched stained-glass windows, floating dust motes, deep peaceful atmosphere, "
    "35mm cinema lens, Kodak Portra color grading, photorealistic, vertical 9:16, 8k"
)

os.makedirs("cikti", exist_ok=True)


def vram_temizle():
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def comfyui_bekle(max_bekleme=60):
    print("   -> ComfyUI sunucusu kontrol ediliyor...", flush=True)
    for _ in range(max_bekleme // 2):
        try:
            r = requests.get(f"{COMFY_URL}/system_stats", timeout=3)
            if r.status_code == 200:
                print("   [OK] ComfyUI sunucusu aktif.", flush=True)
                return
        except requests.RequestException:
            pass
        time.sleep(2)
    raise RuntimeError("ComfyUI sunucusuna bağlanılamadı! Lütfen ComfyUI penceresinin açık olduğundan emin olun.")


def senaryo_uret(konu):
    print("\n[1/5] Ollama ile İslami hassasiyetlere uygun hikayeli senaryo üretiliyor...", flush=True)
    prompt = f"""
    Sen İslami değerlere ve edebe tam bağlı, maneviyatı yüksek YouTube Shorts videoları yazan usta bir senaristsin.
    Konu: "{konu}"

    KESİN KURALLAR:
    1. Dış ses metni (dis_ses) 25-32 saniye sürecek şekilde (55-68 kelime), akıcı, duru ve kalbe dokunan bir Türkçe ile yazılmalı. Noktalama işaretlerini (virgül, nokta) doğal nefes durakları olacak şekilde kullan.
    2. Hikaye tek bir mekan ve zaman akışı içinde ilerlemeli (6 sahne). Sahne 1'den Sahne 6'ya kadar bir kameranın sabah ezanı vaktinde cami avlusundan içeriye, seccadeye ve mihraba doğru ilerlemesi gibi birbirini takip etmeli.
    3. GÖRSEL YASAKLAR: Sahne promptlarında (image_prompt) KESİNLİKLE insan, kadın, erkek, yüz, yoga, spor, meditasyon, heykel gibi kelimeler geçmeyecek!
    4. İZİN VERİLEN OBJELER: Sadece sabah güneşi vurmuş cami avlusu, şadırvanda akan abdest suyu, ahşap cami kapısı, el dokuması seccade, kehribar tespih, rahle üzerinde açık Kur'an-ı Kerim, vitray camlardan süzülen sabah ışığı ve mihrap detayları kullanılacak.

    Yanıtı SADECE aşağıdaki JSON formatında ver:
    {{
        "baslik": "Video başlığı",
        "dis_ses": "Seslendirilecek tam Türkçe metin...",
        "sahneler": [
            {{
                "sahne_no": 1,
                "image_prompt": "Wide shot of a serene Ottoman mosque courtyard at dawn, crescent minaret silhouette against deep blue and amber sky",
                "motion_prompt": "Slow cinematic camera push-in forward, gentle morning mist moving"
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
    if res.status_code != 200:
        raise RuntimeError(f"Ollama Hatası ({res.status_code}): {res.text}")

    ham_yanit = res.json()["response"].strip()
    if ham_yanit.startswith("```"):
        ham_yanit = ham_yanit.strip("`").replace("json", "", 1).strip()

    veri = json.loads(ham_yanit)
    sahneler = veri.get("sahneler", [])[:6]
    if not sahneler:
        raise ValueError("Ollama JSON yanıtında sahneler listesi boş döndü!")

    # Guvenlik filtresi: Istenmeyen kelimeleri otomatik temizle
    yasakli_kelimeler = ["woman", "female", "girl", "yoga", "meditation", "stretching", "person", "people", "man", "men"]
    for s in sahneler:
        temiz_prompt = s["image_prompt"]
        for y in yasakli_kelimeler:
            temiz_prompt = temiz_prompt.replace(y, "").replace(y.capitalize(), "")
        s["image_prompt"] = temiz_prompt

    veri["sahneler"] = sahneler
    with open("cikti/senaryo.json", "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)

    print(f"   -> Başlık: {veri['baslik']} ({len(sahneler)} sahne)")
    print(f"   -> Metin: {veri['dis_ses']}")
    return veri


async def _edge_tts_olustur(metin, cikti_mp3):
    communicate = edge_tts.Communicate(metin, SES_SANATCISI, rate=SES_HIZI)
    await communicate.save(cikti_mp3)


def ses_uret(metin, cikti_wav="cikti/ses.wav"):
    print("\n[2/5] Edge-TTS (tr-TR-AhmetNeural) ile net Türkçe dış ses üretiliyor...", flush=True)
    gecici_mp3 = "cikti/gecici_ses.mp3"
    asyncio.run(_edge_tts_olustur(metin, gecici_mp3))
    subprocess.run(
        ["ffmpeg", "-y", "-i", gecici_mp3, "-ar", "44100", "-ac", "1", cikti_wav],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=True,
    )
    if os.path.exists(gecici_mp3):
        os.remove(gecici_mp3)
    print(f"   [OK] Kusursuz Türkçe ses dosyası hazır: {cikti_wav}")


def format_zaman(saniye):
    saat = int(saniye // 3600)
    dakika = int((saniye % 3600) // 60)
    sn = int(saniye % 60)
    ms = int((saniye - int(saniye)) * 1000)
    return f"{saat:02d}:{dakika:02d}:{sn:02d},{ms:03d}"


def altyazi_uret(ses_yolu="cikti/ses.wav", srt_yolu="cikti/altyazi.srt"):
    print("\n[3/5] Faster-Whisper ile kelime senkronlu altyazı çıkarılıyor...", flush=True)
    ses_dizisi, _ = librosa.load(ses_yolu, sr=16000, mono=True)

    try:
        model = WhisperModel("large-v3", device="cuda", compute_type="float16")
        segments, _ = model.transcribe(ses_dizisi, language="tr", word_timestamps=True)
        segment_listesi = list(segments)
    except Exception as e:
        print(f"   [UYARI] CUDA Whisper hatası ({e}), CPU moduna geçiliyor...", flush=True)
        model = WhisperModel("medium", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(ses_dizisi, language="tr", word_timestamps=True)
        segment_listesi = list(segments)

    with open(srt_yolu, "w", encoding="utf-8") as f:
        sayac = 1
        for segment in segment_listesi:
            kelimeler = segment.words or []
            for i in range(0, len(kelimeler), 3):
                grup = kelimeler[i : i + 3]
                baslangic = format_zaman(grup[0].start)
                bitis = format_zaman(grup[-1].end)
                metin = " ".join([k.word.strip() for k in grup]).upper()
                f.write(f"{sayac}\n{baslangic} --> {bitis}\n{metin}\n\n")
                sayac += 1
    del model
    vram_temizle()
    print("   [OK] Altyazı (.srt) hazır.")


def comfyui_sahne_uret(sahneler):
    print("\n[4/5] ComfyUI ile tutarlı İslami sahne videoları üretiliyor...", flush=True)
    comfyui_bekle()

    with open("workflow_api.json", "r", encoding="utf-8") as f:
        sablon = json.load(f)

    video_dosyalari = []
    ortak_base_seed = random.randint(100000, 999999)

    for idx, sahne in enumerate(sahneler, start=1):
        wf = json.loads(json.dumps(sablon))
        # Yakin seed serisi goruntulerin renk ve doku tutarliligini korur
        sahne_seed = ortak_base_seed + idx

        wf["3"]["inputs"]["text"] = f"{sahne['image_prompt']}, {GORSEL_DNA}"
        wf["6"]["inputs"]["seed"] = sahne_seed
        wf["12"]["inputs"]["text"] = sahne.get(
            "motion_prompt", "Slow smooth cinematic camera movement forward, gentle light rays"
        )
        wf["18"]["inputs"]["seed"] = sahne_seed

        res = requests.post(f"{COMFY_URL}/prompt", json={"prompt": wf})
        if res.status_code != 200:
            raise RuntimeError(f"ComfyUI API Hatası ({res.status_code}): {res.text}")
        prompt_id = res.json()["prompt_id"]
        print(f"   -> Sahne {idx}/{len(sahneler)} işleniyor...", flush=True)

        while True:
            history = requests.get(f"{COMFY_URL}/history/{prompt_id}").json()
            if prompt_id in history:
                kayit = history[prompt_id]
                if kayit.get("status", {}).get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI Sahne {idx} hatası: {kayit['status']}")

                cikti_bilgi = kayit["outputs"]["20"]["gifs"][0]
                dosya_adi = cikti_bilgi["filename"]
                alt_klasor = cikti_bilgi.get("subfolder", "")
                kaynak_yol = os.path.join(COMFY_OUTPUT_DIR, alt_klasor, dosya_adi)
                hedef_yol = os.path.abspath(f"cikti/sahne_{idx}.mp4")
                shutil.copy2(kaynak_yol, hedef_yol)
                video_dosyalari.append(hedef_yol)
                print(f"   [OK] Sahne {idx} tamamlandı.", flush=True)
                break
            time.sleep(2)

    return video_dosyalari


def video_birlestir(video_dosyalari):
    print("\n[5/5] FFmpeg ile yumuşak geçişli (crossfade) 1080x1920 Full HD Shorts birleştiriliyor...", flush=True)

    # Her sahne 65 kare / 16 fps = ~4.06 sn; 0.5 sn crossfade ile akici birlestirme
    girdiler = []
    for v in video_dosyalari:
        girdiler.extend(["-i", v])

    n = len(video_dosyalari)
    filtre_parcalari = []
    for i in range(n):
        filtre_parcalari.append(f"[{i}:v]scale=1080:1920:flags=lanczos,fps=30,format=yuv420p[v{i}];")

    gecis_suresi = 0.5
    klip_suresi = 4.0
    onceki = "[v0]"
    for i in range(1, n):
        offset = i * (klip_suresi - gecis_suresi)
        cikis = f"[vx{i}]" if i < n - 1 else "[vmerged]"
        filtre_parcalari.append(
            f"{onceki}[v{i}]xfade=transition=fade:duration={gecis_suresi}:offset={offset:.2f}{cikis};"
        )
        onceki = cikis

    filtre_parcalari.append(
        "[vmerged]subtitles=cikti/altyazi.srt:force_style='Alignment=10,FontName=Arial,FontSize=15,"
        "PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1'[vfinal]"
    )
    filter_complex = "".join(filtre_parcalari)

    cikti_dosyasi = "cikti/final_namaz_shorts.mp4"

    if os.path.exists(ARKA_PLAN_MUZIK):
        ses_index = n
        muzik_index = n + 1
        filter_complex += f";[{muzik_index}:a]volume=0.12[bg];[{ses_index}:a][bg]amix=inputs=2:duration=first[afinal]"
        komut = (
            ["ffmpeg", "-y"]
            + girdiler
            + ["-i", "cikti/ses.wav", "-stream_loop", "-1", "-i", ARKA_PLAN_MUZIK]
            + [
                "-filter_complex", filter_complex,
                "-map", "[vfinal]", "-map", "[afinal]",
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-shortest",
                cikti_dosyasi,
            ]
        )
    else:
        ses_index = n
        komut = (
            ["ffmpeg", "-y"]
            + girdiler
            + ["-i", "cikti/ses.wav"]
            + [
                "-filter_complex", filter_complex,
                "-map", "[vfinal]", "-map", f"{ses_index}:a",
                "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-shortest",
                cikti_dosyasi,
            ]
        )

    subprocess.run(komut, check=True)
    print("\n=====================================================================")
    print("[BASARILI] Yeni versiyon hazır:")
    print(f"C:\\ShortsFabrikasi\\otomasyon\\{cikti_dosyasi}")
    print("=====================================================================")


if __name__ == "__main__":
    veri = senaryo_uret(KONU)
    ses_uret(veri["dis_ses"])
    altyazi_uret()
    videolar = comfyui_sahne_uret(veri["sahneler"])
    video_birlestir(videolar)