FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m desk && mkdir var && chown desk var
COPY parcel parcel
COPY web web
USER desk
EXPOSE 8766
ENV PYTHONUNBUFFERED=1
HEALTHCHECK --interval=3s --timeout=2s --start-period=5s --retries=5 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8766/health',timeout=2)"
CMD ["python","-m","uvicorn","parcel.api:app","--host","0.0.0.0","--port","8766"]
