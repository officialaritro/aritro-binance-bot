from dotenv import load_dotenv
load_dotenv()

import argparse
import os
import sys
from tabulate import tabulate
from src.bot import BasicBot, OrderSide, OrderResponse
from src.market_orders import create_market_order
from src.limit_orders import create_limit_order
from src.advanced.stop_limit_orders import create_stop_limit_order
from src.advanced.oco import create_oco_order
from src.advanced.twap_orders import create_twap_order



def parse_side(side_str: str) -> OrderSide:
    try:
        return OrderSide(side_str.upper())
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"Invalid side: {side_str}. Must be BUY or SELL."
        )


def parse_float_positive(value: str) -> float:
    try:
        val = float(value)
        if val <= 0:
            raise ValueError
        return val
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value} must be a positive number.")


def parse_int_positive(value: str) -> int:
    try:
        val = int(value)
        if val <= 0:
            raise ValueError
        return val
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value} must be a positive integer.")


def print_response(resp: OrderResponse):
    table_data = [
        ['Status', '✓ SUCCESS' if resp.success else '✗ FAILED'],
        ['Order ID', resp.order_id or 'N/A'],
        ['Message', resp.message or resp.error or 'No message'],
    ]
    
    if resp.details:
        details_str = str(resp.details)
        if len(details_str) > 200:
            details_str = details_str[:200] + '...'
        table_data.append(['Details', details_str])
    
    print("\n" + "="*70)
    print(tabulate(table_data, headers=['Field', 'Value'], tablefmt='grid'))
    print("="*70 + "\n")


def main():
    """Main entry point for CLI."""
    parser = argparse.ArgumentParser(
        description="Binance Futures Trading Bot - Testnet",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Market order
  python -m src.main market BTCUSDT BUY 0.01
  
  # Limit order
  python -m src.main limit BTCUSDT SELL 0.01 45000
  
  # Stop-Limit order
  python -m src.main stop-limit BTCUSDT SELL 0.01 40000 39900
  
  # OCO order
  python -m src.main oco BTCUSDT SELL 0.01 45000 40000
  
  # TWAP order
  python -m src.main twap BTCUSDT BUY 1.0 30 --num-orders 10
  
  # Grid strategy
  python -m src.main grid BTCUSDT 40000 45000 10 0.001
        """
    )
    
    parser.add_argument(
        '--api-key',
        help="Binance API key (or set BINANCE_API_KEY env var)"
    )
    parser.add_argument(
        '--api-secret',
        help="Binance API secret (or set BINANCE_API_SECRET env var)"
    )
    parser.add_argument(
        '--testnet',
        action='store_true',
        default=True,
        help="Use testnet (default: True)"
    )
    parser.add_argument(
        '--dry-run',
        action='store_true',
        help="Simulate without API calls"
    )

    subparsers = parser.add_subparsers(dest='command', help="Order type")

    # Market Orders
    market_parser = subparsers.add_parser(
        'market',
        help="Place market order"
    )
    market_parser.add_argument('symbol', help="Symbol (e.g., BTCUSDT)")
    market_parser.add_argument('side', type=parse_side, help="BUY or SELL")
    market_parser.add_argument('quantity', type=parse_float_positive, help="Quantity")

    # Limit Orders
    limit_parser = subparsers.add_parser(
        'limit',
        help="Place limit order"
    )
    limit_parser.add_argument('symbol', help="Symbol")
    limit_parser.add_argument('side', type=parse_side, help="BUY or SELL")
    limit_parser.add_argument('quantity', type=parse_float_positive, help="Quantity")
    limit_parser.add_argument('price', type=parse_float_positive, help="Limit price")

    # Stop-Limit Orders
    stop_limit_parser = subparsers.add_parser(
        'stop-limit',
        help="Place stop-limit order"
    )
    stop_limit_parser.add_argument('symbol', help="Symbol")
    stop_limit_parser.add_argument('side', type=parse_side, help="BUY or SELL")
    stop_limit_parser.add_argument('quantity', type=parse_float_positive, help="Quantity")
    stop_limit_parser.add_argument(
        'stop_price',
        type=parse_float_positive,
        help="Stop price (trigger)"
    )
    stop_limit_parser.add_argument(
        'limit_price',
        type=parse_float_positive,
        help="Limit price"
    )

    # OCO Orders
    oco_parser = subparsers.add_parser(
        'oco',
        help="Place OCO (One-Cancels-Other) order"
    )
    oco_parser.add_argument('symbol', help="Symbol")
    oco_parser.add_argument('side', type=parse_side, help="BUY or SELL")
    oco_parser.add_argument('quantity', type=parse_float_positive, help="Quantity")
    oco_parser.add_argument(
        'take_profit',
        type=parse_float_positive,
        help="Take-profit price"
    )
    oco_parser.add_argument(
        'stop_loss',
        type=parse_float_positive,
        help="Stop-loss price"
    )

    # TWAP Orders
    twap_parser = subparsers.add_parser(
        'twap',
        help="Execute TWAP (Time-Weighted Average Price) order"
    )
    twap_parser.add_argument('symbol', help="Symbol")
    twap_parser.add_argument('side', type=parse_side, help="BUY or SELL")
    twap_parser.add_argument(
        'total_quantity',
        type=parse_float_positive,
        help="Total quantity"
    )
    twap_parser.add_argument(
        'duration',
        type=parse_int_positive,
        help="Duration in minutes"
    )
    twap_parser.add_argument(
        '--num-orders',
        type=parse_int_positive,
        help="Number of sub-orders (default: 1 per minute)"
    )
    twap_parser.add_argument(
        '--async',
        action='store_true',
        dest='async_mode',
        help="Run in background"
    )

    # Grid Orders
    grid_parser = subparsers.add_parser(
        'grid',
        help="Setup grid trading strategy"
    )
    grid_parser.add_argument('symbol', help="Symbol")
    grid_parser.add_argument(
        'lower_price',
        type=parse_float_positive,
        help="Lower price bound"
    )
    grid_parser.add_argument(
        'upper_price',
        type=parse_float_positive,
        help="Upper price bound"
    )
    grid_parser.add_argument(
        'num_grids',
        type=parse_int_positive,
        help="Number of grid levels"
    )
    grid_parser.add_argument(
        'quantity_per_grid',
        type=parse_float_positive,
        help="Quantity per grid"
    )

    # Parse arguments
    args = parser.parse_args()

    # Show help if no command
    if not args.command:
        parser.print_help()
        return

    # Get API credentials
    api_key = args.api_key or os.getenv('BINANCE_API_KEY')
    api_secret = args.api_secret or os.getenv('BINANCE_API_SECRET')
    
    if not api_key or not api_secret:
        print("❌ Error: API credentials required!")
        print("\nProvide credentials via:")
        print("  1. Command line: --api-key KEY --api-secret SECRET")
        print("  2. Environment: BINANCE_API_KEY and BINANCE_API_SECRET")
        print("  3. .env file in project root")
        return

    # Dry run mode
    if args.dry_run:
        print("🔧 DRY RUN MODE: No actual API calls will be made\n")
        resp = OrderResponse(
            success=True,
            order_id="DRY-RUN-12345",
            message=f"Simulated {args.command} order",
            details={'note': 'This is a simulation'}
        )
        print_response(resp)
        return

    # Initialize bot
    try:
        print(f"🤖 Initializing bot (testnet={args.testnet})...")
        bot = BasicBot(api_key, api_secret, testnet=args.testnet)
        print("✓ Bot initialized successfully\n")
    except Exception as e:
        print(f"❌ Failed to initialize bot: {e}")
        return

    # Execute command
    try:
        if args.command == 'market':
            print(f"📊 Placing MARKET {args.side.value} order...")
            resp = create_market_order(bot, args.symbol, args.side, args.quantity)
            
        elif args.command == 'limit':
            print(f"📊 Placing LIMIT {args.side.value} order...")
            resp = create_limit_order(
                bot, args.symbol, args.side, args.quantity, args.price
            )
            
        elif args.command == 'stop-limit':
            print(f"📊 Placing STOP-LIMIT {args.side.value} order...")
            resp = create_stop_limit_order(
                bot, args.symbol, args.side, args.quantity,
                args.stop_price, args.limit_price
            )
            
        elif args.command == 'oco':
            print(f"📊 Placing OCO {args.side.value} order...")
            resp = create_oco_order(
                bot, args.symbol, args.side, args.quantity,
                args.take_profit, args.stop_loss
            )
            
        elif args.command == 'twap':
            print(f"📊 Executing TWAP {args.side.value} order...")
            resp = create_twap_order(
                bot, args.symbol, args.side, args.total_quantity,
                args.duration, args.num_orders, args.async_mode
            )
            
        elif args.command == 'grid':
            print(f"📊 Setting up GRID strategy...")
            resp = create_grid_strategy(
                bot, args.symbol, args.lower_price, args.upper_price,
                args.num_grids, args.quantity_per_grid
            )
            
        else:
            parser.print_help()
            return

        print_response(resp)
        
        # Additional info for successful orders
        if resp.success:
            print("💡 Check bot.log for detailed execution logs")
            
    except KeyboardInterrupt:
        print("\n\n⚠️  Operation cancelled by user")
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == '__main__':
    main()