"""Muestra rápida del movimiento (tramo del logo al busto, y del busto a la computadora) en GPU a baja resolución."""
import os
import subprocess

import modal

app = modal.App("nexus-estudio-muestra4")
base = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("libxrender1", "libxxf86vm1", "libxfixes3", "libxi6", "libxkbcommon0", "libsm6", "libgl1", "libegl1", "libx11-6",
                 "libxext6", "libglib2.0-0", "libgomp1", "ffmpeg")
    .pip_install("bpy==5.3.1", "opencv-python-headless", "numpy")
)
image = base.add_local_dir("estudio3/tex", "/root/estudio4/tex").add_local_dir("estudio3/objs", "/root/estudio4/objs").add_local_dir("estudio4", "/root/estudio4", ignore=["tex", "objs"])


@app.function(image=image, gpu="L40S", timeout=3600)
def tramo(fmt, k, a, b):
    rx, ry = (960, 540) if fmt == "h" else (540, 960)
    env = dict(os.environ, GPU="1", FORMATO=fmt, SPP="64", RX=str(rx), RY=str(ry))
    p = subprocess.run(["python", "/root/estudio4/scene.py", "--", "tramo", "/tmp/f", str(k), str(a), str(b)], env=env, capture_output=True, text=True)
    print("\n".join(l for l in (p.stdout + p.stderr).splitlines() if "rror" in l or "Traceback" in l)[-2000:], flush=True)
    return {f: open(os.path.join("/tmp/f", f), "rb").read() for f in os.listdir("/tmp/f") if f.endswith(".jpg")}


@app.function(image=base, cpu=4, timeout=900)
def encode(frames):
    os.makedirs("/tmp/m", exist_ok=True)
    for n, d in frames.items():
        open(os.path.join("/tmp/m", n), "wb").write(d)
    lst = "/tmp/m/lista.txt"
    with open(lst, "w") as f:
        for k in (0, 1):
            for n in sorted(x for x in frames if x.startswith(f"h_t{k}_")):
                f.write(f"file '/tmp/m/{n}'\nduration 0.0333333\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-r", "30", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "/tmp/m.mp4"], check=True)
    return open("/tmp/m.mp4", "rb").read()


@app.local_entrypoint()
def main():
    jobs = [("h", k, a, a + 50) for k in (0, 1) for a in range(0, 202, 50)]
    frames = {}
    for files in tramo.starmap(jobs):
        frames.update(files)
    os.makedirs("out/muestra", exist_ok=True)
    open("out/muestra/muestra_movimiento.mp4", "wb").write(encode.remote(frames))
    print("listo", len(frames), "cuadros")
# 1797310640
