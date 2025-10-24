from typing import Dict, Any, List
from ..bot import BasicBot, OrderSide, OrderResponse

def create_oco_order(bot: BasicBot, symbol: str, side: OrderSide, quantity: float, price: float, stop_price: float) -> OrderResponse:
    """
    Place OCO-like orders on Binance USDT-M Futures: take-profit LIMIT + stop-loss STOP.
    Note: Futures lacks native OCO (per API docs); places two independent orders simultaneously.
    For auto-cancel, extend with WebSocket monitoring on fills.
    
    :param bot: Initialized BasicBot instance
    :param symbol: Trading pair
    :param side: BUY or SELL
    :param quantity: Amount (same for both legs)
    :param price: Take-profit limit price
    :param stop_price: Stop-loss trigger price
    :return: OrderResponse with both IDs/details
    """
    if not bot._validate_symbol(symbol):
        return OrderResponse(success=False, message=f"Invalid symbol: {symbol}")
    if not bot._validate_quantity(symbol, quantity):
        return OrderResponse(success=False, message=f"Invalid quantity: {quantity} for {symbol}")
    if not bot._validate_price(symbol, price) or not bot._validate_price(symbol, stop_price):
        return OrderResponse(success=False, message=f"Invalid price/stop: {price}/{stop_price} for {symbol}")
    qty_precision, price_precision = bot.get_precision(symbol)
    formatted_qty = f"{round(quantity, qty_precision):.{qty_precision}f}"
    formatted_price = f"{round(price, price_precision):.{price_precision}f}"
    formatted_stop = f"{round(stop_price, price_precision):.{price_precision}f}"
    stop_limit = stop_price
    if side == OrderSide.SELL:
        stop_limit = round(stop_price * 0.999, price_precision)  
    else: 
        stop_limit = round(stop_price * 1.001, price_precision) 
    formatted_stop_limit = f"{stop_limit:.{price_precision}f}"

    orders: List[Dict[str, Any]] = []
    errors: List[str] = []

    # limit take-profit
    tp_params = {
        'symbol': symbol,
        'side': side.value,
        'type': 'LIMIT',
        'timeInForce': 'GTC',
        'quantity': formatted_qty,
        'price': formatted_price,
    }
    bot._log_request('futures_create_order (OCO TAKE-PROFIT)', tp_params)
    try:
        tp_resp = bot.client.futures_create_order(**tp_params)
        orders.append({'leg': 'TAKE-PROFIT', 'orderId': tp_resp['orderId'], 'details': tp_resp})
        bot._log_response(tp_resp)
    except Exception as e:
        errors.append(f"Take-profit failed: {str(e)}")

    # stop loss
    sl_params = {
        'symbol': symbol,
        'side': side.value,
        'type': 'STOP',
        'timeInForce': 'GTC',
        'quantity': formatted_qty,
        'price': formatted_stop_limit,
        'stopPrice': formatted_stop,
    }
    bot._log_request('futures_create_order (OCO STOP-LOSS)', sl_params)
    try:
        sl_resp = bot.client.futures_create_order(**sl_params)
        orders.append({'leg': 'STOP-LOSS', 'orderId': sl_resp['orderId'], 'details': sl_resp})
        bot._log_response(sl_resp)
    except Exception as e:
        errors.append(f"Stop-loss failed: {str(e)}")

    if errors:
        return OrderResponse(
            success=False,
            message=f"OCO partial success: {len(errors)} errors - {'; '.join(errors)}",
            details={'placed_orders': orders}
        )

    combined_id = f"{orders[0]['orderId']}-{orders[1]['orderId']}"
    return OrderResponse(
        success=True,
        order_id=combined_id,
        message=f"OCO-like {side.value} orders placed for {quantity} {symbol} (take-profit@{price}, stop@{stop_price})",
        details={'orders': orders}
    )