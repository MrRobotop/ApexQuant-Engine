FROM python:3.11-slim AS python-base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt pyproject.toml README.md ./
COPY python ./python
COPY tests ./tests

RUN python -m pip install --no-cache-dir --upgrade pip && \
    python -m pip install --no-cache-dir -r requirements.txt && \
    python -m pip install --no-cache-dir -e .

FROM python-base AS app

CMD ["python", "-m", "apex_engine.cli", "demo"]

FROM python-base AS dashboard

CMD ["python", "-m", "apex_engine.cli", "dashboard", "run", "--host", "0.0.0.0", "--port", "8501"]

FROM mcr.microsoft.com/dotnet/sdk:10.0 AS dotnet-build

WORKDIR /src

COPY dotnet ./dotnet

RUN dotnet restore dotnet/Apex.sln && \
    dotnet publish dotnet/Apex.Api/Apex.Api.csproj -c Release -o /out --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:10.0 AS api

WORKDIR /app
ENV ASPNETCORE_URLS=http://0.0.0.0:8080 \
    ASPNETCORE_ENVIRONMENT=Production

COPY --from=dotnet-build /out ./

EXPOSE 8080

ENTRYPOINT ["dotnet", "Apex.Api.dll"]
