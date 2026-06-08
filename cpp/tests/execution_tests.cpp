#include "apex/execution.hpp"

#include <cstdlib>
#include <iostream>
#include <string>

namespace {

void expect(bool condition, const char* message) {
    if (!condition) {
        std::cerr << "Test failed: " << message << '\n';
        std::exit(1);
    }
}

}  // namespace

int main() {
    using namespace apex;

    const FillModel model{1, 2};
    const MarketBar bar{
        "APX",
        1,
        100'000'000,
        101'000'000,
        99'500'000,
        100'500'000,
        1'000'000,
    };

    const Order market_buy{"APX", Side::Buy, 100, OrderType::Market, 0};
    const auto market_buy_fill = simulate_fill(market_buy, bar, model);
    expect(market_buy_fill.filled, "market buy should fill");
    expect(market_buy_fill.filled_quantity == 100, "market buy quantity");
    expect(market_buy_fill.price_micros == 100'020'000, "market buy price");
    expect(market_buy_fill.slippage_micros == 20'000, "market buy slippage");
    expect(market_buy_fill.commission_micros == 1'000'000, "market buy commission");

    const Order market_sell{"APX", Side::Sell, 100, OrderType::Market, 0};
    const auto market_sell_fill = simulate_fill(market_sell, bar, model);
    expect(market_sell_fill.filled, "market sell should fill");
    expect(market_sell_fill.price_micros == 99'980'000, "market sell price");

    const Order limit_buy{"APX", Side::Buy, 100, OrderType::Limit, 100'010'000};
    const auto limit_buy_fill = simulate_fill(limit_buy, bar, model);
    expect(limit_buy_fill.filled, "limit buy should fill");
    expect(limit_buy_fill.price_micros == 100'010'000, "limit buy price");

    const Order limit_buy_no_fill{"APX", Side::Buy, 100, OrderType::Limit, 99'000'000};
    const auto no_fill = simulate_fill(limit_buy_no_fill, bar, model);
    expect(!no_fill.filled, "far limit buy should not fill");

    const auto checksum_a = benchmark_fill_cycle(3);
    const auto checksum_b = benchmark_fill_cycle(3);
    expect(checksum_a == checksum_b, "benchmark must be deterministic");

    return 0;
}
