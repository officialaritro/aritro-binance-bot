from typing import Dict, Any
from .bot import BasicBot, OrderSide, OrderResponse

def create_limit_order(bot: BasicBot, symbol: str, side: OrderSide, quantity: float, price: float) -> OrderResponse:
    """
    Place a limit order.
    
    :param bot: Initialized BasicBot instance
    :param symbol: Trading pair
    :param side: BUY or SELL
    :param quantity: Amount to trade
    :param price: Limit price
    :return: OrderResponse
    """
    if not bot._validate_symbol(symbol):
        return OrderResponse(success=False, message=f"Invalid symbol: {symbol}")
    if not bot._validate_quantity(symbol, quantity):
        return OrderResponse(success=False, message=f"Invalid quantity: {quantity} for {symbol}")
    if not bot._validate_price(symbol, price):
        return OrderResponse(success=False, message=f"Invalid price: {price} for {symbol}")

    params = {
        'symbol': symbol,
        'side': side.value,
        'type': 'LIMIT',
        'timeInForce': 'GTC',  # Good 'Til Canceled
        'quantity': f"{quantity:.3f}",
        'price': f"{price:.2f}",
    }
    bot._log_request('create_order (LIMIT)', params)

    try:
        response = bot.client.create_order(**params)
        bot._log_response(response)
        return OrderResponse(
            success=True,
            order_id=response['orderId'],
            message=f"Limit {side.value} order placed for {quantity} {symbol} at {price}",
            details=response
        )
    except Exception as e:
        return bot._handle_error(e)