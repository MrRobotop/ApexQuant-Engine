namespace Apex.Contracts;

public sealed record MetricsDto(
    string RunId,
    bool SyntheticData,
    string? Strategy,
    long Orders,
    long Fills,
    long RiskBreaches,
    long? FinalEquity,
    string Source);
