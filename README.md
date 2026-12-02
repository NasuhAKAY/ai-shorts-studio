\# Local AI Shorts Studio (`ai-shorts-studio`)



Yerel LLM (\*\*Ollama\*\*), sinir ağı tabanlı Türkçe seslendirme (\*\*Edge-TTS\*\*), kelime zaman damgalı altyazı (\*\*Faster-Whisper\*\*), görsel/video üretimi (\*\*ComfyUI — Flux.1 + Wan 2.1 I2V\*\*) ve otomatik süre senkronizasyonlu kurgu (\*\*FFmpeg\*\*) bileşenlerini tek bir \*\*Streamlit\*\* arayüzünde birleştiren yerel dikey video (9:16) üretim stüdyosu.



\## Özellikler



\- \*\*3 Farklı Senaryo Giriş Modu:\*\*

&#x20; 1. \*\*Elle Giriş:\*\* Başlık, Türkçe dış ses metni (canlı kelime/süre hesaplayıcı) ve sahne bazlı İngilizce görsel/hareket promptları.

&#x20; 2. \*\*Toplu JSON Kuyruğu (Batch):\*\* Tekli `{...}` veya çoklu `\[{...}, {...}]` senaryo dizilerini arka arkaya otomatik üretim kuyruğuna alma.

&#x20; 3. \*\*Ollama Otomatik Senaryo:\*\* Yerel LLM (`qwen2.5-coder:14b`) ile yapılandırılmış JSON senaryo üretimi.

\- \*\*Dinamik Görsel Stil \& Güvenlik Profilleri:\*\*

&#x20; - Gerçekçi Sinematik, 3D Çizgi Film (Pixar/Disney tarzı), 2D İllüstrasyon ve Serbest mod.

&#x20; - Katı, Esnek ve Kapalı içerik güvenlik filtreleri.

\- \*\*Otomatik Ses-Video Süre Eşitleme:\*\* Üretilen dış sesin gerçek süresi ölçülerek birleştirilen sahnelerin akış hızı (`setpts`) sese birebir senkronize edilir.

\- \*\*Altyazı \& Geçiş Motoru:\*\* Kelime bazlı altın sarısı vurgulu `.ass` karaoke altyazı veya klasik `.srt` desteği; `xfade` yumuşak sahne geçişleri ve arka plan fon müziği miksajı.



\## Gereksinimler



\- \*\*Donanım:\*\* NVIDIA GPU (16 GB+ VRAM önerilir; RTX 5080 üzerinde test edilmiştir)

\- \*\*Yazılımlar:\*\*

&#x20; - Python 3.12+

&#x20; - \[FFmpeg](https://ffmpeg.org/) (sistem `PATH` değişkenine ekli)

&#x20; - \[Ollama](https://ollama.com/) (`ollama pull qwen2.5-coder:14b`)

&#x20; - \[ComfyUI](https://github.com/comfyanonymous/ComfyUI) (`127.0.0.1:8188` portunda aktif, Flux.1 Dev FP8 ve Wan 2.1 I2V modelleri yüklü)



\## Kurulum ve Çalıştırma



```bash

git clone \[https://github.com/NasuhAKAY/ai-shorts-studio.git](https://github.com/NasuhAKAY/ai-shorts-studio.git)

cd ai-shorts-studio



python -m venv venv

venv\\Scripts\\activate

pip install -r requirements.txt

