import math
from typing import Dict, Any
from .bot import BasicBot, OrderSide, OrderResponse

def create_market_order(bot: BasicBot, symbol: str, side: OrderSide, quantity: float) -> OrderResponse:
    if not bot._validate_symbol(symbol):
        return OrderResponse(success=False, message=f"Invalid symbol: {symbol}")
    if not bot._validate_quantity(symbol, quantity):
        return OrderResponse(success=False, message=f"Invalid quantity: {quantity} for {symbol}")
    info = bot.symbol_info_cache.get(symbol, {})
    step_size = float(next(f['stepSize'] for f in info['filters'] if f['filterType'] == 'LOT_SIZE'))
    precision = abs(int(round(math.log10(step_size))))
    quantity = round(quantity, precision)

    params = {
        'symbol': symbol,
        'side': side.value,
        'type': 'MARKET',
        'quantity': f"{quantity:.{precision}f}"
    }
    bot._log_request('futures_create_order (MARKET)', params)

    try:
        response = bot.client.create_order(**params)
        bot._log_response(response)
        return OrderResponse(
            success=True,
            order_id=response['orderId'],
            message=f"Market {side.value} order placed for {quantity} {symbol}",
            details=response
        )
    except Exception as e:
        return bot._handle_error(e)