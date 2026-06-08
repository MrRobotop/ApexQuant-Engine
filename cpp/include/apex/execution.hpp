#pragma once

#include <cstdint>
#include <string>

namespace apex {

enum class Side {
    Buy,
    Sell,
};

enum class OrderType {
    Market,
    Limit,
};

struct Order {
    std::string symbol;
    Side side;
    std::int64_t quantity;
    OrderType type;
    std::int64_t limit_price_micros;
};

struct MarketBar {
    std::string symbol;
    std::int64_t timestamp_ns;
    std::int64_t open_micros;
    std::int64_t high_micros;
    std::int64_t low_micros;
    std::int64_t close_micros;
    std::int64_t volume;
};

struct Fill {
    bool filled;
    std::int64_t filled_quantity;
    std::int64_t price_micros;
    std::int64_t commission_micros;
    std::int64_t slippage_micros;
};

struct FillModel {
    std::int64_t commission_bps;
    std::int64_t slippage_bps;
};

Fill simulate_fill(const Order& order, const MarketBar& bar, const FillModel& model);
std::int64_t benchmark_fill_cycle(std::int64_t iterations);

}  // namespace apex
