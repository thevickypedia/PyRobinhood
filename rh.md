# thevickypedia_rh

A minimalistic drop-in replacement for the `robin_stocks.robinhood` module, containing only the essential functions and their dependencies.

## Installation

```bash
pip install -r thevickypedia_rh_req.txt
```

Or simply:

```bash
pip install requests
```

## Usage

```python
from thevickypedia_rh import (
    login,
    load_portfolio_profile,
    get_quotes,
    get_all_positions,
    get_watchlist_by_name,
    get_stock_historicals,
    logout,
    enable_rate_limiting,
    disable_rate_limiting,
)
```

### Quick Start

```python
from thevickypedia_rh import login, get_quotes, get_all_positions, load_portfolio_profile

# Login (will prompt for username/password if not provided)
login(username="your_email@example.com", password="your_password")

# Get real-time quotes
quotes = get_quotes(["AAPL", "TSLA", "MSFT"])
print(quotes)

# Get all positions ever traded
positions = get_all_positions()
print(positions)

# Get portfolio profile
portfolio = load_portfolio_profile()
print(portfolio)

# Get watchlist
watchlist = get_watchlist_by_name("My First List")
print(watchlist)

# Get historical data
historicals = get_stock_historicals(["AAPL"], interval="hour", span="week", bounds="regular")
print(historicals)

# Logout when done
logout()
```

## API Reference

### `login(username=None, password=None, expiresIn=86400, scope="internal", store_session=True, mfa_code=None, pickle_path="", pickle_name="")`

Authenticate with Robinhood. Handles MFA, device verification, and session persistence.

**Parameters:**
- `username`: Robinhood username/email
- `password`: Robinhood password
- `expiresIn`: Token expiration in seconds (default: 86400 = 24 hours)
- `scope`: OAuth scope (default: "internal")
- `store_session`: Save session to `~/.tokens/robinhood.json` (default: True)
- `mfa_code`: Pre-provided MFA code if available
- `pickle_path`: Custom directory for session file
- `pickle_name`: Custom suffix for session filename

**Returns:** Dict with access_token, refresh_token, token_type, etc. or None on failure.

### `logout()`

Clear session and logout.

### `load_portfolio_profile(account_number=None, info=None)`

Get portfolio profile (market value, equity, withdrawable amount, excess margin, etc.).

**Parameters:**
- `account_number`: Specific account number (optional)
- `info`: Specific key to extract (optional)

**Returns:** Dict or specific value if `info` provided.

### `get_quotes(inputSymbols, info=None)`

Get real-time quotes for one or more symbols.

**Parameters:**
- `inputSymbols`: Single symbol string or list of symbols
- `info`: Specific key to extract from each quote (optional)

**Returns:** List of quote dicts, or list of values if `info` provided.

### `get_all_positions(info=None)`

Get all positions ever traded (including closed positions).

**Parameters:**
- `info`: Specific key to extract (optional)

**Returns:** List of position dicts.

### `get_watchlist_by_name(name="My First List", info=None)`

Get stocks in a specific watchlist.

**Parameters:**
- `name`: Watchlist name (default: "My First List")
- `info`: Specific key to extract (optional)

**Returns:** List of watchlist items.

### `get_stock_historicals(inputSymbols, interval="hour", span="week", bounds="regular", info=None)`

Get historical price data.

**Parameters:**
- `inputSymbols`: Single symbol or list of symbols
- `interval`: "5minute", "10minute", "hour", "day", "week"
- `span`: "day", "week", "month", "3month", "year", "5year"
- `bounds`: "regular", "extended", "trading"
- `info`: Specific key to extract (optional)

**Returns:** List of historical data points with keys: begins_at, open_price, close_price, high_price, low_price, volume, session, interpolated, symbol

### Rate Limiting

```python
enable_rate_limiting(delay=1.0)  # 1 second between requests
disable_rate_limiting()           # Disable (default)
```

### Custom Output Stream

```python
import sys
from thevickypedia_rh import set_output

set_output(sys.stderr)  # Redirect all print() output to stderr
set_output(open("robinhood.log", "w"))  # Log to file
```

## Notes

- This is a **single-file** implementation with no external dependencies beyond `requests`
- All functions maintain the same signatures as the original `robin_stocks.robinhood` module
- Session persistence uses `~/.tokens/robinhood.json` by default
- MFA and device verification are handled automatically
- The `login_required` decorator is applied to functions that require authentication