# The team's shared copy of the Latent Risk Auditor on a free Hugging Face Space (2 CPUs, 16 GB).
# The image holds only the software; the app and its data come from a private dataset when it starts
# (boot.py), so nothing private is in this public Space.
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 ffmpeg procps \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 \
    PYTHON_KEYRING_BACKEND=keyrings.alt.file.PlaintextKeyring \
    PORT=7860 HOST=0.0.0.0 TEAM_MODE=1
WORKDIR /home/user

# PyTorch for the CPU (the Space has no GPU; the SAM3 detector runs on the team's Colab GPU)
RUN pip install --no-cache-dir --user torch torchvision --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir --user "numpy>=2.0" "scipy>=1.13" "pandas>=2.2" "matplotlib>=3.9" \
    "fastapi>=0.110" "uvicorn>=0.29" "pillow>=10.0" "ultralytics>=8.3" "lap>=0.5.12" \
    "huggingface_hub>=0.30" "google-colab-cli==0.8.0" keyrings.alt kaggle

COPY --chown=user boot.py /home/user/boot.py
EXPOSE 7860
CMD ["python", "-X", "utf8", "/home/user/boot.py"]
