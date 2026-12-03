# Fuse V2G Streamlit on Render — Python 3.12 + Microsoft ODBC Driver 18 for Azure SQL.
# Local Windows still uses run-streamlit-azure.ps1; this image is for Render Docker only.

FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ACCEPT_EULA=Y

# unixODBC + Microsoft ODBC Driver 18 for SQL Server (required by pyodbc → Azure)
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl \
      gnupg \
      apt-transport-https \
      ca-certificates \
      unixodbc \
      unixodbc-dev \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
      | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
      > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update \
    && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Render injects PORT; default 10000 matches common Render Docker convention.
EXPOSE 10000

CMD ["sh", "-c", "streamlit run src/ui/Dashboard.py --server.port ${PORT:-10000} --server.address 0.0.0.0 --server.headless true"]
