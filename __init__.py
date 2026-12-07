"""LichtFeld plugin entry points."""

def on_load():
    from . import panel
    panel.start()


def on_unload():
    from . import panel
    panel.stop()
