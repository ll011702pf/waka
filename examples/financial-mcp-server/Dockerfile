FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ \
    "akshare>=1.16.0" \
    "mcp>=1.9.0,<2.0.0" \
    "pandas>=2.0.0" \
    "tabulate>=0.9.0"

COPY server.py .

EXPOSE 8098

CMD ["python", "server.py"]
