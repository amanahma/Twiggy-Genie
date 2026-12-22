FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/scripts ./scripts
COPY prepare_dataset.py ./prepare_dataset.py
COPY twiggy_genie_v1 ./twiggy_genie_v1

RUN groupadd --system twiggy && useradd --system --gid twiggy --create-home twiggy
USER twiggy

CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
