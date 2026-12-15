"""Recorrido completo del estudio Nexus (circuito lateral) en GPU (Cycles + OptiX en L40S) y su armado para la web.

Por cada formato (h = 1920x1080, v = 1080x1920): se calculan los tramos entre paradas, se reparten en pedazos
entre varias GPU, y al final se arman los videos de cada tramo (ida y regreso) y las fotos de cada parada.
Los cuadros se guardan en el volumen "nexus-estudio"; a la salida (out/recorrido/) solo va lo que usa la web.
"""
import json
import os
import subprocess
import time

import modal

app = modal.App("nexus-estudio-recorrido4")
vol = modal.Volume.from_name("nexus-estudio", create_if_missing=True)
base = (
    modal.Image.debian_slim(python_version="3.13")
    .apt_install("libxrender1", "libxxf86vm1", "libxfixes3", "libxi6", "libxkbcommon0", "libsm6", "libgl1", "libegl1", "libx11-6",
                 "libxext6", "libglib2.0-0", "libgomp1", "ffmpeg")
    .pip_install("bpy==5.3.1", "opencv-python-headless", "numpy")
)
image = base.add_local_dir("estudio3/tex", "/root/estudio4/tex").add_local_dir("estudio3/objs", "/root/estudio4/objs").add_local_dir("estudio4", "/root/estudio4", ignore=["tex", "objs"])
SPP = 256
CHUNK = 40
SIZES = {"h": (1920, 1080), "v": (1080, 1920)}


def run_scene(args, env):
    p = subprocess.run(["python", "/root/estudio4/scene.py", "--", *map(str, args)], env=dict(os.environ, **env), capture_output=True, text=True)
    keep = [l for l in (p.stdout + p.stderr).splitlines() if any(w in l for w in ("cuadro", "plan", "GPU", "rror", "Traceback"))]
    return p.returncode, keep


@app.function(image=image, cpu=2, timeout=900)
def plan(fmt):
    code, log = run_scene(["plan", "/tmp/plan"], {"FORMATO": fmt})
    print("\n".join(log), flush=True)
    return json.load(open(f"/tmp/plan/tramos_{fmt}.json"))


@app.function(image=image, gpu="L40S", volumes={"/vol": vol}, timeout=7200, retries=1)
def render_chunk(fmt, k, a, b):
    rx, ry = SIZES[fmt]
    out = f"/vol/cuadros4/{fmt}"
    os.makedirs(out, exist_ok=True)
    t = time.time()
    code, log = run_scene(["tramo", out, k, a, b], {"GPU": "1", "FORMATO": fmt, "SPP": str(SPP), "RX": str(rx), "RY": str(ry)})
    vol.commit()
    msg = f"{fmt} tramo {k} [{a},{b}) en {round(time.time() - t)} s, código {code}"
    print(msg, *[l for l in log if "rror" in l or "Traceback" in l], flush=True)
    return msg


@app.function(image=base, cpu=8, memory=16384, volumes={"/vol": vol}, timeout=3600)
def armar(fmt, tramos):
    """Videos H.264 por tramo (ida y regreso, clave cada 15 cuadros, arranque rápido) y fotos WebP de cada parada."""
    import cv2

    vol.reload()
    src = f"/vol/cuadros4/{fmt}"
    files = {}
    tmp = "/tmp/armar"
    os.makedirs(tmp, exist_ok=True)
    w, h = SIZES[fmt]
    small = (1280, 720) if fmt == "h" else (720, 1280)
    for k, t in enumerate(tramos):
        frames = [f"{src}/{fmt}_t{k}_{j:04d}.jpg" for j in range(t["n"])]
        missing = [f for f in frames if not os.path.exists(f)]
        if missing:
            raise RuntimeError(f"faltan {len(missing)} cuadros en el tramo {k}: {missing[:3]}")
        for sentido, lista in (("", frames), ("r", frames[::-1])):
            d = f"{tmp}/{k}{sentido}"
            os.makedirs(d, exist_ok=True)
            for i, f in enumerate(lista):
                dst = f"{d}/{i:04d}.jpg"
                if not os.path.exists(dst):
                    os.symlink(f, dst)
            for tag, (vw, vh), crf in (("", (w, h), 22), ("-s", small, 24)):
                out = f"{tmp}/t{k}{sentido}{tag}.mp4"
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", f"{d}/%04d.jpg", "-vf", f"scale={vw}:{vh}:flags=lanczos,setsar=1",
                                "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-g", "15", "-keyint_min", "15", "-pix_fmt", "yuv420p",
                                "-movflags", "+faststart", "-an", out], check=True)
                files[f"{fmt}/t{k}{sentido}{tag}.mp4"] = open(out, "rb").read()
        # foto de cada parada: la primera del primer tramo y la última de cada tramo
        stops = ([(t["desde"], frames[0])] if k == 0 else []) + [(t["hasta"], frames[-1])]
        for name, f in stops:
            img = cv2.imread(f)
            for tag, size, q in (("", (w, h), 82), ("-s", small, 80)):
                im = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
                ok, buf = cv2.imencode(".webp", im, [cv2.IMWRITE_WEBP_QUALITY, q])
                files[f"{fmt}/{name}{tag}.webp"] = buf.tobytes()
    files[f"{fmt}/tramos.json"] = json.dumps(tramos, ensure_ascii=False, indent=1).encode()
    return files


@app.local_entrypoint()
def main(formatos: str = "h,v"):
    fmts = formatos.split(",")
    plans = {f: plan.remote(f) for f in fmts}
    for f, p in plans.items():
        print(f, [(t["desde"], t["hasta"], t["n"]) for t in p], "total", sum(t["n"] for t in p), flush=True)
    tasks = [(f, k, a, min(a + CHUNK, t["n"])) for f, p in plans.items() for k, t in enumerate(p) for a in range(0, t["n"], CHUNK)]
    print("pedazos", len(tasks), flush=True)
    t0 = time.time()
    for msg in render_chunk.starmap(tasks, order_outputs=False):
        print(msg, flush=True)
    print("render listo en", round((time.time() - t0) / 60, 1), "min", flush=True)
    os.makedirs("out/recorrido", exist_ok=True)
    for f in fmts:
        for name, data in armar.remote(f, plans[f]).items():
            path = os.path.join("out/recorrido", name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            open(path, "wb").write(data)
            print("guardado", path, len(data) // 1024, "KB", flush=True)
