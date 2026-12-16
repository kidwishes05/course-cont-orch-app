FROM python:3.11-slim
LABEL maintainer="pantyukhov@lab.local"
LABEL version="1.0"
WORKDIR /app
ENV PORT=8037
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE ${PORT}
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
