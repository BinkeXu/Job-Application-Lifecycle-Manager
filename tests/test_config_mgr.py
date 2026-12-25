import json
from app.core.config_mgr import (
    get_active_root, set_active_root, load_config, load_config_from_root,
    save_config, is_config_complete, is_ai_enabled, DEFAULT_CONFIG,
)


def test_config_lifecycle(mocker, tmp_path):
    global_cfg = tmp_path / "global_config.json"
    mocker.patch("app.core.config_mgr.get_global_config_path", return_value=global_cfg)

    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir()

    assert get_active_root() is None
    set_active_root(workspace_root)
    assert get_active_root() == str(workspace_root)

    cfg = load_config()
    assert cfg["user_name"] == ""
    assert cfg["ai_enabled"] is False
    assert is_ai_enabled() is False

    # Mutating returned dict MUST NOT corrupt DEFAULT_CONFIG singleton
    cfg["user_name"] = "Alice"
    cfg["cv_template_path"] = "hello.docx"
    cfg["cover_letter_template_path"] = "hi.docx"
    assert DEFAULT_CONFIG["user_name"] == ""

    save_config(cfg)
    assert load_config()["user_name"] == "Alice"
    assert is_config_complete() is True

    # load_config_from_root peeks without mutating active_root
    other = tmp_path / "other"
    other.mkdir()
    (other / "jalm_config.json").write_text(json.dumps({"user_name": "Bob", "ai_enabled": True}), encoding="utf-8")
    peeked = load_config_from_root(other)
    assert peeked["user_name"] == "Bob"
    assert peeked["ai_enabled"] is True
    assert get_active_root() == str(workspace_root)
