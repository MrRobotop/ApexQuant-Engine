namespace Apex.Contracts;

public sealed record OrderDto(
    string OrderId,
    string Symbol,
    string Side,
    long Quantity,
    string OrderType,
    long TimestampNs,
    long? LimitPrice);
