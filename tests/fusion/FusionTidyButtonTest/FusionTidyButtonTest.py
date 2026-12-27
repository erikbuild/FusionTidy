# ABOUTME: In-Fusion check of where FusionTidy puts its button: starts and stops the add-in's code under a command id
# ABOUTME: of its own, as shipped and with other settings in config.json, and logs PASS/FAIL lines.
import importlib.util
import json
import os
import shutil
import tempfile
import time
import traceback
from xml.etree import ElementTree

import adsk
import adsk.core

TAG = 'FusionTidyButtonTest'
ADDIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ADDIN_FILE = 'erikbuild-FusionTidy.py'
BUTTON_ID = TAG + '_button'
OWN_PANEL = TAG + '_panel'
OWN_PANEL_CONFIG = json.dumps({'use_custom_panel': True, 'panel_id': OWN_PANEL, 'panel_name': 'TEST'})

_results = []


def check(condition, label):
    _results.append((bool(condition), label))


def report(app):
    failures = [label for ok, label in _results if not ok]
    for ok, label in _results:
        app.log('[{}] {} {}'.format(TAG, 'PASS' if ok else 'FAIL', label))
    app.log('[{}] ==== {} passed, {} failed ===='.format(TAG, len(_results) - len(failures), len(failures)))
    _results.clear()


def addin_with_config(folder, text):
    """A copy of the add-in in folder, with text as its config.json."""
    os.makedirs(folder)
    shutil.copy(os.path.join(ADDIN_DIR, ADDIN_FILE), folder)
    shutil.copytree(os.path.join(ADDIN_DIR, 'resources'), os.path.join(folder, 'resources'))
    with open(os.path.join(folder, 'config.json'), 'w') as file:
        file.write(text)
    return folder


def load_addin(folder):
    """Imports the add-in in folder fresh, with a command id that a running copy doesn't use."""
    spec = importlib.util.spec_from_file_location('fusiontidy_under_test', os.path.join(folder, ADDIN_FILE))
    addin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(addin)
    addin.CMD_ID = BUTTON_ID
    return addin


def solid_tab_panels(app):
    """The panels on the design workspace's Solid tab."""
    workspace = app.userInterface.workspaces.itemById('FusionSolidEnvironment')
    return workspace.toolbarTabs.itemById('SolidTab').toolbarPanels


def controls_on_solid_tab(app):
    return {panel.id: [control.id for control in panel.controls] for panel in solid_tab_panels(app)}


def panels_remembering_pin(app):
    """The panels on the Solid tab in which Fusion remembers the button as pinned. It shows the button in all of them
    from its next start on. The API reports only the panels that hold it."""
    end = time.monotonic() + 1  # Fusion takes note of a pin within a fifth of a second of processing events.
    while time.monotonic() < end:
        adsk.doEvents()
    text = app.executeTextCommand('Options.Get ToolbarCustomizationXMLString')
    toolbars = ElementTree.fromstring(text[text.index('<ToolbarCustomization>'):])
    pins = {panel.get('Id'): panel.get('Value').split(';')
            for panel in toolbars.iterfind('Toolbar[@Id="FusionAssetType"]/Panel')}
    return [panel.id for panel in solid_tab_panels(app) if BUTTON_ID in pins.get(panel.id, [])]


def check_where_the_button_goes(app, folder, expected, case):
    before = controls_on_solid_tab(app)
    addin = load_addin(folder)
    addin.run({})
    pinned = [panel.id for panel in solid_tab_panels(app) if panel.promotedControls.itemById(BUTTON_ID)]
    remembered = panels_remembering_pin(app)
    addin.stop({})
    check(pinned == [expected], '{}, the button is pinned on the Solid tab in {} (expected {})'.format(
        case, pinned, expected))
    check(remembered == [expected], '{}, Fusion remembers the pin in {} (expected {})'.format(
        case, remembered, expected))
    check(controls_on_solid_tab(app) == before, '{}, stopping the add-in leaves the Solid tab as it was'.format(case))


def run(context):
    app = adsk.core.Application.get()
    try:
        with tempfile.TemporaryDirectory() as copies:
            own = addin_with_config(os.path.join(copies, 'own'), OWN_PANEL_CONFIG)
            broken = addin_with_config(os.path.join(copies, 'broken'), OWN_PANEL_CONFIG[:-1])
            check_where_the_button_goes(app, ADDIN_DIR, 'InspectPanel', 'as shipped')
            check_where_the_button_goes(app, broken, 'InspectPanel', 'with a mistake in config.json')
            check_where_the_button_goes(app, own, OWN_PANEL, 'with use_custom_panel on')
    except Exception:
        check(False, 'test run raised:\n{}'.format(traceback.format_exc()))
    report(app)
