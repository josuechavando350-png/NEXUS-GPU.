"""Prueba de velocidad: unas tomas del estudio en una GPU L40S con Cycles (OptiX/CUDA) para estimar el costo del recorrido."""
import os
import subprocess
import time

import modal

app = modal.App("nexus-estudio-prueba")
image = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("libxrender1", "libxxf86vm1", "libxfixes3", "libxi6", "libxkbcommon0", "libsm6", "libgl1", "libegl1", "libx11-6",
                 "libxext6", "libglib2.0-0", "libgomp1")
    .pip_install("bpy==5.3.1", "opencv-python-headless", "numpy")
    .add_local_dir("estudio3", "/root/estudio3")
)


@app.function(gpu="L40S", image=image, timeout=3600)
def tomas(names, spp, rx, ry, fmt):
    env = dict(os.environ, GPU="1", SPP=str(spp), RX=str(rx), RY=str(ry), FORMATO=fmt, TOMAS=names, EXPOSURE="0.9")
    t = time.time()
    p = subprocess.run(["python", "/root/estudio3/scene.py", "--", "tomas", "/tmp/out"], env=env, capture_output=True, text=True)
    log = "\n".join(l for l in (p.stdout + p.stderr).splitlines() if any(w in l for w in ("cuadro", "GPU", "Error", "rror", "Traceback")))
    print(log, flush=True)
    print("total", round(time.time() - t, 1), "s", flush=True)
    return {f: open(os.path.join("/tmp/out", f), "rb").read() for f in sorted(os.listdir("/tmp/out"))}


@app.local_entrypoint()
def main():
    os.makedirs("out", exist_ok=True)
    res = tomas.remote("inicio,busto,web,experiencias,campanas", 256, 1920, 1080, "h")
    for name, data in res.items():
        open(os.path.join("out", name), "wb").write(data)
        print("guardado", name, len(data) // 1024, "KB")
