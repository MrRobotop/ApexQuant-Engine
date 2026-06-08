#include "apex/execution.hpp"

#include <algorithm>

namespace apex {

namespace {

std::int64_t slippage_adjustment(const Order& order, const FillModel& model) {
    const auto base_price = order.type == OrderType::Market ? 100'000'000 : order.limit_price_micros;
    const auto absolute_slippage = (base_price * model.slippage_bps) / 10'000;
    return absolute_slippage;
}

std::int64_t commission_cost(const Order& order, const FillModel& model) {
    const auto notional = order.quantity * 100'000'000;
    return (notional * model.commission_bps) / 10'000;
}

}  // namespace

Fill simulate_fill(const Order& order, const MarketBar& bar, const FillModel& model) {
    if (order.quantity <= 0) {
        return {false, 0, 0, 0, 0};
    }

    if (order.type == OrderType::Limit) {
        if (order.side == Side::Buy && bar.low_micros > order.limit_price_micros) {
            return {false, 0, 0, 0, 0};
        }
        if (order.side == Side::Sell && bar.high_micros < order.limit_price_micros) {
            return {false, 0, 0, 0, 0};
        }
    }

    const auto slippage = slippage_adjustment(order, model);
    std::int64_t price = 0;
    if (order.type == OrderType::Market) {
        price = order.side == Side::Buy ? bar.open_micros + slippage : bar.open_micros - slippage;
    } else if (order.side == Side::Buy) {
        price = std::min(order.limit_price_micros, bar.open_micros + slippage);
    } else {
        price = std::max(order.limit_price_micros, bar.open_micros - slippage);
    }

    const auto commission = commission_cost(order, model);
    return {
        true,
        order.quantity,
        price,
        commission,
        slippage,
    };
}

std::int64_t benchmark_fill_cycle(std::int64_t iterations) {
    const Order order{
        "APX",
        Side::Buy,
        100,
        OrderType::Market,
        0,
    };
    const MarketBar bar{
        "APX",
        1,
        100'000'000,
        101'000'000,
        99'500'000,
        100'500'000,
        1'000'000,
    };
    const FillModel model{1, 2};

    std::int64_t checksum = 0;
    for (std::int64_t i = 0; i < iterations; ++i) {
        const auto fill = simulate_fill(order, bar, model);
        checksum += fill.filled_quantity + fill.price_micros + fill.commission_micros + fill.slippage_micros;
    }
    return checksum;
}

}  // namespace apex
