# PyRobinhood

A minimalistic Robinhood API client, containing only the essential functions and their dependencies.

## Installation

```bash
pip install git+https://github.com/thevickypedia/PyRobinhood.git
```

## Usage

```python
import pyrobinhood

rh_client = pyrobinhood.RobinhoodClient()
rh_client.login(username="your_email@example.com", password="your_password")

# Get real-time quotes
quotes = rh_client.get_quotes(["AAPL", "TSLA", "MSFT"])
print(quotes)

# Get all positions ever traded
positions = rh_client.get_all_positions()
print(positions)

# Get portfolio profile
portfolio = rh_client.load_portfolio_profile()
print(portfolio)

# Get watchlist
watchlist = rh_client.get_watchlist_by_name("My First List")
print(watchlist)

# Get historical data
historicals = rh_client.get_stock_historicals(["AAPL"], interval="hour", span="week", bounds="regular")
print(historicals)

# Logout when done
rh_client.logout()
```

## API Reference

### `RobinhoodClient(logger=None, rate_limit_enabled=False, rate_limit_delay=1.0)`

Create a new client instance.

**Parameters:**
- `logger`: Python `logging.Logger` instance (default: creates one with StreamHandler)
- `rate_limit_enabled`: Enable automatic rate limiting between requests
- `rate_limit_delay`: Seconds to wait between requests when rate limiting enabled

### `client.login(username, password, expires_in=86400, scope="internal", store_session=True, mfa_code=None, pickle_path="", pickle_name="")`

Authenticate with Robinhood. Handles MFA, device verification, and session persistence.

**Parameters:**
- `username`: Robinhood username/email
- `password`: Robinhood password
- `expires_in`: Token expiration in seconds (default: 86400 = 24 hours)
- `scope`: OAuth scope (default: "internal")
- `store_session`: Save session to `~/.tokens/robinhood.json` (default: True)
- `mfa_code`: Pre-provided MFA code if available
- `pickle_path`: Custom directory for session file
- `pickle_name`: Custom suffix for session filename

**Returns:** Dict with access_token, refresh_token, token_type, etc. or None on failure.

### `client.logout()`

Clear session and logout.

### `client.load_portfolio_profile(account_number=None, info=None)`

Get portfolio profile (market value, equity, withdrawable amount, excess margin, etc.). **Requires login.**

**Parameters:**
- `account_number`: Specific account number (optional)
- `info`: Specific key to extract (optional)

**Returns:** Dict or specific value if `info` provided.

### `client.get_quotes(input_symbols, info=None)`

Get real-time quotes for one or more symbols. **Does not require login.**

**Parameters:**
- `input_symbols`: Single symbol string or list of symbols
- `info`: Specific key to extract from each quote (optional)

**Returns:** List of quote dicts, or list of values if `info` provided.

### `client.get_all_positions(info=None)`

Get all positions ever traded (including closed positions). **Requires login.**

**Parameters:**
- `info`: Specific key to extract (optional)

**Returns:** List of position dicts.

### `client.get_watchlist_by_name(name="My First List", info=None)`

Get stocks in a specific watchlist. **Requires login.**

**Parameters:**
- `name`: Watchlist name (default: "My First List")
- `info`: Specific key to extract (optional)

**Returns:** List of watchlist items.

### `client.get_stock_historicals(input_symbols, interval="hour", span="week", bounds="regular", info=None)`

Get historical price data. **Does not require login.**

**Parameters:**
- `input_symbols`: Single symbol or list of symbols
- `interval`: "5minute", "10minute", "hour", "day", "week"
- `span`: "day", "week", "month", "3month", "year", "5year"
- `bounds`: "regular", "extended", "trading"
- `info`: Specific key to extract (optional)

**Returns:** List of historical data points with keys: begins_at, open_price, close_price, high_price, low_price, volume, session, interpolated, symbol

### Rate Limiting

```python
client.enable_rate_limiting(delay=1.0)   # 1 second between requests
client.disable_rate_limiting()           # Disable (default)
```

### Custom Logger

```python
import logging

logger = logging.getLogger("my_app")
logger.setLevel(logging.DEBUG)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter("%(levelname)s: %(message)s"))
logger.addHandler(handler)

client = RobinhoodClient(logger=logger)
```

### Properties

- `client.logged_in` - Boolean indicating if authenticated
- `client.session` - Underlying `requests.Session` object
- `client.logger` - Logger instance (read/write)

## Notes

- This is a **single-file** implementation with no external dependencies beyond `requests`
- All state is encapsulated in the `RobinhoodClient` instance - no globals
- Session persistence uses `~/.tokens/robinhood.json` by default
- MFA and device verification are handled automatically
- Methods requiring authentication will raise `Exception` if called before `login()`
- Uses Python standard library `logging` module - no print statements
- Type hints use modern syntax (Python 3.10+)
