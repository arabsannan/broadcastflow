FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 8000

# Inside a container requests arrive on a non-loopback interface, so the API
# refuses them unless ALLOW_REMOTE=true and ALLOWED_HOSTS are set. There is
# no authentication: never expose this container to a network.

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]