# One image for every Lambda (api + pipeline steps). TeX Live included for pdflatex.
FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends \
      texlive-latex-base texlive-latex-recommended texlive-latex-extra \
      texlive-fonts-recommended lmodern \
    && rm -rf /var/lib/apt/lists/* /usr/share/doc/*
WORKDIR /var/task
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt awslambdaric
COPY app ./app
COPY seed ./seed
ENTRYPOINT ["python", "-m", "awslambdaric"]
CMD ["app.handlers.api"]
