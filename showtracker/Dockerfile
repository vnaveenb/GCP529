# Playwright's image ships Chromium and its system libraries.
# The pip playwright version must match the image tag.
FROM mcr.microsoft.com/playwright/python:v1.49.1-noble
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir . "playwright==1.49.1"
ENV PYTHONUNBUFFERED=1 TZ=Asia/Kolkata
ENTRYPOINT ["showtracker"]
CMD ["run", "--config", "/app/config.yaml"]
