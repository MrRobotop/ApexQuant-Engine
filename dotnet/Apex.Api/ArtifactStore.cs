using System.Globalization;
using System.Text.Json;
using Apex.Contracts;

namespace Apex.Api;

public sealed class ArtifactStore
{
    private readonly string _artifactRoot;
    private readonly string _projectRoot;

    public ArtifactStore(string artifactRoot)
    {
        _artifactRoot = Path.GetFullPath(artifactRoot);
        _projectRoot = InferProjectRoot(_artifactRoot);
    }

    public static string DefaultArtifactRoot(string contentRootPath)
    {
        var directory = new DirectoryInfo(contentRootPath);
        while (directory is not null)
        {
            if (File.Exists(Path.Combine(directory.FullName, "AGENTS.md")))
            {
                return Path.Combine(directory.FullName, "artifacts", "runs");
            }

            directory = directory.Parent;
        }

        return Path.GetFullPath(Path.Combine(contentRootPath, "..", "..", "..", "artifacts", "runs"));
    }

    public IReadOnlyList<RunSummary> ListRuns()
    {
        if (!Directory.Exists(_artifactRoot))
        {
            return Array.Empty<RunSummary>();
        }

        return Directory.EnumerateDirectories(_artifactRoot)
            .Select(GetRunSummary)
            .OfType<RunSummary>()
            .OrderBy(run => run.RunId, StringComparer.Ordinal)
            .ToArray();
    }

    public RunDetails? GetRun(string runId)
    {
        var runDirectory = GetRunDirectory(runId);
        if (runDirectory is null)
        {
            return null;
        }

        using var manifest = ReadManifest(runDirectory);
        if (manifest is null)
        {
            return null;
        }

        var root = manifest.RootElement;
        var artifacts = ReadStringMap(root, "artifacts");
        var assumptions = ReadStringMap(root, "execution_assumptions");

        return new RunDetails(
            GetString(root, "run_id") ?? runId,
            GetString(root, "status") ?? "unknown",
            RelativeRunPath(runDirectory),
            GetString(root, "strategy"),
            GetBool(root, "synthetic_data"),
            GetLong(root, "orders") ?? 0,
            GetLong(root, "fills") ?? 0,
            GetLong(root, "risk_breaches") ?? 0,
            GetLong(root, "final_equity"),
            artifacts,
            assumptions);
    }

    public IReadOnlyList<OrderDto>? GetOrders(string runId)
    {
        var runDirectory = GetRunDirectory(runId);
        if (runDirectory is null)
        {
            return null;
        }

        var eventLog = GetEventLogPath(runDirectory);
        if (eventLog is null)
        {
            return Array.Empty<OrderDto>();
        }

        return ReadEvents(eventLog, "order", ParseOrder).ToArray();
    }

    public IReadOnlyList<FillDto>? GetFills(string runId)
    {
        var runDirectory = GetRunDirectory(runId);
        if (runDirectory is null)
        {
            return null;
        }

        var eventLog = GetEventLogPath(runDirectory);
        if (eventLog is null)
        {
            return Array.Empty<FillDto>();
        }

        return ReadEvents(eventLog, "fill", ParseFill).ToArray();
    }

    public MetricsDto? GetMetrics(string runId)
    {
        var run = GetRun(runId);
        if (run is null)
        {
            return null;
        }

        return new MetricsDto(
            run.RunId,
            run.SyntheticData,
            run.Strategy,
            run.Orders,
            run.Fills,
            run.RiskBreaches,
            run.FinalEquity,
            "manifest.json");
    }

    private RunSummary? GetRunSummary(string runDirectory)
    {
        using var manifest = ReadManifest(runDirectory);
        if (manifest is null)
        {
            return null;
        }

        var root = manifest.RootElement;
        return new RunSummary(
            GetString(root, "run_id") ?? Path.GetFileName(runDirectory),
            GetString(root, "status") ?? "unknown",
            RelativeRunPath(runDirectory),
            Directory.GetCreationTimeUtc(runDirectory),
            GetString(root, "strategy"),
            GetBool(root, "synthetic_data"));
    }

    private string? GetRunDirectory(string runId)
    {
        if (string.IsNullOrWhiteSpace(runId) || Path.GetFileName(runId) != runId)
        {
            return null;
        }

        var candidate = Path.GetFullPath(Path.Combine(_artifactRoot, runId));
        if (!IsWithinDirectory(candidate, _artifactRoot) || !Directory.Exists(candidate))
        {
            return null;
        }

        return candidate;
    }

    private JsonDocument? ReadManifest(string runDirectory)
    {
        var manifestPath = Path.Combine(runDirectory, "manifest.json");
        if (!File.Exists(manifestPath))
        {
            return null;
        }

        return JsonDocument.Parse(File.ReadAllText(manifestPath));
    }

    private string? GetEventLogPath(string runDirectory)
    {
        using var manifest = ReadManifest(runDirectory);
        if (manifest is not null)
        {
            var artifacts = ReadStringMap(manifest.RootElement, "artifacts");
            if (artifacts.TryGetValue("event_log", out var configuredPath))
            {
                var resolvedPath = ResolveArtifactPath(runDirectory, configuredPath);
                if (resolvedPath is not null && File.Exists(resolvedPath))
                {
                    return resolvedPath;
                }
            }
        }

        var defaultPath = Path.Combine(runDirectory, "event_log.jsonl");
        return File.Exists(defaultPath) ? defaultPath : null;
    }

    private string? ResolveArtifactPath(string runDirectory, string configuredPath)
    {
        if (string.IsNullOrWhiteSpace(configuredPath))
        {
            return null;
        }

        if (Path.IsPathRooted(configuredPath))
        {
            var fullPath = Path.GetFullPath(configuredPath);
            return IsWithinDirectory(fullPath, _artifactRoot) ? fullPath : null;
        }

        var projectPath = Path.GetFullPath(Path.Combine(_projectRoot, configuredPath));
        if (IsWithinDirectory(projectPath, _artifactRoot))
        {
            return projectPath;
        }

        var runPath = Path.GetFullPath(Path.Combine(runDirectory, configuredPath));
        if (IsWithinDirectory(runPath, runDirectory))
        {
            return runPath;
        }

        var fileNameOnly = Path.Combine(runDirectory, Path.GetFileName(configuredPath));
        return IsWithinDirectory(fileNameOnly, runDirectory) ? fileNameOnly : null;
    }

    private static IEnumerable<T> ReadEvents<T>(string eventLogPath, string kind, Func<JsonElement, T?> parser)
    {
        foreach (var line in File.ReadLines(eventLogPath))
        {
            if (string.IsNullOrWhiteSpace(line))
            {
                continue;
            }

            using var document = JsonDocument.Parse(line);
            var root = document.RootElement;
            if (!StringEquals(root, "kind", kind) || !root.TryGetProperty("event", out var eventElement))
            {
                continue;
            }

            var parsed = parser(eventElement);
            if (parsed is not null)
            {
                yield return parsed;
            }
        }
    }

    private static OrderDto? ParseOrder(JsonElement element)
    {
        var orderId = GetString(element, "order_id");
        var symbol = GetString(element, "symbol");
        var side = GetString(element, "side");
        var orderType = GetString(element, "order_type");
        var quantity = GetLong(element, "quantity");
        var timestampNs = GetLong(element, "timestamp_ns");

        if (orderId is null || symbol is null || side is null || orderType is null || quantity is null || timestampNs is null)
        {
            return null;
        }

        return new OrderDto(
            orderId,
            symbol,
            side,
            quantity.Value,
            orderType,
            timestampNs.Value,
            GetLong(element, "limit_price"));
    }

    private static FillDto? ParseFill(JsonElement element)
    {
        var fillId = GetString(element, "fill_id");
        var orderId = GetString(element, "order_id");
        var symbol = GetString(element, "symbol");
        var side = GetString(element, "side");
        var quantity = GetLong(element, "quantity");
        var price = GetLong(element, "price");
        var commission = GetLong(element, "commission");
        var slippage = GetLong(element, "slippage");
        var timestampNs = GetLong(element, "timestamp_ns");

        if (fillId is null || orderId is null || symbol is null || side is null ||
            quantity is null || price is null || commission is null || slippage is null || timestampNs is null)
        {
            return null;
        }

        return new FillDto(
            fillId,
            orderId,
            symbol,
            side,
            quantity.Value,
            price.Value,
            commission.Value,
            slippage.Value,
            timestampNs.Value);
    }

    private static IReadOnlyDictionary<string, string> ReadStringMap(JsonElement root, string propertyName)
    {
        if (!root.TryGetProperty(propertyName, out var element) || element.ValueKind != JsonValueKind.Object)
        {
            return new Dictionary<string, string>();
        }

        return element.EnumerateObject()
            .ToDictionary(property => property.Name, property => ElementToString(property.Value), StringComparer.Ordinal);
    }

    private static string ElementToString(JsonElement element)
    {
        return element.ValueKind switch
        {
            JsonValueKind.String => element.GetString() ?? string.Empty,
            JsonValueKind.Number => element.GetRawText(),
            JsonValueKind.True => "true",
            JsonValueKind.False => "false",
            JsonValueKind.Null => "null",
            _ => element.GetRawText()
        };
    }

    private static string? GetString(JsonElement element, string propertyName)
    {
        if (!element.TryGetProperty(propertyName, out var property) || property.ValueKind == JsonValueKind.Null)
        {
            return null;
        }

        return property.ValueKind == JsonValueKind.String ? property.GetString() : property.GetRawText();
    }

    private static bool GetBool(JsonElement element, string propertyName)
    {
        return element.TryGetProperty(propertyName, out var property) &&
               property.ValueKind is JsonValueKind.True or JsonValueKind.False &&
               property.GetBoolean();
    }

    private static long? GetLong(JsonElement element, string propertyName)
    {
        if (!element.TryGetProperty(propertyName, out var property) || property.ValueKind == JsonValueKind.Null)
        {
            return null;
        }

        if (property.ValueKind == JsonValueKind.Number && property.TryGetInt64(out var value))
        {
            return value;
        }

        if (property.ValueKind == JsonValueKind.String &&
            long.TryParse(property.GetString(), NumberStyles.Integer, CultureInfo.InvariantCulture, out value))
        {
            return value;
        }

        return null;
    }

    private static bool StringEquals(JsonElement element, string propertyName, string expected)
    {
        return element.TryGetProperty(propertyName, out var property) &&
               property.ValueKind == JsonValueKind.String &&
               string.Equals(property.GetString(), expected, StringComparison.Ordinal);
    }

    private static string RelativeRunPath(string runDirectory)
    {
        return Path.Combine("artifacts", "runs", Path.GetFileName(runDirectory)).Replace('\\', '/');
    }

    private static bool IsWithinDirectory(string path, string directory)
    {
        var fullPath = Path.GetFullPath(path).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        var fullDirectory = Path.GetFullPath(directory).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        return fullPath.Equals(fullDirectory, StringComparison.Ordinal) ||
               fullPath.StartsWith(fullDirectory + Path.DirectorySeparatorChar, StringComparison.Ordinal);
    }

    private static string InferProjectRoot(string artifactRoot)
    {
        var directory = new DirectoryInfo(artifactRoot);
        if (string.Equals(directory.Name, "runs", StringComparison.Ordinal) &&
            directory.Parent is { Name: "artifacts" } artifactsDirectory &&
            artifactsDirectory.Parent is not null)
        {
            return artifactsDirectory.Parent.FullName;
        }

        return artifactRoot;
    }
}
