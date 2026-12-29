FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY vct_bot ./vct_bot
COPY config ./config
RUN mkdir -p /app/data
VOLUME ["/app/data"]
CMD ["python", "-m", "vct_bot"]
