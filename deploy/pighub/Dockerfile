ARG PYTHON_IMAGE=python:3.12-slim
FROM ${PYTHON_IMAGE}
WORKDIR /app
ARG PIP_INDEX_URL=https://pypi.org/simple
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --index-url ${PIP_INDEX_URL} -r /app/requirements.txt
COPY src /app/src
COPY config.yaml /app/config.yaml
RUN useradd --system --no-create-home --uid 10001 appuser && \
    mkdir -p /app/memory && chown -R appuser:appuser /app/memory
USER appuser
ENV PYTHONUNBUFFERED=1
CMD ["python", "-m", "src.pig_bot"]
