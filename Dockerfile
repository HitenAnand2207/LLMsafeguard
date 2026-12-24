# The proxy, for a team or a server. Put it behind your own network or gateway:
# it has no login of its own.
FROM python:3.12-slim
WORKDIR /config
COPY pyproject.toml README.md LICENSE /src/
COPY python /src/python
RUN pip install --no-cache-dir /src && rm -r /src && useradd --create-home app
USER app
EXPOSE 4141
ENTRYPOINT ["safeguard"]
CMD ["proxy", "--host", "0.0.0.0"]
