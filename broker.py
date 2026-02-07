from alpaca.trading.client import TradingClient
import os
from dotenv import load_dotenv


# Load .env into environment
load_dotenv()

api_key = os.getenv("ALPACA_API_KEY")
secret_key = os.getenv("ALPACA_SECRET_KEY")

trading_client = TradingClient(api_key, secret_key, paper=True)
print(trading_client.get_account().account_number)
print(trading_client.get_account().buying_power)
