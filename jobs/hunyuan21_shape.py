"""Imagen -> malla 3D con Hunyuan3D 2.1 (Tencent), solo forma, en una GPU L40S de Modal.

Toma jobs/inputs/<pieza>_rgba.png para las piezas de PIEZAS y deja out/<pieza>_21.glb.
Licencia del modelo: Tencent Hunyuan 3D 2.1 Community License (no aplica en la UE, Reino Unido ni Corea del Sur).
"""
import io
import os
import time

import modal

app = modal.App("nexus-3d-hunyuan21")
cache = modal.Volume.from_name("nexus-model-cache", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    .pip_install("torch==2.4.1", "torchvision==0.19.1", "diffusers==0.30.0", "transformers==4.46.0", "accelerate==1.1.1",
                 "pytorch-lightning==1.9.5", "timm", "einops", "omegaconf", "pyyaml", "trimesh", "pymeshlab",
                 "opencv-python-headless", "numpy<2", "tqdm", "scikit-image", "huggingface_hub==0.30.2", "safetensors",
                 "pillow", "fast-simplification", extra_index_url="https://download.pytorch.org/whl/cu121")
    .run_commands("git clone --depth 1 https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1 /opt/h21")
    .env({"PYTHONPATH": "/opt/h21/hy3dshape"})
)

PIEZAS = {"cubo": 512, "computadora": 512}


@app.function(gpu="L40S", image=image, volumes={"/cache": cache}, timeout=3600)
def make(items):
    os.environ["HF_HOME"] = "/cache/hf"
    os.environ["HY3DGEN_MODELS"] = "/cache/hy3dgen"
    import torch
    from PIL import Image
    from hy3dshape.pipelines import Hunyuan3DDiTFlowMatchingPipeline

    t = time.time()
    pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained("tencent/Hunyuan3D-2.1")
    cache.commit()
    print("modelo listo en", round(time.time() - t, 1), "s", flush=True)
    out = []
    for name, data, octree, seed in items:
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        t = time.time()
        mesh = pipe(image=img, num_inference_steps=50, octree_resolution=octree, num_chunks=200000,
                    generator=torch.manual_seed(seed), output_type="trimesh")[0]
        mesh.update_faces(mesh.nondegenerate_faces())
        mesh.remove_unreferenced_vertices()
        if len(mesh.faces) > 500000:
            mesh = mesh.simplify_quadric_decimation(face_count=500000)
        print(name, seed, len(mesh.faces), "caras en", round(time.time() - t, 1), "s", flush=True)
        out.append((f"{name}_21_s{seed}", mesh.export(file_type="glb")))
    return out


@app.local_entrypoint()
def main():
    items = []
    for name, octree in PIEZAS.items():
        data = open(f"jobs/inputs/{name}_rgba.png", "rb").read()
        for seed in (2026, 7):
            items.append((name, data, octree, seed))
    os.makedirs("out", exist_ok=True)
    for name, glb in make.remote(items):
        with open(f"out/{name}.glb", "wb") as f:
            f.write(glb)
        print("guardado out/%s.glb (%d KB)" % (name, len(glb) // 1024))
