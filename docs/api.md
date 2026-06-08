# Apex API

The .NET API exposes local Apex run artifacts over HTTP. It is an inspection and orchestration boundary for deterministic research workflows, not a live trading service.

## Run

```bash
dotnet run --project dotnet/Apex.Api
```

By default the API reads run folders from `artifacts/runs`. Tests and custom deployments can override this with configuration key `Apex:ArtifactRoot` or environment variable `APEX_ARTIFACT_ROOT`.

## Endpoints

### `GET /health`

Returns API service status.

### `GET /runs`

Lists run directories that contain `manifest.json`.

Output includes:

- `runId`
- `status`
- `artifactPath`
- `createdAtUtc`
- `strategy`
- `syntheticData`

### `GET /runs/{runId}`

Returns manifest-backed run details for one run. The API rejects path traversal values and only resolves direct child directories under the configured artifact root.

Output includes:

- run status and strategy
- synthetic data flag
- order, fill, and risk breach counts
- final equity if present
- artifact paths from the manifest
- execution assumptions from the manifest

### `GET /runs/{runId}/orders`

Reads `order` events from `event_log.jsonl` and returns typed order DTOs. This endpoint does not parse `orders.parquet` yet, so it exposes the event-log order payload rather than the full order lifecycle table.

### `GET /runs/{runId}/fills`

Reads `fill` events from `event_log.jsonl` and returns typed fill DTOs, including price, commission, slippage, and timestamp fields.

### `GET /runs/{runId}/metrics`

Returns manifest-backed counts and final equity. The source is reported as `manifest.json`; richer performance statistics remain in generated Markdown reports and Python analytics artifacts.

### `POST /backtests`

Accepts a `BacktestRequest`:

```json
{
  "strategy": "mean_reversion",
  "configPath": "configs/backtest.yaml",
  "outputPath": "artifacts/runs/demo_api"
}
```

Current response is an honest dry-run acknowledgement:

```json
{
  "status": "dry_run_not_executed",
  "resultsCreated": false
}
```

This endpoint does not fabricate results or create run artifacts in this phase. Real orchestration can be added later by calling the Apex CLI and returning a tracked run state.

## Constraints

- No broker credentials are required or accepted.
- No live broker integration is implemented.
- No endpoint submits real orders.
- API responses should expose project-relative artifact paths, not host absolute paths.
- Synthetic run results must remain labeled as synthetic.
