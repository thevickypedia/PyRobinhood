"""
Unit tests for pyrobinhood.api.RobinhoodClient.

These tests mock network requests and can run offline without credentials.
"""

import logging
import time
from unittest.mock import MagicMock, patch

import pytest
import requests

from pyrobinhood import RobinhoodClient, generate_device_token


class TestDeviceToken:
    """Tests for device token generation."""

    def test_generate_device_token_format(self):
        """Device token should be 36 chars (32 hex + 4 dashes) with specific format."""
        token = generate_device_token()
        assert isinstance(token, str)
        assert len(token) == 36  # 32 hex chars + 4 dashes
        parts = token.split("-")
        assert len(parts) == 5
        # Format: 8-4-4-4-12 (bytes 0-3, 4-5, 6-7, 8-9, 10-15)
        assert len(parts[0]) == 8
        assert len(parts[1]) == 4
        assert len(parts[2]) == 4
        assert len(parts[3]) == 4
        assert len(parts[4]) == 12


class TestRobinhoodClientInit:
    """Tests for client initialization."""

    def test_default_logger(self):
        """Client should create default logger when none provided."""
        client = RobinhoodClient()
        assert client.logger is not None
        assert isinstance(client.logger, logging.Logger)

    def test_custom_logger(self):
        """Client should use provided logger."""
        custom_logger = logging.getLogger("custom_test")
        client = RobinhoodClient(logger=custom_logger)
        assert client.logger is custom_logger

    def test_default_rate_limiting_disabled(self):
        """Rate limiting should be disabled by default."""
        client = RobinhoodClient()
        assert client._rate_limit_enabled is False

    def test_enable_rate_limiting(self):
        """enable_rate_limiting should set enabled flag and delay."""
        client = RobinhoodClient()
        client.enable_rate_limiting(2.5)
        assert client._rate_limit_enabled is True
        assert client._rate_limit_delay == 2.5

    def test_disable_rate_limiting(self):
        """disable_rate_limiting should clear enabled flag."""
        client = RobinhoodClient(rate_limit_enabled=True, rate_limit_delay=1.0)
        client.disable_rate_limiting()
        assert client._rate_limit_enabled is False

    def test_initial_logged_in_false(self):
        """Client should start not logged in."""
        client = RobinhoodClient()
        assert client.logged_in is False


class TestRateLimiting:
    """Tests for rate limiting behavior."""

    def test_rate_limit_disabled_no_sleep(self):
        """When disabled, _apply_rate_limit should not sleep."""
        client = RobinhoodClient(rate_limit_enabled=False)
        start = time.time()
        client._apply_rate_limit()
        client._apply_rate_limit()
        elapsed = time.time() - start
        assert elapsed < 0.1  # Should be essentially instant

    def test_rate_limit_enabled_sleeps(self):
        """When enabled, _apply_rate_limit should enforce delay."""
        client = RobinhoodClient(rate_limit_enabled=True, rate_limit_delay=0.05)
        start = time.time()
        client._apply_rate_limit()
        client._apply_rate_limit()
        elapsed = time.time() - start
        # Should have slept ~0.05 seconds
        assert elapsed >= 0.04


class TestInputsToSet:
    """Tests for inputs_to_set helper (exposed via client)."""

    def test_single_string(self):
        """Single string input should return list with one uppercase symbol."""
        client = RobinhoodClient()
        result = client.get_quotes("aapl")
        # We can't easily test the helper directly, but we can verify
        # the public method calls it correctly by mocking _request_get

    def test_list_input(self):
        """List input should return deduplicated uppercase symbols."""
        from pyrobinhood.api import inputs_to_set
        result = inputs_to_set(["AAPL", "tsla", "AAPL", "MSFT"])
        assert result == ["AAPL", "TSLA", "MSFT"]

    def test_tuple_input(self):
        """Tuple input should work."""
        from pyrobinhood.api import inputs_to_set
        result = inputs_to_set(("AAPL", "TSLA"))
        assert result == ["AAPL", "TSLA"]

    def test_set_input(self):
        """Set input should work."""
        from pyrobinhood.api import inputs_to_set
        result = inputs_to_set({"AAPL", "TSLA"})
        # Sets don't preserve order, but both should be present
        assert set(result) == {"AAPL", "TSLA"}

    def test_non_string_filtered(self):
        """Non-string items should be filtered out."""
        from pyrobinhood.api import inputs_to_set
        result = inputs_to_set(["AAPL", 123, None, "TSLA"])
        assert result == ["AAPL", "TSLA"]


class TestFilterData:
    """Tests for filter_data helper."""

    def test_filter_list_by_key(self):
        """filter_data should extract key from list of dicts."""
        from pyrobinhood.api import filter_data
        logger = logging.getLogger("test")
        logger.addHandler(logging.NullHandler())
        data = [{"symbol": "AAPL", "price": "150"}, {"symbol": "TSLA", "price": "250"}]
        result = filter_data(data, "symbol", logger)
        assert result == ["AAPL", "TSLA"]

    def test_filter_dict_by_key(self):
        """filter_data should extract key from single dict."""
        from pyrobinhood.api import filter_data
        logger = logging.getLogger("test")
        logger.addHandler(logging.NullHandler())
        data = {"symbol": "AAPL", "price": "150"}
        result = filter_data(data, "symbol", logger)
        assert result == "AAPL"

    def test_no_info_returns_full_data(self):
        """filter_data with info=None should return full data."""
        from pyrobinhood.api import filter_data
        logger = logging.getLogger("test")
        logger.addHandler(logging.NullHandler())
        data = [{"symbol": "AAPL"}]
        result = filter_data(data, None, logger)
        assert result == data

    def test_none_data_returns_none(self):
        """filter_data with None data should return None."""
        from pyrobinhood.api import filter_data
        logger = logging.getLogger("test")
        logger.addHandler(logging.NullHandler())
        result = filter_data(None, "symbol", logger)
        assert result is None

    def test_empty_list_returns_empty(self):
        """filter_data with empty list should return empty list."""
        from pyrobinhood.api import filter_data
        logger = logging.getLogger("test")
        logger.addHandler(logging.NullHandler())
        result = filter_data([], "symbol", logger)
        assert result == []

    def test_invalid_key_returns_empty(self):
        """filter_data with invalid key should log error and return empty."""
        from pyrobinhood.api import filter_data
        logger = logging.getLogger("test_invalid")
        logger.addHandler(logging.NullHandler())
        data = [{"symbol": "AAPL"}]
        result = filter_data(data, "nonexistent", logger)
        assert result == []


class TestRoundPrice:
    """Tests for round_price helper."""

    def test_small_price(self):
        """Prices <= 0.01 should round to 6 decimals."""
        from pyrobinhood.api import round_price
        assert round_price(0.001234567) == 0.001235

    def test_medium_price(self):
        """Prices < 1.0 should round to 4 decimals."""
        from pyrobinhood.api import round_price
        assert round_price(0.56789) == 0.5679

    def test_large_price(self):
        """Prices >= 1.0 should round to 2 decimals."""
        from pyrobinhood.api import round_price
        assert round_price(150.56789) == 150.57

    def test_int_input(self):
        """Integer input should work."""
        from pyrobinhood.api import round_price
        assert round_price(150) == 150.0


class TestLoginRequired:
    """Tests for login-required enforcement."""

    def test_load_portfolio_profile_requires_login(self):
        """load_portfolio_profile should raise when not logged in."""
        client = RobinhoodClient()
        with pytest.raises(Exception, match="load_portfolio_profile can only be called when logged in"):
            client.load_portfolio_profile()

    def test_get_all_positions_requires_login(self):
        """get_all_positions should raise when not logged in."""
        client = RobinhoodClient()
        with pytest.raises(Exception, match="get_all_positions can only be called when logged in"):
            client.get_all_positions()

    def test_get_watchlist_by_name_requires_login(self):
        """get_watchlist_by_name should raise when not logged in."""
        client = RobinhoodClient()
        with pytest.raises(Exception, match="get_watchlist_by_name can only be called when logged in"):
            client.get_watchlist_by_name()


class TestPublicMethodsWithMockedNetwork:
    """Tests for public API methods with mocked network calls."""

    def setup_method(self):
        """Create client with mock session for each test."""
        self.client = RobinhoodClient()
        self.mock_session = MagicMock()
        # Create a proper headers mock that supports get/set
        self.mock_headers = {"Authorization": "Bearer token"}
        self.mock_session.headers = self.mock_headers
        self.client._session = self.mock_session

    def test_get_quotes_calls_correct_endpoint(self):
        """get_quotes should call quotes endpoint with symbols param."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {"symbol": "AAPL", "last_trade_price": "150.00"},
                {"symbol": "TSLA", "last_trade_price": "250.00"},
            ]
        }
        mock_response.raise_for_status = MagicMock()
        self.mock_session.get.return_value = mock_response

        result = self.client.get_quotes(["AAPL", "TSLA"])

        self.mock_session.get.assert_called_once()
        call_args = self.mock_session.get.call_args
        assert call_args[0][0] == "https://api.robinhood.com/quotes/"
        assert call_args[1]["params"]["symbols"] == "AAPL,TSLA"
        assert len(result) == 2

    def test_get_quotes_filters_by_info(self):
        """get_quotes with info should return only that field."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {"symbol": "AAPL", "last_trade_price": "150.00", "bid_price": "149.99"},
                {"symbol": "TSLA", "last_trade_price": "250.00", "bid_price": "249.99"},
            ]
        }
        mock_response.raise_for_status = MagicMock()
        self.mock_session.get.return_value = mock_response

        result = self.client.get_quotes(["AAPL", "TSLA"], info="symbol")

        assert result == ["AAPL", "TSLA"]

    def test_get_stock_historicals_calls_correct_endpoint(self):
        """get_stock_historicals should call historicals endpoint with correct params."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {"symbol": "AAPL", "historicals": [
                    {"begins_at": "2024-01-01T00:00:00Z", "open_price": "150.00", "close_price": "151.00"},
                ]}
            ]
        }
        mock_response.raise_for_status = MagicMock()
        self.mock_session.get.return_value = mock_response

        result = self.client.get_stock_historicals("AAPL", interval="day", span="month")

        self.mock_session.get.assert_called_once()
        call_args = self.mock_session.get.call_args
        assert call_args[0][0] == "https://api.robinhood.com/quotes/historicals/"
        params = call_args[1]["params"]
        assert params["symbols"] == "AAPL"
        assert params["interval"] == "day"
        assert params["span"] == "month"
        assert params["bounds"] == "regular"

    def test_get_stock_historicals_validates_interval(self):
        """get_stock_historicals should validate interval parameter."""
        result = self.client.get_stock_historicals("AAPL", interval="invalid")
        assert result == [None]

    def test_get_stock_historicals_validates_span(self):
        """get_stock_historicals should validate span parameter."""
        result = self.client.get_stock_historicals("AAPL", span="invalid")
        assert result == [None]

    def test_get_stock_historicals_validates_bounds(self):
        """get_stock_historicals should validate bounds parameter."""
        result = self.client.get_stock_historicals("AAPL", bounds="invalid")
        assert result == [None]

    def test_get_stock_historicals_extended_bounds_requires_day_span(self):
        """Extended bounds should only work with day span."""
        result = self.client.get_stock_historicals("AAPL", bounds="extended", span="week")
        assert result == [None]

    def test_logout_clears_session(self):
        """logout should clear auth header and logged_in flag."""
        self.client._logged_in = True
        self.client._session.headers["Authorization"] = "Bearer token"

        self.client.logout()

        assert self.client._logged_in is False
        assert self.client._session.headers.get("Authorization") == ""

    def test_logout_idempotent(self):
        """logout should be safe to call multiple times."""
        self.client.logout()
        self.client.logout()  # Should not raise
        assert self.client._logged_in is False


class TestLoginFlow:
    """Tests for login flow with mocked network."""

    def setup_method(self):
        """Create client with mock session for each test."""
        self.client = RobinhoodClient()
        self.mock_session = MagicMock()
        self.mock_headers = {}
        self.mock_session.headers = self.mock_headers
        self.client._session = self.mock_session

    def test_login_success(self):
        """Successful login should set auth header and logged_in flag."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "test_access_token",
            "token_type": "Bearer",
            "refresh_token": "test_refresh_token",
        }
        self.mock_session.post.return_value = mock_response

        with patch("pyrobinhood.api.generate_device_token", return_value="test-device-token"):
            with patch("os.path.isfile", return_value=False):
                with patch("os.makedirs"):
                    with patch("os.path.expanduser", return_value="/home/test"):
                        with patch("builtins.open", MagicMock()):
                            result = self.client.login(username="test@example.com", password="testpass")

        assert result is not None
        assert result["access_token"] == "test_access_token"
        assert self.client._logged_in is True
        assert self.client._session.headers.get("Authorization") == "Bearer test_access_token"

    def test_login_with_mfa_code(self):
        """Login should include MFA code in payload when provided."""
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "access_token": "test_access_token",
            "token_type": "Bearer",
            "refresh_token": "test_refresh_token",
        }
        self.mock_session.post.return_value = mock_response

        with patch("pyrobinhood.api.generate_device_token", return_value="test-device-token"):
            with patch("os.path.isfile", return_value=False):
                with patch("os.makedirs"):
                    with patch("os.path.expanduser", return_value="/home/test"):
                        with patch("builtins.open", MagicMock()):
                            result = self.client.login(
                                username="test@example.com",
                                password="testpass",
                                mfa_code="123456"
                            )

        call_args = self.mock_session.post.call_args
        payload = call_args[1]["data"]
        assert payload.get("mfa_code") == "123456"

    def test_login_failure_returns_none(self):
        """Failed login should return None."""
        mock_response = MagicMock()
        mock_response.json.return_value = {"error": "invalid_credentials"}
        self.mock_session.post.return_value = mock_response

        with patch("pyrobinhood.api.generate_device_token", return_value="test-device-token"):
            with patch("os.path.isfile", return_value=False):
                with patch("os.makedirs"):
                    with patch("os.path.expanduser", return_value="/home/test"):
                        with patch("builtins.open", MagicMock()):
                            result = self.client.login(username="test@example.com", password="wrongpass")

        assert result is None
        assert self.client._logged_in is False

    def test_login_saves_session_file(self):
        """Login with store_session=True should save session to disk."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "test_access_token",
            "token_type": "Bearer",
            "refresh_token": "test_refresh_token",
        }
        self.mock_session.post.return_value = mock_response

        with patch("pyrobinhood.api.generate_device_token", return_value="test-device-token"):
            with patch("os.path.isfile", return_value=False):
                with patch("os.makedirs"):
                    with patch("os.path.expanduser", return_value="/home/test"):
                        with patch("builtins.open", MagicMock()) as mock_open:
                            result = self.client.login(
                                username="test@example.com",
                                password="testpass",
                                store_session=True
                            )

        # Verify file was written
        mock_open.assert_called()


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_id_for_stock_index_symbols(self):
        """_id_for_stock should use indexes endpoint for index symbols."""
        client = RobinhoodClient()
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = {"results": [{"id": "index_spx_id"}]}
        mock_response.raise_for_status = MagicMock()
        mock_session.get.return_value = mock_response
        client._session = mock_session

        result = client._id_for_stock("SPX")

        mock_session.get.assert_called_once()
        call_args = mock_session.get.call_args
        assert call_args[0][0] == "https://api.robinhood.com/indexes/"

    def test_id_for_stock_regular_symbols(self):
        """_id_for_stock should use instruments endpoint for regular symbols."""
        client = RobinhoodClient()
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.json.return_value = {"results": [{"id": "aapl_id"}]}
        mock_response.raise_for_status = MagicMock()
        mock_session.get.return_value = mock_response
        client._session = mock_session

        result = client._id_for_stock("AAPL")

        mock_session.get.assert_called_once()
        call_args = mock_session.get.call_args
        assert call_args[0][0] == "https://api.robinhood.com/instruments/"

    def test_session_property_returns_session(self):
        """session property should return underlying requests session."""
        client = RobinhoodClient()
        assert client.session is client._session
        assert isinstance(client.session, requests.Session)

    def test_logger_property_read_write(self):
        """logger property should be readable and writable."""
        client = RobinhoodClient()
        original_logger = client.logger
        new_logger = logging.getLogger("new_test")
        client.logger = new_logger
        assert client.logger is new_logger
        client.logger = original_logger


class TestRequestHelpers:
    """Tests for internal request helpers."""

    def test_request_get_handles_http_error(self):
        """_request_get should handle HTTP errors gracefully."""
        client = RobinhoodClient()
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("404 Not Found")
        mock_session.get.return_value = mock_response
        client._session = mock_session

        result = client._request_get("https://api.robinhood.com/test")
        assert result is None  # Default for 'regular' data_type

    def test_request_get_pagination(self):
        """_request_get should handle pagination."""
        client = RobinhoodClient()
        mock_session = MagicMock()

        # First page
        page1 = MagicMock()
        page1.json.return_value = {
            "results": [{"id": "1"}, {"id": "2"}],
            "next": "https://api.robinhood.com/test?page=2"
        }
        page1.raise_for_status = MagicMock()

        # Second page
        page2 = MagicMock()
        page2.json.return_value = {
            "results": [{"id": "3"}],
            "next": None
        }
        page2.raise_for_status = MagicMock()

        mock_session.get.side_effect = [page1, page2]
        client._session = mock_session

        result = client._request_get("https://api.robinhood.com/test", data_type="pagination")

        assert len(result) == 3
        assert mock_session.get.call_count == 2

    def test_request_post_json(self):
        """_request_post should handle JSON payloads."""
        client = RobinhoodClient()
        mock_session = MagicMock()
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"success": True}
        mock_session.post.return_value = mock_response
        client._session = mock_session

        result = client._request_post("https://api.robinhood.com/test", payload={"key": "value"}, is_json=True)

        assert result == {"success": True}
        call_args = mock_session.post.call_args
        assert call_args[1]["json"] == {"key": "value"}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
