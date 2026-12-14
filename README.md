# NEXUS-GPU.
GPU en la nube para Nexus Bot Studio. Cada archivo en `jobs/` es un trabajo que GitHub Actions manda a Modal (tarjeta gráfica) y cuyos resultados quedan como artefacto `out` de la corrida. Las claves de Modal viven en los secretos del repositorio (`MODAL_TOKEN_ID`, `MODAL_TOKEN_SECRET`), nunca en el código.
