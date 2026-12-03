
import os
from huggingface_hub import hf_hub_download

base = r"C:\ShortsFabrikasi\ComfyUI\models"
modeller = [
    ("Kijai/flux-fp8", "flux1-dev-fp8.safetensors", os.path.join(base, "diffusion_models")),
    ("comfyanonymous/flux_text_encoders", "clip_l.safetensors", os.path.join(base, "text_encoders")),
    ("comfyanonymous/flux_text_encoders", "t5xxl_fp8_e4m3fn.safetensors", os.path.join(base, "text_encoders")),
    ("Comfy-Org/Lumina_Image_2.0_Repackaged", "split_files/vae/ae.safetensors", os.path.join(base, "vae")),
    ("Comfy-Org/Wan_2.1_ComfyUI_repackaged", "split_files/diffusion_models/wan2.1_i2v_480p_14B_fp8_e4m3fn.safetensors", os.path.join(base, "diffusion_models")),
    ("Comfy-Org/Wan_2.1_ComfyUI_repackaged", "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", os.path.join(base, "text_encoders")),
    ("Comfy-Org/Wan_2.1_ComfyUI_repackaged", "split_files/clip_vision/clip_vision_h.safetensors", os.path.join(base, "clip_vision")),
    ("Comfy-Org/Wan_2.1_ComfyUI_repackaged", "split_files/vae/wan_2.1_vae.safetensors", os.path.join(base, "vae")),
]

for repo, dosya, hedef in modeller:
    os.makedirs(hedef, exist_ok=True)
    dosya_adi = os.path.basename(dosya)
    tam_yol = os.path.join(hedef, dosya_adi)
    if os.path.exists(tam_yol):
        print(f"[MEVCUT] {dosya_adi}", flush=True)
        continue
    print(f"[INDIRILIYOR] {dosya_adi}...", flush=True)
    hf_hub_download(repo_id=repo, filename=dosya, local_dir=hedef)
    inmis = os.path.join(hedef, dosya.replace("/", os.sep))
    if os.path.exists(inmis) and inmis != tam_yol:
        os.replace(inmis, tam_yol)
    print(f"[TAMAM] {dosya_adi} hazir!", flush=True)
