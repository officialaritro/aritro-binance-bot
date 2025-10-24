from typing import Dict, Any
from ..bot import BasicBot, OrderSide, OrderResponse

def create_stop_limit_order(
    bot: BasicBot,
    symbol: str,
    side: OrderSide,
    quantity: float,
    stop_price: float,
    limit_price: float,
    time_in_force: str = 'GTC'
) -> OrderResponse:
    """
    Place a stop-limit order on Binance Futures.
    
    A stop-limit order will trigger a limit order when the stop price is reached.
    
    Args:
        bot: Initialized BasicBot instance
        symbol: Trading pair (e.g., 'BTCUSDT')
        side: OrderSide.BUY or OrderSide.SELL
        quantity: Amount to trade
        stop_price: Price that triggers the limit order
        limit_price: Limit price for the triggered order
        time_in_force: Time in force (default: GTC)
        
    Returns:
        OrderResponse with success status and details
        
    Example:
        # Stop-loss: If BTC drops to 40000, sell at 39900
        create_stop_limit_order(bot, 'BTCUSDT', OrderSide.SELL, 0.01, 40000, 39900)
        
        # Stop-buy: If BTC rises to 45000, buy at 45100
        create_stop_limit_order(bot, 'BTCUSDT', OrderSide.BUY, 0.01, 45000, 45100)
    """
    # Validate inputs
    if not bot._validate_symbol(symbol):
        return OrderResponse(
            success=False,
            message=f"Invalid symbol: {symbol}"
        )
    
    if not bot._validate_quantity(symbol, quantity):
        return OrderResponse(
            success=False,
            message=f"Invalid quantity: {quantity} for {symbol}"
        )
    
    if not bot._validate_price(symbol, stop_price):
        return OrderResponse(
            success=False,
            message=f"Invalid stop price: {stop_price} for {symbol}"
        )
    
    if not bot._validate_price(symbol, limit_price):
        return OrderResponse(
            success=False,
            message=f"Invalid limit price: {limit_price} for {symbol}"
        )
    
    if side == OrderSide.SELL:
        if limit_price > stop_price:
            return OrderResponse(
                success=False,
                message=f"For SELL stop-limit, limit price ({limit_price}) should be <= stop price ({stop_price})"
            )
    else: 
        if limit_price < stop_price:
            return OrderResponse(
                success=False,
                message=f"For BUY stop-limit, limit price ({limit_price}) should be >= stop price ({stop_price})"
            )
    qty_precision, price_precision = bot.get_precision(symbol)
    formatted_qty = round(quantity, qty_precision)
    formatted_stop = round(stop_price, price_precision)
    formatted_limit = round(limit_price, price_precision)
    params = {
        'symbol': symbol,
        'side': side.value,
        'type': 'STOP', 
        'timeInForce': time_in_force,
        'quantity': formatted_qty,
        'price': formatted_limit,
        'stopPrice': formatted_stop
    }
    
    bot._log_request('futures_create_order (STOP-LIMIT)', params)
    
    try:
        response = bot.client.futures_create_order(**params)
        bot._log_response(response)
        
        return OrderResponse(
            success=True,
            order_id=str(response.get('orderId', '')),
            message=(
                f"Stop-Limit {side.value} order placed: {formatted_qty} {symbol} "
                f"@ stop={formatted_stop}, limit={formatted_limit}"
            ),
            details=response
        )
    except Exception as e:
        return bot._handle_error(e, "Stop-Limit order failed")