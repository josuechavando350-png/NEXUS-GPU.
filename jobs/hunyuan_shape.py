"""Imagen -> malla 3D con Hunyuan3D-2 (Tencent) en una GPU A10G de Modal.

Toma los PNG con fondo transparente de jobs/inputs/*_rgba.png y deja un GLB por pieza en out/.
Solo la forma: los materiales (mármol, piedra, metal) se ponen después en la escena.
Licencia del modelo: Tencent Hunyuan 3D 2.0 Community License (no aplica en la UE, Reino Unido ni Corea del Sur).
"""
import glob
import io
import os
import time

import modal

app = modal.App("nexus-3d-hunyuan")
cache = modal.Volume.from_name("nexus-model-cache", create_if_missing=True)
image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "libgl1", "libglib2.0-0")
    # todo en una sola instalación, con torch fijo, para que nada lo actualice y rompa torchvision
    .pip_install("torch==2.4.1", "torchvision==0.19.1", "diffusers==0.31.0", "transformers==4.46.3", "accelerate==1.1.1",
                 "einops", "omegaconf", "trimesh", "pymeshlab", "pygltflib", "xatlas", "opencv-python-headless",
                 "numpy<2", "tqdm", "scikit-image", "huggingface_hub<0.27", "safetensors", "pillow", "fast-simplification",
                 extra_index_url="https://download.pytorch.org/whl/cu121")
    .run_commands("git clone --depth 1 https://github.com/Tencent-Hunyuan/Hunyuan3D-2 /opt/h3d",
                  "pip install --no-deps -e /opt/h3d")
)

# pieza -> resolución de la malla (más alta = más detalle)
DETAIL = {"busto": 512, "cubo": 384, "computadora": 384}


@app.function(gpu="A10G", image=image, volumes={"/cache": cache}, timeout=3600)
def make(items):
    os.environ["HF_HOME"] = "/cache/hf"
    os.environ["HY3DGEN_MODELS"] = "/cache/hy3dgen"
    import torch
    from PIL import Image
    from hy3dgen.shapegen import Hunyuan3DDiTFlowMatchingPipeline

    t = time.time()
    pipe = Hunyuan3DDiTFlowMatchingPipeline.from_pretrained("tencent/Hunyuan3D-2")
    cache.commit()
    print("modelo listo en", round(time.time() - t, 1), "s", flush=True)
    out = []
    for name, data, octree in items:
        img = Image.open(io.BytesIO(data)).convert("RGBA")
        t = time.time()
        mesh = pipe(image=img, num_inference_steps=50, octree_resolution=octree, num_chunks=200000,
                    generator=torch.manual_seed(2026), output_type="trimesh")[0]
        # limpieza con trimesh (pymeshlab no carga sus plugins en esta imagen)
        mesh.update_faces(mesh.nondegenerate_faces())
        mesh.remove_unreferenced_vertices()
        if len(mesh.faces) > 400000:
            mesh = mesh.simplify_quadric_decimation(face_count=400000)
        print(name, len(mesh.faces), "caras en", round(time.time() - t, 1), "s", flush=True)
        out.append((name, mesh.export(file_type="glb")))
    return out


@app.local_entrypoint()
def main():
    items = []
    for path in sorted(glob.glob("jobs/inputs/*_rgba.png")):
        name = os.path.basename(path).replace("_rgba.png", "")
        items.append((name, open(path, "rb").read(), DETAIL.get(name, 384)))
    os.makedirs("out", exist_ok=True)
    for name, glb in make.remote(items):
        with open(f"out/{name}.glb", "wb") as f:
            f.write(glb)
        print("guardado out/%s.glb (%d KB)" % (name, len(glb) // 1024))
