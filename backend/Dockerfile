FROM python:3.12-slim
WORKDIR /opt/backend
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY start.sh ./start.sh
CMD ["sh", "start.sh"]
