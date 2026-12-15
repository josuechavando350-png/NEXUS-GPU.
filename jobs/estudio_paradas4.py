"""Fotos de las cinco paradas del estudio Nexus (circuito lateral) en GPU, en horizontal y vertical, para aprobarlas antes
de renderizar el recorrido completo."""
import os
import subprocess

import modal

app = modal.App("nexus-estudio-paradas4")
base = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("libxrender1", "libxxf86vm1", "libxfixes3", "libxi6", "libxkbcommon0", "libsm6", "libgl1", "libegl1", "libx11-6",
                 "libxext6", "libglib2.0-0", "libgomp1")
    .pip_install("bpy==5.3.1", "opencv-python-headless", "numpy")
)
image = base.add_local_dir("estudio3/tex", "/root/estudio4/tex").add_local_dir("estudio3/objs", "/root/estudio4/objs").add_local_dir("estudio4", "/root/estudio4", ignore=["tex", "objs"])
SIZES = {"h": (1920, 1080), "v": (1080, 1920)}


@app.function(image=image, gpu="L40S", timeout=1800)
def paradas(fmt, extra=""):
    rx, ry = SIZES[fmt]
    env = dict(os.environ, GPU="1", FORMATO=fmt, SPP="256", RX=str(rx), RY=str(ry))
    for kv in filter(None, extra.split(";")):
        k, v = kv.split("=")
        env[k] = v
    p = subprocess.run(["python", "/root/estudio4/scene.py", "--", "tomas", "/tmp/out"], env=env, capture_output=True, text=True)
    print("\n".join(l for l in (p.stdout + p.stderr).splitlines() if any(w in l for w in ("cuadro", "GPU", "pieza", "rror", "Traceback"))), flush=True)
    return {f: open(os.path.join("/tmp/out", f), "rb").read() for f in os.listdir("/tmp/out") if f.endswith(".jpg")}


@app.local_entrypoint()
def main():
    os.makedirs("out/paradas", exist_ok=True)
    for files in paradas.map(["h", "v"]):
        for name, data in files.items():
            open(os.path.join("out/paradas", name), "wb").write(data)
            print("guardado", name, len(data) // 1024, "KB", flush=True)
# 1797309925
# 1797310139
# 1797314039
