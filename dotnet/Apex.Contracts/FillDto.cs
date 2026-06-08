namespace Apex.Contracts;

public sealed record FillDto(
    string FillId,
    string OrderId,
    string Symbol,
    string Side,
    long Quantity,
    long Price,
    long Commission,
    long Slippage,
    long TimestampNs);
