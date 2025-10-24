import logging
from logging import handlers
import json
import re
import os
import math
import hmac
import hashlib
import time
import requests
from typing import Dict, Any, Optional
from enum import Enum
from dataclasses import dataclass
from binance.client import Client
from binance.exceptions import BinanceAPIException

SYMBOL_PATTERN = r'^[A-Z0-9]+$'
MIN_QUANTITY = 0.0001
LOG_FILE = 'bot.log'
MAX_LOG_SIZE = 10 * 1024 * 1024  # 10MB

class OrderSide(Enum):
    BUY = 'BUY'
    SELL = 'SELL'

class PositionSide(Enum):
    BOTH = 'BOTH'
    LONG = 'LONG'
    SHORT = 'SHORT'

@dataclass
class OrderResponse:
    success: bool
    order_id: Optional[str] = None
    message: str = ''
    error: Optional[str] = None
    details: Optional[Dict[str, Any]] = None

class BasicBot:
    def __init__(self, api_key: str, api_secret: str, testnet: bool = True):
        self.api_key = api_key
        self.api_secret = api_secret
        self.testnet = testnet
        
        if testnet:
            self.base_url = "https://testnet.binancefuture.com"
            self.client = Client(api_key, api_secret, testnet=True)
            self.client.FUTURES_URL = self.base_url
        else:
            self.base_url = "https://fapi.binance.com"
            self.client = Client(api_key, api_secret)
        
        self._setup_logging()
        self.logger = logging.getLogger(__name__)
        self.symbol_info_cache: Dict[str, Dict[str, Any]] = {}

    def _setup_logging(self) -> None:
        os.makedirs(os.path.dirname(LOG_FILE) or '.', exist_ok=True)

        handler = logging.handlers.RotatingFileHandler(
            LOG_FILE, maxBytes=MAX_LOG_SIZE, backupCount=5
        )
        formatter = logging.Formatter(
            '{"timestamp": "%(asctime)s", "level": "%(levelname)s", '
            '"module": "%(name)s", "message": "%(message)s"}'
        )
        handler.setFormatter(formatter)
        
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s'
        ))
        
        logging.basicConfig(
            handlers=[handler, console_handler],
            level=logging.INFO,
            force=True
        )

    def _validate_symbol(self, symbol: str) -> bool:
        if not re.match(SYMBOL_PATTERN, symbol):
            self.logger.error(f"Symbol format invalid: {symbol}")
            return False
            
        if symbol not in self.symbol_info_cache:
            try:
                info = self.client.futures_exchange_info()
                symbols = {s['symbol']: s for s in info['symbols']}
                
                if symbol not in symbols:
                    self.logger.error(f"Symbol not found: {symbol}")
                    return False
                    
                self.symbol_info_cache[symbol] = symbols[symbol]
                self.logger.info(f"Cached symbol info for {symbol}")
            except BinanceAPIException as e:
                self.logger.error(f"Failed to fetch symbol info: {e}")
                return False
        
        return True
    
    def _validate_quantity(self, symbol: str, quantity: float) -> bool:
        if quantity <= 0:
            self.logger.error(f"Quantity must be positive: {quantity}")
            return False
            
        info = self.symbol_info_cache.get(symbol)
        if not info:
            self.logger.error(f"No cached info for {symbol}")
            return False

        try:
            lot_filter = next(f for f in info['filters'] if f['filterType'] == 'LOT_SIZE')
            step_size = float(lot_filter['stepSize'])
            min_qty = float(lot_filter['minQty'])
            max_qty = float(lot_filter['maxQty'])
            precision = abs(int(round(math.log10(step_size))))
            adjusted_qty = round(quantity, precision)
            
            if adjusted_qty < min_qty:
                self.logger.error(f"Quantity {adjusted_qty} below min {min_qty}")
                return False
            if adjusted_qty > max_qty:
                self.logger.error(f"Quantity {adjusted_qty} above max {max_qty}")
                return False
                
            return True
        except (StopIteration, KeyError, ValueError) as e:
            self.logger.error(f"Error validating quantity: {e}")
            return False

    def _validate_price(self, symbol: str, price: float) -> bool:
        if price <= 0:
            self.logger.error(f"Price must be positive: {price}")
            return False
            
        info = self.symbol_info_cache.get(symbol)
        if not info:
            return False

        try:
            price_filter = next(f for f in info['filters'] if f['filterType'] == 'PRICE_FILTER')
            tick_size = float(price_filter['tickSize'])
            min_price = float(price_filter['minPrice'])
            max_price = float(price_filter['maxPrice'])
            precision = abs(int(round(math.log10(tick_size))))
            adjusted_price = round(price, precision)
            
            if adjusted_price < min_price or adjusted_price > max_price:
                self.logger.error(f"Price {adjusted_price} out of range")
                return False
                
            return True
        except (StopIteration, KeyError, ValueError) as e:
            self.logger.error(f"Error validating price: {e}")
            return False

    def get_precision(self, symbol: str) -> tuple:
        info = self.symbol_info_cache.get(symbol, {})
        
        lot_filter = next(f for f in info['filters'] if f['filterType'] == 'LOT_SIZE')
        price_filter = next(f for f in info['filters'] if f['filterType'] == 'PRICE_FILTER')
        
        qty_precision = abs(int(round(math.log10(float(lot_filter['stepSize'])))))
        price_precision = abs(int(round(math.log10(float(price_filter['tickSize'])))))
        
        return qty_precision, price_precision

    def _log_request(self, endpoint: str, params: Dict[str, Any]) -> None:
        safe_params = {k: v for k, v in params.items() if k != 'signature'}
        self.logger.info(f"API Request to {endpoint}: {json.dumps(safe_params)}")

    def _log_response(self, response: Dict[str, Any]) -> None:
        self.logger.info(f"API Response: {json.dumps(response)}")

    def _handle_error(self, exc: Exception, context: str = "") -> OrderResponse:
        error_msg = f"{context}: {str(exc)}" if context else str(exc)
        self.logger.error(f"Order failed - {error_msg}", exc_info=True)
        return OrderResponse(success=False, error=error_msg)

    def get_account_balance(self) -> Dict[str, Any]:
        try:
            balance = self.client.futures_account_balance()
            return balance
        except Exception as e:
            self.logger.error(f"Failed to get balance: {e}")
            return {}

    def get_current_price(self, symbol: str) -> Optional[float]:
        try:
            ticker = self.client.futures_symbol_ticker(symbol=symbol)
            return float(ticker['price'])
        except Exception as e:
            self.logger.error(f"Failed to get price for {symbol}: {e}")
            return None