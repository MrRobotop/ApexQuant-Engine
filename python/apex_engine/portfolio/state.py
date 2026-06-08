"""Portfolio state and exposure calculations."""

from dataclasses import dataclass, field


@dataclass
class Position:
    symbol: str
    quantity: int = 0
    average_price: int = 0
    realized_pnl: int = 0

    @property
    def is_flat(self) -> bool:
        return self.quantity == 0

    def market_value(self, price: int) -> int:
        return self.quantity * price

    def unrealized_pnl(self, price: int) -> int:
        if self.quantity == 0:
            return 0
        return self.quantity * (price - self.average_price)


@dataclass
class PortfolioState:
    cash: int
    base_currency: str = "USD"
    positions: dict[str, Position] = field(default_factory=dict)
    realized_pnl: int = 0
    transaction_costs: int = 0

    def position_for(self, symbol: str) -> Position:
        if symbol not in self.positions:
            self.positions[symbol] = Position(symbol=symbol)
        return self.positions[symbol]

    def position_quantity(self, symbol: str) -> int:
        return self.positions.get(symbol, Position(symbol=symbol)).quantity

    def market_value(self, prices: dict[str, int]) -> int:
        return sum(
            position.market_value(prices[symbol])
            for symbol, position in self.positions.items()
            if symbol in prices
        )

    def unrealized_pnl(self, prices: dict[str, int]) -> int:
        return sum(
            position.unrealized_pnl(prices[symbol])
            for symbol, position in self.positions.items()
            if symbol in prices
        )

    def equity(self, prices: dict[str, int]) -> int:
        return self.cash + self.market_value(prices)

    def gross_exposure(self, prices: dict[str, int]) -> int:
        return sum(
            abs(position.market_value(prices[symbol]))
            for symbol, position in self.positions.items()
            if symbol in prices
        )

    def net_exposure(self, prices: dict[str, int]) -> int:
        return self.market_value(prices)

