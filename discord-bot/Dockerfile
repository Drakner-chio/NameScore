FROM python:3.12-slim
LABEL org.opencontainers.image.title="NameScore Discord bot" \
      org.opencontainers.image.source="https://github.com/Drakner-chio/NameScore" \
      net.unraid.docker.icon="https://raw.githubusercontent.com/Drakner-chio/NameScore/main/media/icon-400.png" \
      net.unraid.docker.webui="http://[IP]:[PORT:8787]/"
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY static ./static
ENV DATA_DIR=/data PORT=8787 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8787
CMD ["python", "bot.py"]
