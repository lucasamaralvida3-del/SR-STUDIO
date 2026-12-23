def test_premium_modules_import_without_starting_tk() -> None:
    from srstudio.app.ui_kit import IconButton, ToastManager, Tooltip

    assert IconButton is not None
    assert ToastManager is not None
    assert Tooltip is not None
