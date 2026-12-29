FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS base

# Reassemble the two Git distribution files offline. Keep the parts out of the runtime image.
FROM base AS weights
WORKDIR /parts
COPY models/mobilenetv2-12.onnx.part1 models/mobilenetv2-12.onnx.part2 ./
RUN cat mobilenetv2-12.onnx.part1 mobilenetv2-12.onnx.part2 > mobilenetv2-12.onnx

FROM base AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 TZ=Europe/Berlin HOME=/tmp MODEL_DIR=/models
WORKDIR /app
COPY requirements.txt LICENSE ./
COPY docs/LIZENZEN.md docs/SOURCES.md /app/docs/
RUN python -m pip install --no-cache-dir --disable-pip-version-check --require-hashes --only-binary=:all: -r requirements.txt && python -m pip check
COPY models/LICENSE models/NOTICE models/brisque_model_live.yml models/brisque_range_live.yml /models/
COPY --from=weights /parts/mobilenetv2-12.onnx /models/mobilenetv2-12.onnx
COPY scripts/fetch_models.py /app/scripts/fetch_models.py
COPY pdc/ /app/pdc/
RUN chmod -R a+rX /app /models
FROM runtime AS validation
COPY tests/ /app/tests/
COPY scripts/host.py /app/scripts/host.py
RUN chmod -R a+rX /app/scripts /app/tests
USER 65534:65534
RUN python scripts/fetch_models.py --root /models && python -m unittest discover -s tests -v && python -c 'from pdc import __version__; print(__version__)' > /tmp/validated-version
FROM runtime
LABEL org.opencontainers.image.source="https://github.com/Jefkeny/photo-deduplication-center" \
      org.opencontainers.image.description="Photo Deduplication Center – lokale Fotoanalyse mit Weboberfläche und Quarantäne" \
      org.opencontainers.image.title="Photo Deduplication Center"
COPY --from=validation /tmp/validated-version /app/validated-version
USER 65534:65534
EXPOSE 8080
ENTRYPOINT ["python","-m","pdc"]
CMD ["web"]
