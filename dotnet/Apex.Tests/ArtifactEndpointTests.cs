using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Apex.Contracts;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Configuration;

namespace Apex.Tests;

public sealed class ArtifactEndpointTests : IDisposable
{
    private readonly string _artifactRoot;
    private readonly WebApplicationFactory<Program> _factory;

    public ArtifactEndpointTests()
    {
        _artifactRoot = Path.Combine(Path.GetTempPath(), "apex-api-tests", Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(Path.Combine(_artifactRoot, "demo"));
        WriteDemoRun(Path.Combine(_artifactRoot, "demo"));

        _factory = new WebApplicationFactory<Program>()
            .WithWebHostBuilder(builder =>
            {
                builder.ConfigureAppConfiguration((_, configuration) =>
                {
                    configuration.AddInMemoryCollection(new Dictionary<string, string?>
                    {
                        ["Apex:ArtifactRoot"] = _artifactRoot
                    });
                });
            });
    }

    [Fact]
    public async Task RunsEndpointReadsManifestSummaries()
    {
        using var client = _factory.CreateClient();

        var runs = await client.GetFromJsonAsync<RunSummary[]>("/runs");

        Assert.NotNull(runs);
        var run = Assert.Single(runs);
        Assert.Equal("demo", run.RunId);
        Assert.Equal("completed", run.Status);
        Assert.Equal("mean_reversion", run.Strategy);
        Assert.True(run.SyntheticData);
        Assert.Equal("artifacts/runs/demo", run.ArtifactPath);
    }

    [Fact]
    public async Task RunDetailEndpointReadsManifest()
    {
        using var client = _factory.CreateClient();

        var run = await client.GetFromJsonAsync<RunDetails>("/runs/demo");

        Assert.NotNull(run);
        Assert.Equal(2, run.Orders);
        Assert.Equal(1, run.Fills);
        Assert.Equal(3, run.RiskBreaches);
        Assert.Equal(1_001_000_000_000, run.FinalEquity);
        Assert.Equal("next_bar_open", run.ExecutionAssumptions["fill_model"]);
    }

    [Fact]
    public async Task OrdersEndpointReadsOrderEvents()
    {
        using var client = _factory.CreateClient();

        var orders = await client.GetFromJsonAsync<OrderDto[]>("/runs/demo/orders");

        Assert.NotNull(orders);
        var order = Assert.Single(orders);
        Assert.Equal("order-1", order.OrderId);
        Assert.Equal("APX", order.Symbol);
        Assert.Equal("buy", order.Side);
        Assert.Equal(100, order.Quantity);
        Assert.Equal("market", order.OrderType);
        Assert.Null(order.LimitPrice);
    }

    [Fact]
    public async Task FillsEndpointReadsFillEvents()
    {
        using var client = _factory.CreateClient();

        var fills = await client.GetFromJsonAsync<FillDto[]>("/runs/demo/fills");

        Assert.NotNull(fills);
        var fill = Assert.Single(fills);
        Assert.Equal("fill-1", fill.FillId);
        Assert.Equal("order-1", fill.OrderId);
        Assert.Equal(10_025_000, fill.Price);
        Assert.Equal(100, fill.Commission);
        Assert.Equal(250, fill.Slippage);
    }

    [Fact]
    public async Task MetricsEndpointReadsManifestCounts()
    {
        using var client = _factory.CreateClient();

        var metrics = await client.GetFromJsonAsync<MetricsDto>("/runs/demo/metrics");

        Assert.NotNull(metrics);
        Assert.Equal("manifest.json", metrics.Source);
        Assert.Equal(2, metrics.Orders);
        Assert.Equal(1, metrics.Fills);
        Assert.Equal(3, metrics.RiskBreaches);
        Assert.Equal(1_001_000_000_000, metrics.FinalEquity);
    }

    [Fact]
    public async Task BacktestPostReturnsHonestDryRunResponse()
    {
        using var client = _factory.CreateClient();

        using var response = await client.PostAsJsonAsync("/backtests", new BacktestRequest(
            "mean_reversion",
            "configs/backtest.yaml",
            "artifacts/runs/demo_api"));

        Assert.Equal(HttpStatusCode.Accepted, response.StatusCode);
        var body = await response.Content.ReadFromJsonAsync<BacktestResponse>();
        Assert.NotNull(body);
        Assert.Equal("dry_run_not_executed", body.Status);
        Assert.False(body.ResultsCreated);
    }

    [Fact]
    public async Task PathTraversalRunIdIsRejected()
    {
        using var client = _factory.CreateClient();

        using var response = await client.GetAsync("/runs/../demo");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    public void Dispose()
    {
        _factory.Dispose();
        if (Directory.Exists(_artifactRoot))
        {
            Directory.Delete(_artifactRoot, recursive: true);
        }
    }

    private static void WriteDemoRun(string runDirectory)
    {
        File.WriteAllText(Path.Combine(runDirectory, "manifest.json"), """
        {
          "run_id": "demo",
          "status": "completed",
          "synthetic_data": true,
          "strategy": "mean_reversion",
          "orders": 2,
          "fills": 1,
          "risk_breaches": 3,
          "final_equity": 1001000000000,
          "execution_assumptions": {
            "fill_model": "next_bar_open",
            "commission_model": "bps",
            "slippage_model": "fixed_bps"
          },
          "artifacts": {
            "event_log": "event_log.jsonl",
            "orders": "orders.parquet",
            "fills": "fills.parquet"
          }
        }
        """);

        File.WriteAllText(Path.Combine(runDirectory, "event_log.jsonl"), string.Join(Environment.NewLine, new[]
        {
            JsonSerializer.Serialize(new
            {
                schema_version = 1,
                sequence = 1,
                event_id = "event-1",
                run_id = "demo",
                timestamp_ns = 1_700_000_000_000_000_000,
                kind = "order",
                @event = new
                {
                    order_id = "order-1",
                    symbol = "APX",
                    timestamp_ns = 1_700_000_000_000_000_000,
                    side = "buy",
                    quantity = 100,
                    order_type = "market",
                    limit_price = (long?)null
                }
            }),
            JsonSerializer.Serialize(new
            {
                schema_version = 1,
                sequence = 2,
                event_id = "event-2",
                run_id = "demo",
                timestamp_ns = 1_700_000_001_000_000_000,
                kind = "fill",
                @event = new
                {
                    fill_id = "fill-1",
                    order_id = "order-1",
                    symbol = "APX",
                    timestamp_ns = 1_700_000_001_000_000_000,
                    side = "buy",
                    quantity = 100,
                    price = 10_025_000,
                    commission = 100,
                    slippage = 250
                }
            })
        }) + Environment.NewLine);
    }
}
