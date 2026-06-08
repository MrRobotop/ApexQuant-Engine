namespace Apex.Contracts;

public sealed record BacktestRequest(
    string? Strategy,
    string? ConfigPath,
    string? OutputPath);
