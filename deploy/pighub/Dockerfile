ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE}
WORKDIR /app
ARG PIP_INDEX_URL=https://pypi.org/simple
RUN pip install --no-cache-dir --index-url ${PIP_INDEX_URL} httpx PyYAML python-dotenv
COPY src /app/src
COPY config.yaml /app/config.yaml
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "src.pig_bot"]
