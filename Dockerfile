# collect pip dependencies into a virtualenv, which we'll copy into the prod stage
FROM python:3.14 AS pip-dependencies
ENV VIRTUAL_ENV="/opt/venv"
RUN python -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
WORKDIR /pip-dependencies
COPY scripts/ ./scripts
COPY pyproject.toml .
RUN pip install .
# mip's solver ships an unused ~400MB debug build
RUN rm -rf "$VIRTUAL_ENV"/lib/python*/site-packages/cbcbox/cbc_dist_debug*
RUN setup_nltk

FROM python:3.14-slim AS prod
# ffmpeg: for discord audio
# postgresql-client: libpq for psycopg2, pg_dump/psql for !pg dump and !pg restore; keep the server pinned to the same major
# fortune/cowsay: for !fortune command
# graphviz: for /satisfy solution graph rendering
RUN apt-get update && apt-get -y install --no-install-recommends \
    ffmpeg \
    postgresql-client \
    fortune-mod fortunes cowsay \
    graphviz \
  && apt-get clean && rm -rf /var/lib/apt/lists/*
ENV PATH="$PATH:/usr/games"
ENV VIRTUAL_ENV="/opt/venv"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
# https://man7.org/linux/man-pages/man3/mallopt.3.html (M_ARENA_MAX)
ENV MALLOC_ARENA_MAX="2"
WORKDIR /duckbot
COPY --from=pip-dependencies "$VIRTUAL_ENV" "$VIRTUAL_ENV"
COPY alembic.ini .
COPY resources/ ./resources
COPY duckbot/ ./duckbot
ENV RUN_MIGRATIONS="true"
ENTRYPOINT [ "python" ]
CMD [ "-u", "-m", "duckbot" ]
