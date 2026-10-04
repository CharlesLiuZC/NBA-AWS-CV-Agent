FROM python:3.12-slim
RUN pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ numpy opencv-python-headless \
 && pip install --no-cache-dir torch -f https://mirrors.aliyun.com/pytorch-wheels/cpu/ \
 && pip install --no-cache-dir -i https://mirrors.aliyun.com/pypi/simple/ ultralytics
WORKDIR /app
COPY fast_annotator.py .
COPY best.pt /app/weights/best.pt
EXPOSE 8127
CMD ["python", "fast_annotator.py"]
