FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/home/mind/.cache/huggingface OMP_NUM_THREADS=2 \
    TOKENIZERS_PARALLELISM=false
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 mind \
    && install -d -o mind -g mind /app/data /home/mind/.cache/huggingface
COPY requirements.txt .
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.8.0+cpu
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY . ./backend/
USER mind
EXPOSE 8765
CMD ["python","-m","uvicorn","main:app","--app-dir","backend","--host","0.0.0.0","--port","8765","--workers","1"]
