FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y build-essential libpq-dev curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir prophet==1.1.5
# Install CmdStan (required by Prophet's CmdStanPy backend).
# Prophet bundles an incomplete cmdstan-2.33.1 directory that causes path
# validation to fail; removing it forces CmdStanPy to use ~/.cmdstan instead.
RUN python -c "import cmdstanpy; cmdstanpy.install_cmdstan(overwrite=True)" \
    && rm -rf /usr/local/lib/python3.11/site-packages/prophet/stan_model/cmdstan-*
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
