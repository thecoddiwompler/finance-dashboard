"""settings.toml in the data folder: your choices that change the numbers."""

import pytest

from finance import tax
from finance.config import SettingsError, load_settings


def write(paths, text):
    paths.settings.write_text(text)
    return load_settings(paths)


def test_without_a_file_the_new_regime_starts_in_fy_2023_24(paths):
    assert load_settings(paths).new_regime_from == 2023


@pytest.mark.parametrize("value, year", [('"FY2022-23"', 2022), ('"FY 2024-25"', 2024), ('"never"', None)])
def test_new_regime_from(paths, value, year):
    assert write(paths, f"[tax]\nnew_regime_from = {value}\n").new_regime_from == year


@pytest.mark.parametrize("text", ['[tax]\nnew_regime_from = "2023"\n', '[tax]\nnew_regime_from = "FY2023-25"\n',
                                  '[tax\nnew_regime_from = "FY2023-24"\n'])
def test_a_mistake_names_the_file(paths, text):
    with pytest.raises(SettingsError, match="settings.toml"):
        write(paths, text)


def test_regime_by_year():
    assert [tax.regime(year, 2023) for year in (2022, 2023, 2026)] == ["old", "new", "new"]
    assert tax.regime(2026, None) == "old"
