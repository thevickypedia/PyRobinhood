import os

from rh import login, get_quotes, get_all_positions, load_portfolio_profile, get_watchlist_by_name, \
    get_stock_historicals

ROBINHOOD_USER = os.getenv("ROBINHOOD_USER")
ROBINHOOD_PASS = os.getenv("ROBINHOOD_PASS")

login(username=ROBINHOOD_USER, password=ROBINHOOD_PASS)

# All functions work with same signatures as robin_stocks.robinhood
quotes = get_quotes(["AAPL", "TSLA"])
print(type(quotes), quotes)
positions = get_all_positions()
print(type(positions), positions)
portfolio = load_portfolio_profile()
print(type(portfolio), portfolio)
watchlist = get_watchlist_by_name("Watchlist")
print(type(watchlist), watchlist)
historicals = get_stock_historicals("AAPL", interval="hour", span="week")
print(type(historicals), historicals)
