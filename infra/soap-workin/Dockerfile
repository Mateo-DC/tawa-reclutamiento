FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir defusedxml==0.7.1
COPY servidor.py .
USER 65532:65532
EXPOSE 8090
CMD ["python", "-u", "servidor.py"]
