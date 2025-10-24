import time
import threading
from typing import Dict, Any, List
from datetime import datetime, timedelta
from ..bot import BasicBot, OrderSide, OrderResponse

class TWAPOrder:
    """
    TWAP (Time-Weighted Average Price) strategy.
    
    Splits a large order into smaller chunks executed at regular intervals
    to minimize market impact and achieve average price over time.
    """
    
    def __init__(
        self,
        bot: BasicBot,
        symbol: str,
        side: OrderSide,
        total_quantity: float,
        duration_minutes: int,
        num_orders: int = None,
        interval_seconds: int = None
    ):
        self.bot = bot
        self.symbol = symbol
        self.side = side
        self.total_quantity = total_quantity
        self.duration_minutes = duration_minutes
        if num_orders is None and interval_seconds is None:
            # Default: 1 order per minute
            self.num_orders = duration_minutes
            self.interval_seconds = 60
        elif num_orders:
            self.num_orders = num_orders
            self.interval_seconds = (duration_minutes * 60) // num_orders
        else:
            self.interval_seconds = interval_seconds
            self.num_orders = (duration_minutes * 60) // interval_seconds
        
        self.quantity_per_order = total_quantity / self.num_orders
        self.orders_executed: List[Dict[str, Any]] = []
        self.is_running = False
        self.thread = None
        
    def execute(self, async_mode: bool = False) -> OrderResponse:
        if not self.bot._validate_symbol(self.symbol):
            return OrderResponse(
                success=False,
                message=f"Invalid symbol: {self.symbol}"
            )
        
        if not self.bot._validate_quantity(self.symbol, self.quantity_per_order):
            return OrderResponse(
                success=False,
                message=f"Invalid quantity per order: {self.quantity_per_order}"
            )
        
        if async_mode:
            self.is_running = True
            self.thread = threading.Thread(target=self._execute_orders)
            self.thread.start()
            return OrderResponse(
                success=True,
                message=f"TWAP execution started: {self.num_orders} orders over {self.duration_minutes} minutes",
                details={
                    'total_quantity': self.total_quantity,
                    'quantity_per_order': self.quantity_per_order,
                    'num_orders': self.num_orders,
                    'interval_seconds': self.interval_seconds
                }
            )
        else:
            return self._execute_orders()
    
    def _execute_orders(self) -> OrderResponse:
        start_time = datetime.now()
        self.bot.logger.info(
            f"Starting TWAP execution: {self.num_orders} orders of {self.quantity_per_order} {self.symbol}"
        )
        
        qty_precision, price_precision = self.bot.get_precision(self.symbol)
        formatted_qty = round(self.quantity_per_order, qty_precision)
        
        for i in range(self.num_orders):
            if not self.is_running and self.thread:
                self.bot.logger.info("TWAP execution stopped by user")
                break
            
            order_num = i + 1
            self.bot.logger.info(f"Executing TWAP order {order_num}/{self.num_orders}")
            
            # Place market order
            params = {
                'symbol': self.symbol,
                'side': self.side.value,
                'type': 'MARKET',
                'quantity': formatted_qty
            }
            
            try:
                response = self.bot.client.futures_create_order(**params)
                self.orders_executed.append({
                    'order_num': order_num,
                    'orderId': response['orderId'],
                    'executedQty': response.get('executedQty', formatted_qty),
                    'avgPrice': response.get('avgPrice', 'N/A'),
                    'timestamp': datetime.now().isoformat()
                })
                self.bot.logger.info(
                    f"TWAP order {order_num} executed: ID={response['orderId']}"
                )
            except Exception as e:
                error_msg = f"TWAP order {order_num} failed: {str(e)}"
                self.bot.logger.error(error_msg)
                self.orders_executed.append({
                    'order_num': order_num,
                    'error': str(e),
                    'timestamp': datetime.now().isoformat()
                })
            
            # wait before next order 
            if i < self.num_orders - 1:
                time.sleep(self.interval_seconds)
        
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        successful_orders = [o for o in self.orders_executed if 'orderId' in o]
        failed_orders = [o for o in self.orders_executed if 'error' in o]
        
        # avg price and total executed qty
        total_executed = sum(
            float(o.get('executedQty', 0)) for o in successful_orders
        )
        
        return OrderResponse(
            success=len(failed_orders) == 0,
            message=(
                f"TWAP execution completed: {len(successful_orders)}/{self.num_orders} orders successful. "
                f"Total executed: {total_executed} {self.symbol} in {duration:.1f}s"
            ),
            details={
                'total_orders': self.num_orders,
                'successful': len(successful_orders),
                'failed': len(failed_orders),
                'total_quantity_executed': total_executed,
                'duration_seconds': duration,
                'orders': self.orders_executed
            }
        )
    
    def stop(self):
        self.is_running = False
        if self.thread:
            self.thread.join(timeout=5)


def create_twap_order(
    bot: BasicBot,
    symbol: str,
    side: OrderSide,
    total_quantity: float,
    duration_minutes: int,
    num_orders: int = None,
    async_mode: bool = False
) -> OrderResponse:
    """
    Convenience function to create and execute TWAP order.
    
    Args:
        bot: Initialized BasicBot instance
        symbol: Trading pair (e.g., 'BTCUSDT')
        side: OrderSide.BUY or OrderSide.SELL
        total_quantity: Total quantity to trade
        duration_minutes: Duration over which to spread orders
        num_orders: Number of sub-orders (default: 1 per minute)
        async_mode: Run in background thread
        
    Returns:
        OrderResponse with execution status
        
    Example:
        # Buy 1 BTC over 30 minutes with 10 orders (one every 3 minutes)
        create_twap_order(bot, 'BTCUSDT', OrderSide.BUY, 1.0, 30, num_orders=10)
    """
    twap = TWAPOrder(bot, symbol, side, total_quantity, duration_minutes, num_orders)
    return twap.execute(async_mode=async_mode)