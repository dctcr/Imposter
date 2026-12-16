from imposter.content.catalog import ContentCatalog
from imposter.core.config import (
    BALANCED_PARAMS,
    CategorySelection,
    GameConfig,
    SelectionConfig,
    Strategy,
)


def test_defaults_match_settings_example() -> None:
    config = GameConfig()
    assert config.mode == "classic" and config.imposter_count == 1
    assert config.selection.strategy is Strategy.BALANCED
    assert config.selection.params == BALANCED_PARAMS
    assert config.options_for("classic") == {"hints": False}
    assert config.options_for("unknown") == {}
    assert config.show_category and not config.timer.enabled and config.timer.seconds == 180


def test_with_mode_option_keeps_other_modes() -> None:
    config = GameConfig().with_mode_option("classic", "hints", True)
    assert config.options_for("classic") == {"hints": True}
    assert config.options_for("hidden") == {}
    assert GameConfig().options_for("classic") == {"hints": False}


def test_effective_params() -> None:
    assert SelectionConfig().effective_params() == BALANCED_PARAMS
    assert SelectionConfig(Strategy.RANDOM).effective_params() is None


def test_enabled_ids(valid_catalog: ContentCatalog) -> None:
    assert CategorySelection().enabled_ids(valid_catalog) == ("fruit", "tools")
    chosen = CategorySelection(use_all=False, selected=("tools", "gone"))
    assert chosen.enabled_ids(valid_catalog) == ("tools",)
    assert CategorySelection(use_all=False).enabled_ids(valid_catalog) == ()


def test_configs_compare_by_value() -> None:
    assert GameConfig() == GameConfig()
    assert GameConfig().with_mode_option("classic", "hints", True) != GameConfig()
