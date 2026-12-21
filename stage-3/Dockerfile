FROM python:3.12-slim
WORKDIR /app
COPY versions.py weights.py planner_policy.py dashboard.py server.py /app/
ENV PORT=8080 DATA_DIR=/data PYTHONUNBUFFERED=1
RUN mkdir -p /data
VOLUME /data
CMD ["python", "/app/server.py"]
