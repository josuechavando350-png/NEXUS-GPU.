"""Prueba de conexión: pide una tarjeta gráfica T4 en Modal y devuelve nvidia-smi."""
import os
import subprocess

import modal

app = modal.App("nexus-gpu-test")


@app.function(gpu="T4", timeout=300)
def check():
    return subprocess.run(["nvidia-smi"], capture_output=True, text=True).stdout


@app.local_entrypoint()
def main():
    out = check.remote()
    print(out)
    os.makedirs("out", exist_ok=True)
    with open("out/nvidia-smi.txt", "w") as f:
        f.write(out)
# corrida 2026-12-14T23:30:58Z
