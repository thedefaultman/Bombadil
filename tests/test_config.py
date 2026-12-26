import pytest

from bombadil import config


def test_defaults(home):
    cfg = config.load()
    assert cfg.provider == "claude" and cfg.snapshots and not cfg.configured


def test_user_config_overrides(home):
    config.save_user("codex", model="o4-mini")
    cfg = config.load()
    assert (cfg.provider, cfg.model, cfg.configured) == ("codex", "o4-mini", True)


def test_unknown_provider_rejected(home):
    config.user_config_path().parent.mkdir(parents=True)
    config.user_config_path().write_text('provider = "gemini"\n')
    with pytest.raises(ValueError):
        config.load()


def test_claude_defaults_to_sonnet_and_codex_to_its_own_default(home):
    cfg = config.load()
    assert cfg.model_for("claude") == "sonnet" and cfg.model_for("codex") is None


def test_models_are_set_per_provider_and_a_bare_model_is_for_the_configured_one(home):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "claude"\n[models]\nclaude = "claude-opus-5-5"\ncodex = "gpt-x"\n')
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.model_for("codex")) == ("claude-opus-5-5", "gpt-x")
    path.write_text('provider = "codex"\nmodel = "o4-mini"\n')
    cfg = config.load()
    assert cfg.model_for("codex") == "o4-mini" and cfg.model_for("claude") == "sonnet"


def test_switching_provider_keeps_the_models(home):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "claude"\n[models]\ncodex = "gpt-x"\n')
    config.save_user("codex")
    assert config.load().model_for("codex") == "gpt-x" and config.load().provider == "codex"


def test_switches_set_by_hand_stay_when_the_provider_changes(home):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "claude"\nrecovery = false\nsnapshots = false\n')
    config.save_user("codex")
    text = path.read_text()
    assert "recovery = false" in text and "snapshots = false" in text


def test_a_config_file_with_a_typo_is_left_out_instead_of_stopping_the_daemon(home, capsys):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "codex\n')
    assert config.load().provider == "claude"
    assert "not valid TOML" in capsys.readouterr().err


def test_the_effort_is_read_per_provider_and_only_a_level_is_passed_on(home):
    assert config.load().effort_for("claude") is None
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "claude"\n[effort]\nclaude = "high"\ncodex = "enormous"\n')
    cfg = config.load()
    assert (cfg.effort_for("claude"), cfg.effort_for("codex")) == ("high", None)
    path.write_text('provider = "claude"\n[effort]\nclaude = "default"\n')
    assert config.load().effort_for("claude") is None
    path.write_text('provider = "claude"\nmodels = "opus"\neffort = "high"\n')     # not tables: left out
    cfg = config.load()
    assert cfg.model_for("claude") == "sonnet" and cfg.effort_for("claude") is None


def test_the_two_config_files_are_merged_key_by_key_in_their_tables(home, monkeypatch, tmp_path):
    system = tmp_path / "system.toml"
    system.write_text('[models]\ncodex = "gpt-x"\nclaude = "haiku"\n[effort]\nclaude = "low"\n')
    monkeypatch.setattr(config, "SYSTEM_CONFIG", system)
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "claude"\n[models]\nclaude = "opus"\n')
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.model_for("codex"), cfg.effort_for("claude")) == ("opus", "gpt-x", "low")


def test_a_choice_changes_only_its_own_lines(home):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    before = ('# mine\nprovider = "claude"\nrecovery = false\n\n[models]\ncodex = "gpt-x"  # theirs\n'
              'claude = "claude-opus-5-5"   # pinned\n\n[other]\nkept = 1\n')
    path.write_text(before)
    assert config.save_choice("claude", model="fable")
    assert path.read_text() == before.replace('"claude-opus-5-5"', '"fable"')
    assert config.save_choice("claude", effort="max")
    assert path.read_text() == before.replace('"claude-opus-5-5"', '"fable"') + '\n[effort]\nclaude = "max"\n'
    assert config.save_choice("claude", effort="default")
    assert config.load().effort_for("claude") is None and 'claude = "default"' in path.read_text()


@pytest.mark.parametrize("text", ['provider = "claude"\n',
                                  'provider = "claude"\n[models]\n\n[effort]\nclaude = "low"\n',
                                  'provider = "claude"\n[models]  # which\ncodex = "x"\n'])
def test_a_choice_is_added_where_there_was_none(home, text):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text(text)
    assert config.save_choice("claude", model="opus", effort="high")
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.effort_for("claude")) == ("opus", "high")


def test_a_choice_never_makes_the_file_that_says_an_ai_was_picked(home):
    assert not config.save_choice("claude", model="opus")
    assert not config.user_config_path().exists() and not config.load().configured


@pytest.mark.parametrize("text", ['provider = "claude\n',                              # a typo
                                  'provider = "claude"\nmodels = { claude = "x" }\n',     # a shape it cannot edit
                                  'provider = "claude"\nmodels.claude = "x"\n'])
def test_a_file_that_cannot_be_edited_is_left_as_it_is(home, text):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text(text)
    assert not config.save_choice("claude", model="opus")
    assert path.read_text() == text


def test_a_choice_follows_a_link_to_the_persons_own_copy(home, tmp_path):
    real = tmp_path / "dotfiles.toml"
    real.write_text('provider = "claude"\n')
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.symlink_to(real)
    assert config.save_choice("claude", model="opus")
    assert path.is_symlink() and 'claude = "opus"' in real.read_text()


def test_switching_provider_keeps_the_effort_too(home):
    path = config.user_config_path()
    path.parent.mkdir(parents=True)
    path.write_text('provider = "claude"\n[models]\nclaude = "opus"\n[effort]\nclaude = "high"\n')
    config.save_user("codex")
    config.save_user("claude")
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.effort_for("claude")) == ("opus", "high")
