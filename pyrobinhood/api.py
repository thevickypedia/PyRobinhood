"""
Minimalistic Robinhood API client as a class.

Contains: login, load_portfolio_profile, get_quotes, get_all_positions,
get_watchlist_by_name, get_stock_historicals and their dependencies.
"""

import json
import logging
import pathlib
import secrets
import threading
import time
from typing import Any

import requests

# =============================================================================
# CONSTANTS
# =============================================================================

INDEX_OPT_SYMBOLS = ("SPX", "NDX", "VIX", "RUT", "XSP")

DEFAULT_HEADERS = {
    "Accept": "*/*",
    "Accept-Encoding": "gzip,deflate,br",
    "Accept-Language": "en-US,en;q=1",
    "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
    "X-Robinhood-API-Version": "1.431.4",
    "Connection": "keep-alive",
    "User-Agent": "*",
}

LOGIN_URL = "https://api.robinhood.com/oauth2/token/"
CLIENT_ID = "c82SH0WZOsabOXGP2sxqcj34FxkvfnWRZBKlBjFS"


def default_logger() -> logging.Logger:
    """Create and return a default logger for the PyRobinhood client.

    Returns:
        logging.Logger:
        A configured logging.Logger instance with DEBUG level and StreamHandler.
    """
    logger = logging.getLogger("PyRobinhood")
    logger.setLevel(logging.DEBUG)
    logger.addHandler(logging.StreamHandler())
    return logger


# =============================================================================
# ERROR MESSAGES
# =============================================================================


def error_argument_not_key_in_dictionary(keyword: str) -> str:
    """Generate an error message for an invalid dictionary key.

    Args:
        keyword: The key that was not found in the dictionary.

    Returns:
        str:
        A formatted error message string.
    """
    return f'The keyword "{keyword}" is not a key in the dictionary.'


def error_ticker_does_not_exist(ticker: str) -> str:
    """Generate a warning message for an invalid stock ticker.

    Args:
        ticker: The invalid ticker symbol.

    Returns:
        str:
        A formatted warning message string.
    """
    return f'Warning: "{ticker}" is not a valid stock ticker. It is being ignored'


# =============================================================================
# URL ENDPOINTS
# =============================================================================


def portfolio_profile_url(account_number: str | None = None) -> str:
    """Get the portfolio profile URL endpoint.

    Args:
        account_number: Optional account number for specific portfolio.

    Returns:
        str:
        The portfolio profile API endpoint URL.
    """
    if account_number:
        return f"https://api.robinhood.com/portfolios/{account_number}"
    return "https://api.robinhood.com/portfolios/"


def quotes_url() -> str:
    """Get the quotes URL endpoint.

    Returns:
        str:
        The quotes API endpoint URL.
    """
    return "https://api.robinhood.com/quotes/"


def positions_url(account_number: str | None = None) -> str:
    """Get the positions URL endpoint.

    Args:
        account_number: Optional account number for specific account positions.

    Returns:
        str:
        The positions API endpoint URL.
    """
    if account_number:
        return f"https://api.robinhood.com/positions/?account_number={account_number}"
    return "https://api.robinhood.com/positions/"


def watchlists_url(name: str | None = None) -> str:
    """Get the watchlists URL endpoint.

    Args:
        name: Optional watchlist name to get items URL.

    Returns:
        str:
        The watchlists API endpoint URL.
    """
    if name:
        return "https://api.robinhood.com/midlands/lists/items/"
    return "https://api.robinhood.com/midlands/lists/default/"


def historicals_url() -> str:
    """Get the historicals URL endpoint.

    Returns:
        str:
        The historicals API endpoint URL.
    """
    return "https://api.robinhood.com/quotes/historicals/"


def instruments_url() -> str:
    """Get the instruments URL endpoint.

    Returns:
        str:
        The instruments API endpoint URL.
    """
    return "https://api.robinhood.com/instruments/"


# =============================================================================
# DATA HELPERS
# =============================================================================


def filter_data(data: Any, info: str | None, logger: logging.Logger) -> Any:
    """Filter data by extracting a specific key from dict or list of dicts.

    Args:
        data: The data to filter (dict, list of dicts, or None).
        info: The key to extract from the data. If None, returns data as-is.
        logger: Logger instance for error reporting.

    Returns:
        Any:
        Filtered data containing only the requested key, or original data if info is None.
        Returns empty list or None for invalid keys depending on input type.
    """
    if data is None:
        return data
    elif data == [None]:
        return []
    elif isinstance(data, list):
        if len(data) == 0:
            return []
        compare_dict = data[0]
        none_type = []
    elif isinstance(data, dict):
        compare_dict = data
        none_type = None
    else:
        raise ValueError(f"Invalid data type: {type(data)}\n{data}")

    if info is not None:
        if info in compare_dict and isinstance(data, list):
            return [x[info] for x in data]
        elif info in compare_dict and isinstance(data, dict):
            return data[info]
        else:
            logger.error(error_argument_not_key_in_dictionary(info))
            return none_type
    return data


def inputs_to_set(input_symbols: str | list | tuple | set) -> list[str]:
    """Normalize input symbols to a deduplicated list of uppercase strings.

    Args:
        input_symbols: A string, list, tuple, or set of symbol strings.

    Returns:
        List[str]:
        A list of unique uppercase symbol strings with whitespace stripped.
    """
    symbols_list = []
    symbols_set = set()

    def add_symbol(symbol: str) -> None:
        symbol = symbol.upper().strip()
        if symbol not in symbols_set:
            symbols_set.add(symbol)
            symbols_list.append(symbol)

    if isinstance(input_symbols, str):
        add_symbol(input_symbols)
    elif isinstance(input_symbols, (list, tuple, set)):
        input_symbols = [comp for comp in input_symbols if isinstance(comp, str)]
        for item in input_symbols:
            add_symbol(item)

    return symbols_list


def round_price(price: float | int) -> float:
    """Round a price to appropriate decimal places based on its magnitude.

    Args:
        price: The price value to round.

    Returns:
        float:
        The rounded price:
        - 6 decimal places for prices <= 0.01
        - 4 decimal places for prices < 1.0
        - 2 decimal places for prices >= 1.0
    """
    price = float(price)
    if price <= 1e-2:
        return round(price, 6)
    elif price < 1e0:
        return round(price, 4)
    return round(price, 2)


def generate_device_token() -> str:
    """Generate a random device token for Robinhood authentication.

    Returns:
        str:
        A UUID-like device token string with format xxxxxxxx-xxxx-xxxx-xxxx-xxxx.
    """
    rands = [secrets.randbelow(256) for _ in range(16)]
    hexa = [str(hex(i + 256)).lstrip("0x")[1:] for i in range(256)]
    token = ""
    for i, r in enumerate(rands):
        token += hexa[r]
        if i in [3, 5, 7, 9]:
            token += "-"
    return token


# =============================================================================
# MAIN CLIENT CLASS
# =============================================================================


class RobinhoodClient:
    """Minimalistic Robinhood API client with no global state."""

    def __init__(
        self,
        logger: logging.Logger | None = None,
        session_store: pathlib.Path | None = None,
        rate_limit_enabled: bool = False,
        rate_limit_delay: float = 1.0,
    ):
        """Initialize the client.

        Args:
            logger: Bring your own logger. Defaults to stream handler.
            session_store: JSON filepath to retrieve existing session information.
            rate_limit_enabled: Enable automatic rate limiting
            rate_limit_delay: Seconds between requests when rate limiting enabled
        """
        self.logger = logger or default_logger()
        self._session_store = session_store or pathlib.Path("~").expanduser().joinpath(".tokens").joinpath(
            "robinhood.json"
        )
        self._session = requests.Session()
        self._session.headers.update(DEFAULT_HEADERS)
        self._logged_in = False
        self._rate_limit_enabled = rate_limit_enabled
        self._rate_limit_delay = rate_limit_delay
        self._last_request_time = 0.0
        self._rate_limit_lock = threading.Lock()
        self._device_token = None

    # -------------------------------------------------------------------------
    # PROPERTIES
    # -------------------------------------------------------------------------

    @property
    def logged_in(self) -> bool:
        """Return True if the client is authenticated."""
        return self._logged_in

    @property
    def session(self) -> requests.Session:
        """Return the underlying requests' session."""
        return self._session

    @property
    def session_store(self) -> pathlib.Path:
        """Return the path to session store."""
        return self._session_store

    def has_valid_session(self, recall: bool = True) -> dict | None:
        """Check if a valid session file exists and the session is still active.

        Args:
            recall: Boolean flag to make a sample API call to test the session.

        Returns:
            dict:
            - Valid session: Token data (access_token, token_type, expires_in, scope, detail, refresh_token)
            - Invalid session: None
        """
        if not self._session_store.exists():
            return None

        try:
            with self._session_store.open() as file:
                data_store = json.load(file)
                access_token = data_store["access_token"]
                token_type = data_store["token_type"]
                refresh_token = data_store["refresh_token"]
                device_token = data_store["device_token"]
                expires_in = data_store["expires_in"]
                valid_until = data_store["valid_until"]

            # If valid_until is in the past; return None
            if valid_until < int(time.time()):
                return None

            self._device_token = device_token
            self._logged_in = True
            self._update_session("Authorization", f"{token_type} {access_token}")

            if recall:
                # Validate session with a test API call
                res = self._request_get(positions_url(), "pagination", {"nonzero": "true"}, jsonify_data=False)
                res.raise_for_status()

            self.logger.debug("Existing session is valid")
            return {
                "access_token": access_token,
                "token_type": token_type,
                "expires_in": expires_in,
                "valid_until": valid_until,
                "scope": "internal",
                "detail": f"logged in using authentication in {str(self._session_store)}",
                "refresh_token": refresh_token,
            }
        except Exception as exc:
            self.logger.debug("Existing session invalid or expired: %s", exc)
            self._logged_in = False
            self._update_session("Authorization", "")
            return None

    # -------------------------------------------------------------------------
    # RATE LIMITING
    # -------------------------------------------------------------------------

    def _apply_rate_limit(self) -> None:
        """Apply rate limiting if enabled.

        Sleeps to enforce the configured delay between requests when rate limiting
        is enabled. Thread-safe using an internal lock.
        """
        if not self._rate_limit_enabled:
            return
        with self._rate_limit_lock:
            current_time = time.time()
            time_since_last_request = current_time - self._last_request_time
            if time_since_last_request < self._rate_limit_delay:
                time.sleep(self._rate_limit_delay - time_since_last_request)
            self._last_request_time = time.time()

    def enable_rate_limiting(self, delay: float = 1.0) -> None:
        """Enable automatic rate limiting between requests.

        Args:
            delay: Seconds to wait between requests.
        """
        self._rate_limit_enabled = True
        self._rate_limit_delay = delay

    def disable_rate_limiting(self) -> None:
        """Disable automatic rate limiting."""
        self._rate_limit_enabled = False

    # -------------------------------------------------------------------------
    # LOGIN CHECK HELPER
    # -------------------------------------------------------------------------

    def _ensure_logged_in(self, method_name: str) -> None:
        """Raise exception if not logged in.

        Args:
            method_name: The name of the method that requires authentication.

        Raises:
            Exception: If the client is not authenticated.
        """
        if not self._logged_in:
            raise Exception(f"{method_name} can only be called when logged in")

    # -------------------------------------------------------------------------
    # CORE HTTP METHODS
    # -------------------------------------------------------------------------

    def _update_session(self, key: str, value: str) -> None:
        """Update a header in the session.

        Args:
            key: The header key to update.
            value: The header value to set.
        """
        self._session.headers[key] = value

    def _request_get(
        self, url: str, data_type: str = "regular", payload: dict | None = None, jsonify_data: bool = True
    ) -> Any:
        """Perform a GET request with various response handling modes.

        Args:
            url: The URL to request.
            data_type: Response handling mode - "regular", "results", "pagination", or "indexzero".
            payload: Query parameters to send with the request.
            jsonify_data: Whether to parse response as JSON.

        Returns:
            Response data based on data_type:
            - "regular": Full JSON response or None on error
            - "results": The "results" key from response
            - "pagination": All results across paginated responses
            - "indexzero": First item of "results" list
            If jsonify_data is False, returns raw requests.Response object.
        """
        self._apply_rate_limit()
        if data_type in ("results", "pagination"):
            data = [None]
        else:
            data = None
        if jsonify_data:
            try:
                res = self._session.get(url, params=payload)
                res.raise_for_status()
                data = res.json()
            except (requests.exceptions.HTTPError, AttributeError) as message:
                self.logger.error(message)
                return data
        else:
            res = self._session.get(url, params=payload)
            return res

        if data_type == "results":
            try:
                data = data["results"]
            except KeyError as message:
                self.logger.error("%s is not a key in the dictionary", message)
                return [None]
        elif data_type == "pagination":
            counter = 2
            next_data = data
            try:
                data = data["results"]
            except KeyError as message:
                self.logger.error("%s is not a key in the dictionary", message)
                return [None]

            if next_data.get("next"):
                self.logger.info("Found additional pages")
            while next_data.get("next"):
                self._apply_rate_limit()
                try:
                    res = self._session.get(next_data["next"])
                    res.raise_for_status()
                    next_data = res.json()
                except Exception as exc:
                    self.logger.error("Additional pages exist but could not be loaded.")
                    self.logger.exception(exc)
                    return data
                self.logger.debug("Loading page %d ...", counter)
                counter += 1
                for item in next_data["results"]:
                    data.append(item)
        elif data_type == "indexzero":
            try:
                data = data["results"][0]
            except (KeyError, IndexError) as warn:
                self.logger.warning(warn)
                return None

        return data

    def _request_post(
        self,
        url: str,
        payload: dict | None = None,
        timeout: int = 16,
        is_json: bool = False,
        jsonify_data: bool = True,
    ) -> Any:
        """Perform a POST request with various options.

        Args:
            url: The URL to request.
            payload: Data to send in the request body.
            timeout: Request timeout in seconds.
            is_json: Whether to send payload as JSON (vs form-encoded).
            jsonify_data: Whether to parse response as JSON.

        Returns:
            Parsed JSON response data if jsonify_data is True, otherwise
            raw requests.Response object. Returns None on error.
        """
        self._apply_rate_limit()
        data = None
        res = None
        try:
            if is_json:
                self._update_session("Content-Type", "application/json")
                res = self._session.post(url, json=payload, timeout=timeout)
                self._update_session("Content-Type", "application/x-www-form-urlencoded; charset=utf-8")
            else:
                res = self._session.post(url, data=payload, timeout=timeout)
            if res.status_code not in [200, 201, 202, 204, 301, 302, 303, 304, 307, 400, 401, 402, 403]:
                raise Exception(f"Received {res.status_code}")
            data = res.json()
        except Exception as message:
            self.logger.error("Error in request_post")
            self.logger.exception(message)
        if jsonify_data:
            return data
        return res

    # -------------------------------------------------------------------------
    # HELPER METHODS
    # -------------------------------------------------------------------------

    def _id_for_stock(self, symbol: str) -> str | None:
        """Get the instrument ID for a stock symbol.

        Args:
            symbol: The stock ticker symbol.

        Returns:
            The instrument ID string, or None if not found or on error.
        """
        try:
            symbol = symbol.upper().strip()
        except AttributeError as message:
            self.logger.exception(message)
            return None

        if symbol in INDEX_OPT_SYMBOLS:
            url = "https://api.robinhood.com/indexes/"
        else:
            url = instruments_url()
        payload = {"symbol": symbol}
        data = self._request_get(url, "indexzero", payload)
        return filter_data(data, "id", self.logger)

    @staticmethod
    def _get_sherrif_id(data: dict) -> str:
        """Extract the verification ID from a user-machine response.

        Args:
            data: The response dictionary from the user-machine endpoint.

        Returns:
            The verification ID string.

        Raises:
            Exception: If no 'id' key is present in the data.
        """
        if "id" in data:
            return data["id"]
        raise Exception("No verification ID returned in user-machine response")

    def _validate_sherrif_id(self, device_token: str, workflow_id: str) -> None:
        """Handle the device verification workflow for Robinhood login.

        This method polls the Robinhood API to complete device verification,
        handling various challenge types (prompt, SMS, email) and waiting
        for workflow approval.

        Args:
            device_token: The device token for this session.
            workflow_id: The verification workflow ID from the login response.

        Raises:
            TimeoutError: If verification times out after 120 seconds.
        """
        self.logger.debug("Starting verification process...")
        pathfinder_url = "https://api.robinhood.com/pathfinder/user_machine/"
        machine_payload = {"device_id": device_token, "flow": "suv", "input": {"workflow_id": workflow_id}}
        machine_data = self._request_post(pathfinder_url, machine_payload, is_json=True)

        machine_id = self._get_sherrif_id(machine_data)
        inquiries_url = f"https://api.robinhood.com/pathfinder/inquiries/{machine_id}/user_view/"

        start_time = time.time()

        while time.time() - start_time < 120:
            time.sleep(5)
            inquiries_response = self._request_get(inquiries_url)

            if not inquiries_response:
                self.logger.warning("No response from Robinhood API. Retrying...")
                continue

            if "context" in inquiries_response and "sheriff_challenge" in inquiries_response["context"]:
                challenge = inquiries_response["context"]["sheriff_challenge"]
                challenge_type = challenge["type"]
                challenge_status = challenge["status"]
                challenge_id = challenge["id"]
                if challenge_type == "prompt":
                    self.logger.info("Check robinhood app for device approvals method...")
                    prompt_url = f"https://api.robinhood.com/push/{challenge_id}/get_prompts_status/"
                    while True:
                        time.sleep(5)
                        prompt_challenge_status = self._request_get(url=prompt_url)
                        if prompt_challenge_status.get("challenge_status") == "validated":
                            break
                    break

                if challenge_status == "validated":
                    self.logger.info("Verification successful!")
                    break

                if challenge_type in ["sms", "email"] and challenge_status == "issued":
                    user_code = input(f"Enter the {challenge_type} verification code sent to your device: ")
                    challenge_url = f"https://api.robinhood.com/challenge/{challenge_id}/respond/"
                    challenge_payload = {"response": user_code}
                    challenge_response = self._request_post(challenge_url, challenge_payload)

                    if challenge_response.get("status") == "validated":
                        break

        inquiries_url = f"https://api.robinhood.com/pathfinder/inquiries/{machine_id}/user_view/"

        retry_attempts = 5
        while time.time() - start_time < 120:
            try:
                inquiries_payload = {"sequence": 0, "user_input": {"status": "continue"}}
                inquiries_response = self._request_post(inquiries_url, inquiries_payload, is_json=True)
                if (
                    "type_context" in inquiries_response
                    and inquiries_response["type_context"]["result"] == "workflow_status_approved"
                ):
                    self.logger.debug("Verification successful!")
                    return
                else:
                    time.sleep(5)
            except requests.exceptions.RequestException as error:
                time.sleep(5)
                self.logger.warning("API request failed: %s", error)
                retry_attempts -= 1
                if retry_attempts == 0:
                    raise TimeoutError("Max retries reached. Assuming login approved and proceeding.") from error
                self.logger.debug("Retrying workflow status check...")
                continue

            if not inquiries_response:
                time.sleep(5)
                self.logger.warning("No response from Robinhood API. Retrying...")
                retry_attempts -= 1
                if retry_attempts == 0:
                    raise TimeoutError("Max retries reached. Assuming login approved and proceeding.")
                continue

            workflow_status = inquiries_response.get("verification_workflow", {}).get("workflow_status")

            if workflow_status == "workflow_status_approved":
                self.logger.info("Workflow status approved! Proceeding with login...")
                return
            elif workflow_status == "workflow_status_internal_pending":
                self.logger.info("Still waiting for Robinhood to finalize login approval...")
            else:
                retry_attempts -= 1
                if retry_attempts == 0:
                    raise TimeoutError("Max retries reached. Assuming login approved and proceeding.")

        raise TimeoutError("Timeout reached. Assuming login is approved and proceeding.")

    # -------------------------------------------------------------------------
    # PUBLIC API METHODS
    # -------------------------------------------------------------------------

    def login(
        self,
        username: str,
        password: str,
        scope: str = "internal",
        store_session: bool = True,
        mfa_code: str | None = None,
    ) -> dict | None:
        """Handles the login process to Robinhood.

        Includes multifactor authentication, session persistence, and verification handling.
        """
        self.logger.debug("Starting login process...")
        device_token = generate_device_token()
        self._device_token = device_token

        login_payload = {
            "client_id": CLIENT_ID,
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

        data = self._request_post(LOGIN_URL, login_payload)

        if data:
            try:
                if "verification_workflow" in data:
                    self.logger.debug("Verification required, handling challenge...")
                    workflow_id = data["verification_workflow"]["id"]
                    self._validate_sherrif_id(str(login_payload["device_token"]), workflow_id)
                    data = self._request_post(LOGIN_URL, login_payload)

                if "access_token" in data:
                    token = f"{data['token_type']} {data['access_token']}"
                    self._update_session("Authorization", token)
                    self._logged_in = True

                if store_session:
                    if self._session_store.suffix != ".json":
                        raise ValueError("'session_store' will need to be a JSON file.")
                    session_data = {
                        # valid_until (arbitrary) should match the decoded access_token (jwt)
                        "valid_until": data["expires_in"] + int(time.time()),
                        "expires_in": data["expires_in"],
                        "token_type": data["token_type"],
                        "access_token": data["access_token"],
                        "refresh_token": data["refresh_token"],
                        "device_token": login_payload["device_token"],
                    }
                    self._session_store.parent.mkdir(exist_ok=True, parents=True)
                    self._session_store.write_text(json.dumps(session_data, indent=2))

                return data

            except Exception as exc:
                self.logger.error("Error during login verification")
                self.logger.exception(exc)

        self.logger.error("Login failed. Check credentials and try again.")
        return None

    def logout(self) -> None:
        """Clear session and logout."""
        if not self._logged_in:
            return
        self._logged_in = False
        self._update_session("Authorization", "")
        self.logger.info("Logged out successfully.")

    def load_portfolio_profile(self, account_number: str | None = None, info: str | None = None) -> Any:
        """Gets the information associated with the portfolios profile.

        Parameters:
            - Withdrawable amount.
            - Market value of account.
            - Excess margin.
        """
        self._ensure_logged_in("load_portfolio_profile")
        url = portfolio_profile_url(account_number)
        if account_number is not None:
            data = self._request_get(url)
        else:
            data = self._request_get(url, "indexzero")
        return filter_data(data, info, self.logger)

    def get_quotes(self, input_symbols: str | list, info: str | None = None) -> Any:
        """Takes any number of stock tickers and returns information pertaining to its price."""
        symbols = inputs_to_set(input_symbols)
        url = quotes_url()
        payload = {"symbols": ",".join(symbols)}
        data = self._request_get(url, "results", payload)

        if data is None or data == [None]:
            return data

        for count, item in enumerate(data):
            if item is None:
                self.logger.warning(error_ticker_does_not_exist(symbols[count]))

        data = [item for item in data if item is not None]

        return filter_data(data, info, self.logger)

    def get_all_positions(self, info: str | None = None) -> Any:
        """Returns a list containing every position ever traded."""
        self._ensure_logged_in("get_all_positions")
        url = positions_url()
        data = self._request_get(url, "pagination")
        return filter_data(data, info, self.logger)

    def get_watchlist_by_name(self, name: str = "Watchlist", info: str | None = None) -> Any:
        """Returns a list of information related to the stocks in a single watchlist."""
        self._ensure_logged_in("get_watchlist_by_name")
        all_watchlists = self._request_get(watchlists_url(), "results")
        watchlist_id = ""
        for wl in all_watchlists.get("results", []):
            if wl.get("display_name") == name:
                watchlist_id = wl.get("id", "")
                break

        url = watchlists_url(name)
        data = self._request_get(url, "list_id", {"list_id": watchlist_id})
        return filter_data(data, info, self.logger)

    def get_stock_historicals(
        self,
        input_symbols: str | list,
        interval: str = "hour",
        span: str = "week",
        bounds: str = "regular",
        info: str | None = None,
    ) -> Any:
        """Represents the historical data for a stock."""
        interval_check = ["5minute", "10minute", "hour", "day", "week"]
        span_check = ["day", "week", "month", "3month", "year", "5year"]
        bounds_check = ["extended", "regular", "trading"]

        if interval not in interval_check:
            self.logger.error('Interval must be "5minute","10minute","hour","day",or "week"')
            return [None]
        if span not in span_check:
            self.logger.warning('Span must be "day","week","month","3month","year",or "5year"')
            return [None]
        if bounds not in bounds_check:
            self.logger.warning('Bounds must be "extended","regular",or "trading"')
            return [None]
        if (bounds == "extended" or bounds == "trading") and span != "day":
            self.logger.warning('Extended and trading bounds can only be used with a span of "day"')
            return [None]

        symbols = inputs_to_set(input_symbols)
        url = historicals_url()
        payload = {"symbols": ",".join(symbols), "interval": interval, "span": span, "bounds": bounds}

        data = self._request_get(url, "results", payload)
        if data is None or data == [None]:
            return data

        hist_data = []
        for count, item in enumerate(data):
            if len(item.get("historicals", [])) == 0:
                self.logger.warning(error_ticker_does_not_exist(symbols[count]))
                continue
            stock_symbol = item["symbol"]
            for subitem in item["historicals"]:
                subitem["symbol"] = stock_symbol
                hist_data.append(subitem)

        return filter_data(hist_data, info, self.logger)
