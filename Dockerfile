FROM node:24-trixie-slim

# Chromium draws the frames, ffmpeg makes the video, Python prepares the trips. Mesa lets Chromium use an Intel or AMD graphics card.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates chromium ffmpeg fonts-noto-core libegl1 libgl1-mesa-dri libgles2 osmium-tool \
      python3 python3-numpy python3-scipy python3-requests python3-pyosmium \
 && rm -rf /var/lib/apt/lists/*

# MapLibre draws the map, Puppeteer steers Chromium
WORKDIR /app/web
RUN npm init -y > /dev/null && npm pkg set type=module \
 && npm install --save-exact --no-audit --no-fund maplibre-gl@6.23.1 puppeteer-core@26.3.0

WORKDIR /app
COPY . .

ENV PYTHONUNBUFFERED=1
WORKDIR /data
ENTRYPOINT ["python3", "/app/make.py"]
