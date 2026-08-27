"""
HSLViewer UI Styleguide

Central place for UI spacing, style names, and small helpers to keep
enterprise-grade consistency across dialogs and toolbars.

This complements theme tokens in `hslviewer.theme`.
"""

import tkinter as tk

# Spacing and sizing
PAD_X = 10
PAD_Y = 6
GAP_X = 8
GAP_Y = 6

# Common ttk style names
STYLE_CMD_BAR_BTN = "CommandBar.TButton"
STYLE_CMD_BAR_CHECK = "CommandBar.TCheckbutton"
STYLE_DIALOG_BTN = "Dialog.TButton"
STYLE_POPOVER_BTN = "Popover.TButton"
STYLE_POPOVER_CHECK = "Popover.TCheckbutton"

def apply_padding(widget, x=PAD_X, y=PAD_Y):
    try:
        widget.pack_configure(padx=x, pady=y)
    except tk.TclError:
        try:
            widget.grid_configure(padx=x, pady=y)
        except tk.TclError:
            pass
