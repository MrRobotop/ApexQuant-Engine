namespace Apex.Contracts;

public sealed record BacktestResponse(
    string RequestId,
    string Status,
    string Message,
    string? Strategy,
    string? ConfigPath,
    string? OutputPath,
    bool ResultsCreated);
