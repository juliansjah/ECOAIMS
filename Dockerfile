# =============================================================================
# ECOAIMS Backend — Dockerfile
# Base: python:3.12-slim
# Entry: uvicorn api.app_factory:app --host 0.0.0.0 --port 8008
# =============================================================================

FROM python:3.12-slim

# ── System dependencies ──────────────────────────────────────────────────────
# TensorFlow requires libopenblas / liblapack at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libopenblas-dev \
    liblapack-dev \
    && rm -rf /var/lib/apt/lists/*

# ── Working directory ────────────────────────────────────────────────────────
WORKDIR /app

# ── Python dependencies ──────────────────────────────────────────────────────
# Install semua dependensi termasuk SciPy<1.13 (kompatibel dengan NumPy 1.x)
# NumPy dijaga di <2.0.0 karena TensorFlow 2.16.x compiled dengan NumPy 1.x ABI
# SciPy <1.13 menggunakan np.trapz (bukan np.trapezoid) → kompatibel dengan NumPy 1.x
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ── Application code ─────────────────────────────────────────────────────────
COPY . .

# ── Runtime directory for SQLite database ────────────────────────────────────
RUN mkdir -p /app/.run

# ── Environment defaults ─────────────────────────────────────────────────────
ENV SQLITE_PATH=/app/.run/ecoaims.db
ENV ECOAIMS_ALLOWED_ORIGINS=http://localhost:8050,http://127.0.0.1:8050,http://frontend:8050
ENV ECOAIMS_AUTH_ENABLED=false

# ── Runtime ──────────────────────────────────────────────────────────────────
# Port used by uvicorn (can be overridden via --port or env)
EXPOSE 8008

# Default command — override --port / --host via docker run args if needed.
CMD ["uvicorn", "api.app_factory:app", "--host", "0.0.0.0", "--port", "8008"]
