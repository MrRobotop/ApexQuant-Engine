namespace Apex.Contracts;

public sealed record RunDetails(
    string RunId,
    string Status,
    string ArtifactPath,
    string? Strategy,
    bool SyntheticData,
    long Orders,
    long Fills,
    long RiskBreaches,
    long? FinalEquity,
    IReadOnlyDictionary<string, string> Artifacts,
    IReadOnlyDictionary<string, string> ExecutionAssumptions);
