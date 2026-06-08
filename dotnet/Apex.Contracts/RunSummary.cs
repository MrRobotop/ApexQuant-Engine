namespace Apex.Contracts;

public sealed record RunSummary(
    string RunId,
    string Status,
    string ArtifactPath,
    DateTimeOffset CreatedAtUtc,
    string? Strategy,
    bool SyntheticData);
