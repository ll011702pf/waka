FROM python:3.12-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ \
    fastapi \
    uvicorn \
    httpx \
    pyyaml

COPY server.py .

EXPOSE 8099

CMD ["python", "server.py"]
