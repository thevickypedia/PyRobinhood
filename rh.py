"""
Minimalistic drop-in replacement for robin_stocks robinhood module.
Contains only: login, load_portfolio_profile, get_quotes, get_all_positions,
get_watchlist_by_name, get_stock_historicals and their dependencies.
"""

import getpass
import json
import os
import secrets
import sys
import threading
import time
from functools import wraps
from typing import Any, Dict, List, Optional, Union

import requests


# =============================================================================
# GLOBALS
# =============================================================================

LOGGED_IN = False
SESSION = requests.Session()
SESSION.headers = {
    "Accept": "*/*",
    "Accept-Encoding": "gzip,deflate,br",
    "Accept-Language": "en-US,en;q=1",
    "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
    "X-Robinhood-API-Version": "1.431.4",
    "Connection": "keep-alive",
    "User-Agent": "*",
}

OUTPUT = sys.stdout

RATE_LIMIT_ENABLED = False
RATE_LIMIT_DELAY = 1.0
LAST_REQUEST_TIME = 0.0
_RATE_LIMIT_LOCK = threading.Lock()

INDEX_OPT_SYMBOLS = ("SPX", "NDX", "VIX", "RUT", "XSP")


# =============================================================================
# GLOBAL STATE HELPERS
# =============================================================================

def set_login_state(logged_in: bool) -> None:
    global LOGGED_IN
    LOGGED_IN = logged_in


def set_output(output) -> None:
    global OUTPUT
    OUTPUT = output


def get_output():
    global OUTPUT
    return OUTPUT


# =============================================================================
# RATE LIMITING
# =============================================================================

def _apply_rate_limit() -> None:
    if not RATE_LIMIT_ENABLED:
        return
    global LAST_REQUEST_TIME
    with _RATE_LIMIT_LOCK:
        current_time = time.time()
        time_since_last_request = current_time - LAST_REQUEST_TIME
        if time_since_last_request < RATE_LIMIT_DELAY:
            time.sleep(RATE_LIMIT_DELAY - time_since_last_request)
        LAST_REQUEST_TIME = time.time()


def enable_rate_limiting(delay: float = 1.0) -> None:
    global RATE_LIMIT_ENABLED, RATE_LIMIT_DELAY
    RATE_LIMIT_ENABLED = True
    RATE_LIMIT_DELAY = delay


def disable_rate_limiting() -> None:
    global RATE_LIMIT_ENABLED
    RATE_LIMIT_ENABLED = False


# =============================================================================
# DECORATORS
# =============================================================================

def login_required(func):
    @wraps(func)
    def login_wrapper(*args, **kwargs):
        global LOGGED_IN
        if not LOGGED_IN:
            raise Exception(f"{func.__name__} can only be called when logged in")
        return func(*args, **kwargs)
    return login_wrapper


def convert_none_to_string(func):
    @wraps(func)
    def string_wrapper(*args, **kwargs):
        result = func(*args, **kwargs)
        return result if result else ""
    return string_wrapper


# =============================================================================
# URL ENDPOINTS
# =============================================================================

def login_url() -> str:
    return "https://api.robinhood.com/oauth2/token/"


def portfolio_profile_url(account_number: Optional[str] = None) -> str:
    if account_number:
        return f"https://api.robinhood.com/portfolios/{account_number}"
    return "https://api.robinhood.com/portfolios/"


def quotes_url() -> str:
    return "https://api.robinhood.com/quotes/"


def positions_url(account_number: Optional[str] = None) -> str:
    if account_number:
        return f"https://api.robinhood.com/positions/?account_number={account_number}"
    return "https://api.robinhood.com/positions/"


def watchlists_url(name: Optional[str] = None, add: bool = False) -> str:
    if name:
        return "https://api.robinhood.com/midlands/lists/items/"
    return "https://api.robinhood.com/midlands/lists/default/"


def historicals_url() -> str:
    return "https://api.robinhood.com/quotes/historicals/"


def instruments_url() -> str:
    return "https://api.robinhood.com/instruments/"


# =============================================================================
# ERROR MESSAGES
# =============================================================================

def error_argument_not_key_in_dictionary(keyword: str) -> str:
    return f'Error: The keyword "{keyword}" is not a key in the dictionary.'


def error_ticker_does_not_exist(ticker: str) -> str:
    return f'Warning: "{ticker}" is not a valid stock ticker. It is being ignored'


# =============================================================================
# CORE HTTP FUNCTIONS
# =============================================================================

def update_session(key: str, value: str) -> None:
    SESSION.headers[key] = value


def request_get(
    url: str,
    dataType: str = "regular",
    payload: Optional[Dict] = None,
    jsonify_data: bool = True
) -> Any:
    _apply_rate_limit()
    if dataType in ("results", "pagination"):
        data = [None]
    else:
        data = None
    res = None
    if jsonify_data:
        try:
            res = SESSION.get(url, params=payload)
            res.raise_for_status()
            data = res.json()
        except (requests.exceptions.HTTPError, AttributeError) as message:
            print(message, file=get_output())
            return data
    else:
        res = SESSION.get(url, params=payload)
        return res

    if dataType == "results":
        try:
            data = data["results"]
        except KeyError as message:
            print(f"{message} is not a key in the dictionary", file=get_output())
            return [None]
    elif dataType == "pagination":
        counter = 2
        nextData = data
        try:
            data = data["results"]
        except KeyError as message:
            print(f"{message} is not a key in the dictionary", file=get_output())
            return [None]

        if nextData.get("next"):
            print("Found Additional pages.", file=get_output())
        while nextData.get("next"):
            _apply_rate_limit()
            try:
                res = SESSION.get(nextData["next"])
                res.raise_for_status()
                nextData = res.json()
            except Exception:
                print("Additional pages exist but could not be loaded.", file=get_output())
                return data
            print(f"Loading page {counter} ...", file=get_output())
            counter += 1
            for item in nextData["results"]:
                data.append(item)
    elif dataType == "indexzero":
        try:
            data = data["results"][0]
        except (KeyError, IndexError):
            return None

    return data


def request_post(
    url: str,
    payload: Optional[Dict] = None,
    timeout: int = 16,
    json: bool = False,
    jsonify_data: bool = True
) -> Any:
    _apply_rate_limit()
    data = None
    res = None
    try:
        if json:
            update_session("Content-Type", "application/json")
            res = SESSION.post(url, json=payload, timeout=timeout)
            update_session("Content-Type", "application/x-www-form-urlencoded; charset=utf-8")
        else:
            res = SESSION.post(url, data=payload, timeout=timeout)
        if res.status_code not in [200, 201, 202, 204, 301, 302, 303, 304, 307, 400, 401, 402, 403]:
            raise Exception(f"Received {res.status_code}")
        data = res.json()
    except Exception as message:
        print(f"Error in request_post: {message}", file=get_output())
    if jsonify_data:
        return data
    return res


# =============================================================================
# DATA HELPERS
# =============================================================================

def filter_data(data: Any, info: Optional[str]) -> Any:
    if data is None:
        return data
    elif data == [None]:
        return []
    elif isinstance(data, list):
        if len(data) == 0:
            return []
        compareDict = data[0]
        noneType = []
    elif isinstance(data, dict):
        compareDict = data
        noneType = None

    if info is not None:
        if info in compareDict and isinstance(data, list):
            return [x[info] for x in data]
        elif info in compareDict and isinstance(data, dict):
            return data[info]
        else:
            print(error_argument_not_key_in_dictionary(info), file=get_output())
            return noneType
    return data


def inputs_to_set(inputSymbols: Union[str, List, tuple, set]) -> List[str]:
    symbols_list = []
    symbols_set = set()

    def add_symbol(symbol: str) -> None:
        symbol = symbol.upper().strip()
        if symbol not in symbols_set:
            symbols_set.add(symbol)
            symbols_list.append(symbol)

    if isinstance(inputSymbols, str):
        add_symbol(inputSymbols)
    elif isinstance(inputSymbols, (list, tuple, set)):
        inputSymbols = [comp for comp in inputSymbols if isinstance(comp, str)]
        for item in inputSymbols:
            add_symbol(item)

    return symbols_list


def id_for_stock(symbol: str) -> Optional[str]:
    try:
        symbol = symbol.upper().strip()
    except AttributeError as message:
        print(message, file=get_output())
        return None

    if symbol in INDEX_OPT_SYMBOLS:
        url = "https://api.robinhood.com/indexes/"
    else:
        url = instruments_url()
    payload = {"symbol": symbol}
    data = request_get(url, "indexzero", payload)
    return filter_data(data, "id")


def round_price(price: Union[float, int]) -> float:
    price = float(price)
    if price <= 1e-2:
        return round(price, 6)
    elif price < 1e0:
        return round(price, 4)
    return round(price, 2)


def generate_device_token() -> str:
    rands = [secrets.randbelow(256) for _ in range(16)]
    hexa = [str(hex(i + 256)).lstrip("0x")[1:] for i in range(256)]
    token = ""
    for i, r in enumerate(rands):
        token += hexa[r]
        if i in [3, 5, 7, 9]:
            token += "-"
    return token


def _get_sherrif_id(data: Dict) -> str:
    if "id" in data:
        return data["id"]
    raise Exception("Error: No verification ID returned in user-machine response")


def _validate_sherrif_id(device_token: str, workflow_id: str) -> None:
    print("Starting verification process...")
    pathfinder_url = "https://api.robinhood.com/pathfinder/user_machine/"
    machine_payload = {"device_id": device_token, "flow": "suv", "input": {"workflow_id": workflow_id}}
    machine_data = request_post(pathfinder_url, machine_payload, json=True)

    machine_id = _get_sherrif_id(machine_data)
    inquiries_url = f"https://api.robinhood.com/pathfinder/inquiries/{machine_id}/user_view/"

    start_time = time.time()

    while time.time() - start_time < 120:
        time.sleep(5)
        inquiries_response = request_get(inquiries_url)

        if not inquiries_response:
            print("Error: No response from Robinhood API. Retrying...")
            continue

        if "context" in inquiries_response and "sheriff_challenge" in inquiries_response["context"]:
            challenge = inquiries_response["context"]["sheriff_challenge"]
            challenge_type = challenge["type"]
            challenge_status = challenge["status"]
            challenge_id = challenge["id"]
            if challenge_type == "prompt":
                print("Check robinhood app for device approvals method...")
                prompt_url = f"https://api.robinhood.com/push/{challenge_id}/get_prompts_status/"
                while True:
                    time.sleep(5)
                    prompt_challenge_status = request_get(url=prompt_url)
                    if prompt_challenge_status.get("challenge_status") == "validated":
                        break
                break

            if challenge_status == "validated":
                print("Verification successful!")
                break

            if challenge_type in ["sms", "email"] and challenge_status == "issued":
                user_code = input(f"Enter the {challenge_type} verification code sent to your device: ")
                challenge_url = f"https://api.robinhood.com/challenge/{challenge_id}/respond/"
                challenge_payload = {"response": user_code}
                challenge_response = request_post(challenge_url, challenge_payload)

                if challenge_response.get("status") == "validated":
                    break

    inquiries_url = f"https://api.robinhood.com/pathfinder/inquiries/{machine_id}/user_view/"

    retry_attempts = 5
    while time.time() - start_time < 120:
        try:
            inquiries_payload = {"sequence": 0, "user_input": {"status": "continue"}}
            inquiries_response = request_post(inquiries_url, inquiries_payload, json=True)
            if (
                "type_context" in inquiries_response
                and inquiries_response["type_context"]["result"] == "workflow_status_approved"
            ):
                print("Verification successful!")
                return
            else:
                time.sleep(5)
        except requests.exceptions.RequestException as e:
            time.sleep(5)
            print(f"API request failed: {e}")
            retry_attempts -= 1
            if retry_attempts == 0:
                raise TimeoutError("Max retries reached. Assuming login approved and proceeding.") from e
            print("Retrying workflow status check...")
            continue

        if not inquiries_response:
            time.sleep(5)
            print("Error: No response from Robinhood API. Retrying...")
            retry_attempts -= 1
            if retry_attempts == 0:
                raise TimeoutError("Max retries reached. Assuming login approved and proceeding.")
            continue

        workflow_status = inquiries_response.get("verification_workflow", {}).get("workflow_status")

        if workflow_status == "workflow_status_approved":
            print("Workflow status approved! Proceeding with login...")
            return
        elif workflow_status == "workflow_status_internal_pending":
            print("Still waiting for Robinhood to finalize login approval...")
        else:
            retry_attempts -= 1
            if retry_attempts == 0:
                raise TimeoutError("Max retries reached. Assuming login approved and proceeding.")

    raise TimeoutError("Timeout reached. Assuming login is approved and proceeding.")


# =============================================================================
# PUBLIC API FUNCTIONS
# =============================================================================

def login(
    username: Optional[str] = None,
    password: Optional[str] = None,
    expiresIn: int = 86400,
    scope: str = "internal",
    store_session: bool = True,
    mfa_code: Optional[str] = None,
    pickle_path: str = "",
    pickle_name: str = "",
) -> Optional[Dict]:
    """Handles the login process to Robinhood, including multi-factor authentication, session persistence, and verification handling."""
    print("Starting login process...")
    device_token = generate_device_token()
    home_dir = os.path.expanduser("~")
    data_dir = os.path.join(home_dir, ".tokens")

    if pickle_path:
        if not os.path.isabs(pickle_path):
            pickle_path = os.path.normpath(os.path.join(os.getcwd(), pickle_path))
        data_dir = pickle_path

    if not os.path.exists(data_dir):
        os.makedirs(data_dir)

    creds_file = "robinhood" + pickle_name + ".json"
    pickle_path = os.path.join(data_dir, creds_file)

    url = login_url()
    login_payload = {
        "client_id": "c82SH0WZOsabOXGP2sxqcj34FxkvfnWRZBKlBjFS",
        "expires_in": expiresIn,
        "grant_type": "password",
        "password": password,
        "scope": scope,
        "username": username,
        "device_token": device_token,
        "try_passkeys": False,
        "token_request_path": "/login",
        "create_read_only_secondary_token": True,
    }

    if mfa_code:
        login_payload["mfa_code"] = mfa_code

    if os.path.isfile(pickle_path):
        if store_session:
            try:
                with open(pickle_path) as f:
                    pickle_data = json.load(f)
                    access_token = pickle_data["access_token"]
                    token_type = pickle_data["token_type"]
                    refresh_token = pickle_data["refresh_token"]
                    pickle_device_token = pickle_data["device_token"]
                    login_payload["device_token"] = pickle_device_token
                    set_login_state(True)
                    update_session("Authorization", f"{token_type} {access_token}")
                    res = request_get(positions_url(), "pagination", {"nonzero": "true"}, jsonify_data=False)
                    res.raise_for_status()
                    return {
                        "access_token": access_token,
                        "token_type": token_type,
                        "expires_in": expiresIn,
                        "scope": scope,
                        "detail": f"logged in using authentication in {creds_file}",
                        "backup_code": None,
                        "refresh_token": refresh_token,
                    }
            except Exception:
                print(
                    "ERROR: There was an issue loading session file. Authentication may be expired - logging in normally.",
                    file=get_output(),
                )
                set_login_state(False)
                update_session("Authorization", None)
        else:
            os.remove(pickle_path)

    if not username:
        username = input("Robinhood username: ")
        login_payload["username"] = username
    if not password:
        password = getpass.getpass("Robinhood password: ")
        login_payload["password"] = password

    data = request_post(url, login_payload)

    if data:
        try:
            if "verification_workflow" in data:
                print("Verification required, handling challenge...")
                workflow_id = data["verification_workflow"]["id"]
                _validate_sherrif_id(login_payload["device_token"], workflow_id)
                data = request_post(url, login_payload)

            if "access_token" in data:
                token = f"{data['token_type']} {data['access_token']}"
                update_session("Authorization", token)
                set_login_state(True)

            if store_session:
                with open(pickle_path, "w") as f:
                    json.dump(
                        {
                            "token_type": data["token_type"],
                            "access_token": data["access_token"],
                            "refresh_token": data["refresh_token"],
                            "device_token": login_payload["device_token"],
                        },
                        f,
                        indent=2,
                    )

            return data

        except Exception as e:
            print(f"Error during login verification: {e}")

    print("Login failed. Check credentials and try again.")
    return None


@login_required
def logout() -> None:
    set_login_state(False)
    update_session("Authorization", None)
    print("Logged out successfully.")


@login_required
def load_portfolio_profile(account_number: Optional[str] = None, info: Optional[str] = None) -> Any:
    """Gets the information associated with the portfolios profile,
    such as withdrawable amount, market value of account, and excess margin.
    """
    url = portfolio_profile_url(account_number)
    if account_number is not None:
        data = request_get(url)
    else:
        data = request_get(url, "indexzero")
    return filter_data(data, info)


def get_quotes(inputSymbols: Union[str, List], info: Optional[str] = None) -> Any:
    """Takes any number of stock tickers and returns information pertaining to its price."""
    symbols = inputs_to_set(inputSymbols)
    url = quotes_url()
    payload = {"symbols": ",".join(symbols)}
    data = request_get(url, "results", payload)

    if data is None or data == [None]:
        return data

    for count, item in enumerate(data):
        if item is None:
            print(error_ticker_does_not_exist(symbols[count]), file=get_output())

    data = [item for item in data if item is not None]

    return filter_data(data, info)


@login_required
def get_all_positions(info: Optional[str] = None) -> Any:
    """Returns a list containing every position ever traded."""
    url = positions_url()
    data = request_get(url, "pagination")
    return filter_data(data, info)


@login_required
def get_watchlist_by_name(name: str = "My First List", info: Optional[str] = None) -> Any:
    """Returns a list of information related to the stocks in a single watchlist."""
    all_watchlists = request_get(watchlists_url(), "result")
    watchlist_id = ""
    for wl in all_watchlists.get("results", []):
        if wl.get("display_name") == name:
            watchlist_id = wl.get("id", "")
            break

    url = watchlists_url(name)
    data = request_get(url, "list_id", {"list_id": watchlist_id})
    return filter_data(data, info)


def get_stock_historicals(
    inputSymbols: Union[str, List],
    interval: str = "hour",
    span: str = "week",
    bounds: str = "regular",
    info: Optional[str] = None
) -> Any:
    """Represents the historical data for a stock."""
    interval_check = ["5minute", "10minute", "hour", "day", "week"]
    span_check = ["day", "week", "month", "3month", "year", "5year"]
    bounds_check = ["extended", "regular", "trading"]

    if interval not in interval_check:
        print('ERROR: Interval must be "5minute","10minute","hour","day",or "week"', file=get_output())
        return [None]
    if span not in span_check:
        print('ERROR: Span must be "day","week","month","3month","year",or "5year"', file=get_output())
        return [None]
    if bounds not in bounds_check:
        print('ERROR: Bounds must be "extended","regular",or "trading"', file=get_output())
        return [None]
    if (bounds == "extended" or bounds == "trading") and span != "day":
        print('ERROR: extended and trading bounds can only be used with a span of "day"', file=get_output())
        return [None]

    symbols = inputs_to_set(inputSymbols)
    url = historicals_url()
    payload = {"symbols": ",".join(symbols), "interval": interval, "span": span, "bounds": bounds}

    data = request_get(url, "results", payload)
    if data is None or data == [None]:
        return data

    histData = []
    for count, item in enumerate(data):
        if len(item.get("historicals", [])) == 0:
            print(error_ticker_does_not_exist(symbols[count]), file=get_output())
            continue
        stockSymbol = item["symbol"]
        for subitem in item["historicals"]:
            subitem["symbol"] = stockSymbol
            histData.append(subitem)

    return filter_data(histData, info)
