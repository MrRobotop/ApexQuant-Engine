using Apex.Api;
using Apex.Contracts;
using Microsoft.AspNetCore.Http.Json;
using System.Text.Json;

var builder = WebApplication.CreateBuilder(args);
builder.Services.Configure<JsonOptions>(options =>
{
    options.SerializerOptions.PropertyNamingPolicy = JsonNamingPolicy.CamelCase;
});
builder.Services.AddSingleton(serviceProvider =>
{
    var configuration = serviceProvider.GetRequiredService<IConfiguration>();
    var artifactRoot = configuration["Apex:ArtifactRoot"]
        ?? configuration["APEX_ARTIFACT_ROOT"]
        ?? ArtifactStore.DefaultArtifactRoot(builder.Environment.ContentRootPath);

    return new ArtifactStore(artifactRoot);
});

var app = builder.Build();

app.MapGet("/health", () => Results.Ok(new
{
    status = "ok",
    service = "Apex.Api",
    version = "0.1.0"
}));

app.MapGet("/runs", (ArtifactStore store) => Results.Ok(store.ListRuns()));

app.MapGet("/runs/{runId}", (string runId, ArtifactStore store) =>
{
    var run = store.GetRun(runId);
    return run is null
        ? Results.NotFound(new { error = "run_not_found", runId })
        : Results.Ok(run);
});

app.MapGet("/runs/{runId}/orders", (string runId, ArtifactStore store) =>
{
    var orders = store.GetOrders(runId);
    return orders is null
        ? Results.NotFound(new { error = "run_not_found", runId })
        : Results.Ok(orders);
});

app.MapGet("/runs/{runId}/fills", (string runId, ArtifactStore store) =>
{
    var fills = store.GetFills(runId);
    return fills is null
        ? Results.NotFound(new { error = "run_not_found", runId })
        : Results.Ok(fills);
});

app.MapGet("/runs/{runId}/metrics", (string runId, ArtifactStore store) =>
{
    var metrics = store.GetMetrics(runId);
    return metrics is null
        ? Results.NotFound(new { error = "run_not_found", runId })
        : Results.Ok(metrics);
});

app.MapPost("/backtests", (BacktestRequest request) =>
{
    if (string.IsNullOrWhiteSpace(request.Strategy))
    {
        return Results.BadRequest(new { error = "strategy_required" });
    }

    var response = new BacktestResponse(
        Guid.NewGuid().ToString("N"),
        "dry_run_not_executed",
        "Backtest orchestration is not wired in this API phase. No run artifacts were created.",
        request.Strategy,
        request.ConfigPath,
        request.OutputPath,
        false);

    return Results.Accepted($"/backtests/{response.RequestId}", response);
});

app.Run();

public partial class Program
{
}
