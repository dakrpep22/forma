FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends libreoffice-writer fonts-liberation fonts-crosextra-carlito fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /service
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m forma && mkdir .results && chown forma .results
COPY app.py index.html ./
USER forma
EXPOSE 8765
CMD ["uvicorn","app:app","--host","0.0.0.0","--port","8765"]
