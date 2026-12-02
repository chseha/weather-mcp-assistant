"""Weather MCP server using Open-Meteo's public APIs (MCP SDK v2)."""

import logging
import sys
from typing import Any

import httpx
from mcp.server import MCPServer

logging.basicConfig(level=logging.INFO, stream=sys.stderr, format='[MCP SERVER] %(message)s')
logger = logging.getLogger(__name__)
mcp = MCPServer('Weather MCP Assistant')

GEOCODING_URL = 'https://geocoding-api.open-meteo.com/v1/search'
FORECAST_URL = 'https://api.open-meteo.com/v1/forecast'
TIMEOUT = 15.0


def _request_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as client:
            response = client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError(f'Weather data request failed: {exc}') from exc
    if not isinstance(data, dict) or data.get('error'):
        raise ValueError(f'Weather API returned an error: {data}')
    return data


def _resolve_city(city: str) -> dict[str, Any]:
    parts = [part.strip() for part in city.split(',') if part.strip()]
    if not parts:
        raise ValueError('City must not be empty.')
    data = _request_json(GEOCODING_URL, {'name': parts[0], 'count': 20, 'language': 'en', 'format': 'json'})
    results = data.get('results') or []
    if not results:
        raise ValueError(f'City not found: {city}')
    if len(parts) > 1:
        region = parts[1].casefold()
        matches = [place for place in results if region in {
            str(place.get('admin1', '')).casefold(),
            str(place.get('country', '')).casefold(),
            str(place.get('country_code', '')).casefold(),
        }]
        if not matches:
            raise ValueError(f'No location matched the region in: {city}')
        results = matches
    return results[0]


def _location_name(place: dict[str, Any]) -> str:
    return ', '.join(str(part) for part in [place.get('name'), place.get('admin1'), place.get('country')] if part)


@mcp.tool()
def get_current_weather(city: str) -> dict[str, Any]:
    """Get current temperature, humidity, wind speed and observation time for a city. Use 'City, State' to disambiguate US cities."""
    logger.info('Executing get_current_weather(city=%r)', city)
    place = _resolve_city(city)
    data = _request_json(FORECAST_URL, {
        'latitude': place['latitude'], 'longitude': place['longitude'],
        'current': 'temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation',
        'timezone': 'auto',
    })
    current = data['current']
    result = {
        'location': _location_name(place),
        'observation_time': current['time'],
        'timezone': data.get('timezone'),
        'temperature_c': current['temperature_2m'],
        'relative_humidity_percent': current['relative_humidity_2m'],
        'wind_speed_kmh': current['wind_speed_10m'],
        'precipitation_mm': current['precipitation'],
        'source': 'Open-Meteo',
    }
    logger.info('get_current_weather completed: %s', result)
    return result


@mcp.tool()
def get_weather_forecast(city: str, days: int = 3) -> dict[str, Any]:
    """Get daily high/low temperatures and maximum precipitation probability for 1 to 7 forecast days in a city."""
    if not 1 <= days <= 7:
        raise ValueError('days must be between 1 and 7.')
    logger.info('Executing get_weather_forecast(city=%r, days=%d)', city, days)
    place = _resolve_city(city)
    data = _request_json(FORECAST_URL, {
        'latitude': place['latitude'], 'longitude': place['longitude'],
        'daily': 'temperature_2m_max,temperature_2m_min,precipitation_probability_max',
        'forecast_days': days, 'timezone': 'auto',
    })
    daily = data['daily']
    forecast = [
        {
            'date': date,
            'temperature_max_c': daily['temperature_2m_max'][index],
            'temperature_min_c': daily['temperature_2m_min'][index],
            'precipitation_probability_max_percent': daily['precipitation_probability_max'][index],
        }
        for index, date in enumerate(daily['time'])
    ]
    result = {'location': _location_name(place), 'timezone': data.get('timezone'), 'forecast': forecast, 'source': 'Open-Meteo'}
    logger.info('get_weather_forecast completed: %s', result)
    return result


if __name__ == '__main__':
    mcp.run(transport='stdio')
