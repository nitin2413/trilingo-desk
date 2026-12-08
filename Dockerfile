FROM python:3.13-slim
WORKDIR /desk
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=:all: -r requirements.txt && useradd --create-home desk && mkdir instance && chown desk instance
COPY app app
COPY data data
COPY settings.toml .
USER desk
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--no-proxy-headers"]
