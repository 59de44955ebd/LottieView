import base64
import json
import os
import sys
import traceback
import zipfile

from winapp.common_structs import SHELLEXECUTEINFOW
from winapp.dialogs import *
from winapp.mainwin_themed import *
from winapp.themes import *

from webview2.embed.winapp import *

from resources import *

APP_NAME = 'LottieView'
APP_VERSION = '0.3'
APP_DIR = os.path.dirname(__file__)
IS_FROZEN = getattr(sys, 'frozen', False)

if IS_FROZEN:
    HMOD_RESOURCES = kernel32.GetModuleHandleW(None)
else:
    HMOD_RESOURCES = kernel32.LoadLibraryW(os.path.join(APP_DIR, 'resources.dll'))

env_options = EnvironmentOptions()

# Use a local profile folder
if IS_FROZEN:
    env_options.USER_DATA_FOLDER = os.path.join(APP_DIR, 'profile')

# Allow to use a custom runtime (download .cab and extract e.g. with 7-Zip as local folder 'runtime')
if os.path.isdir(os.path.join(APP_DIR, 'runtime')):
    env_options.BROWSER_EXECUTABLE_FOLDER = os.path.join(APP_DIR, 'runtime')

TMP_DIR = os.environ['TMP']

DROP_INIT_JS = """
window.addEventListener('DOMContentLoaded', () => {
    const drop_target = document.querySelector('html');
    drop_target.addEventListener('dragover', (evt) => {
        if (evt.dataTransfer.files) {
            evt.stopPropagation();
            evt.preventDefault();
        }
    });
    drop_target.addEventListener('drop', (evt) => {
        if (evt.dataTransfer.files.length) {
            evt.stopPropagation();
            evt.preventDefault();
            chrome.webview.postMessageWithAdditionalObjects('files_dropped', evt.dataTransfer.files);
        }
    });
});
"""


########################################
#
########################################
class Main(MainWin):

    ########################################
    #
    ########################################
    def __init__(self):
        self._fullscreen = False

        super().__init__(
            window_title = APP_NAME,
            h_accel = user32.LoadAcceleratorsW(HMOD_RESOURCES, LPCWSTR(1)),
            h_icon = user32.LoadIconW(HMOD_RESOURCES, LPCWSTR(1)),
            h_menu = user32.LoadMenuW(HMOD_RESOURCES, LPCWSTR(1)),
        )

        self.webview = WebView2(
            self,
            url = 'https://local/index.html',
            local_webroot = os.path.join(APP_DIR, 'app'),
            webview_settings = WebviewSettings(DEFAULT_CONTEXT_MENUS_ENABLED = False),
            environment_options = env_options,
        )

        self.webview.add_script_to_execute_on_document_created(DROP_INIT_JS)

        ########################################
        #
        ########################################
        def on_web_message_received(emitter, sender, args):
            data = json.loads(args.get_WebMessageAsJson())
            if data == 'files_dropped':
                additional_objects = args.get_AdditionalObjects()
                files = [additional_objects.GetValueAtIndex(i).get_Path() for i in range(additional_objects.get_Count())]
                self.load_file(files[0])

        self.webview.connect(EVENT.WEB_MESSAGE_RECEIVED, on_web_message_received)

        ########################################
        #
        ########################################
        def on_WM_COMMAND(hwnd, wparam, lparam):
            idm = LOWORD(wparam)
            if idm == IDM_OPEN:
                self.open_file()

            elif idm == IDM_PRINT:
                self.webview.show_print_ui()

            elif idm == IDM_EXIT:
                self.close()

            elif idm == IDM_FULLSCREEN:
                self.toggle_fullscreen()

            elif idm == IDM_ESCAPE_FULLSCREEN:
                self.escape_fullscreen()

            elif idm == IDM_ABOUT:
                self.about()

            elif idm == IDM_CHECK_UPDATE:
                self.check_update()

            elif idm == IDM_DEV_TOOLS:
                self.webview.open_dev_tools_window()

        self.register_message_callback(WM_COMMAND, on_WM_COMMAND)

        if reg_should_use_dark_mode():
            self.apply_theme(True)

        if len(sys.argv) > 1:
            self.webview.connect(EVENT.DOM_CONTENT_LOADED, lambda *args: self.load_file(sys.argv[1]))

        self.show()

    ########################################
    #
    ########################################
    def toggle_fullscreen(self):
        self._fullscreen = not self._fullscreen
        style = user32.GetWindowLongA(self.hwnd, GWL_STYLE)
        if self._fullscreen:
            user32.SetMenu(self.hwnd, None)
            style &= ~(WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
        else:
            style |= (WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
            user32.SetMenu(self.hwnd, self.h_menu)

        user32.SetWindowLongA(self.hwnd, GWL_STYLE, style)
        user32.ShowWindow(self.hwnd, SW_SHOWMAXIMIZED if self._fullscreen else SW_NORMAL)

    ########################################
    #
    ########################################
    def open_file(self):
        filename = show_open_file_dialog(
            self.hwnd,
            title = 'Open File',
            filter_string = 'Lottie Files (*.lottie *.lottie_json *.json)\0*.lottie;*.lottie_json;*.json\0SVG Files (*.svg)\0*.svg\0\0'
        )
        if filename:
            self.load_file(filename)

    ########################################
    #
    ########################################
    def about(self):
        show_message_box(
            self.hwnd,
            (
                f'{APP_NAME} v{APP_VERSION}\n\n'
                'A simple and small Windows desktop viewer for Lottie animation files (JSON and dotLottie) as well as SVG files.\n\n'
            ),
            'About',
            is_dark = self.is_dark
        )

    ########################################
    #
    ########################################
    def check_update(self):
        command = f'"{os.path.join(APP_DIR, "update.ps1")}" "{APP_NAME}" {APP_VERSION} "https://github.com/59de44955ebd/{APP_NAME}"'
        if os.path.isfile(os.path.join(os.path.dirname(sys.executable), 'uninstall.exe')):
            command += f' "{APP_NAME}-x64-setup.exe"'
        sei = SHELLEXECUTEINFOW()
        sei.lpFile = 'powershell.exe'
        sei.lpParameters = command
        shell32.ShellExecuteExW(byref(sei))

    ########################################
    #
    ########################################
    def load_file(self, filename):
        _, ext = os.path.splitext(filename.lower())
        if ext == '.json' or ext == '.lottie_json':
            self.load_json(filename)
        elif ext == '.lottie':
            self.load_lottie(filename)
        elif ext == '.svg':
            self.load_svg(filename)
        else:
            return
        self.set_window_text(f'{filename} - {APP_NAME}')

    ########################################
    #
    ########################################
    def load_json(self, filename):
        with open(filename, 'r') as f:
            json_data = f.read()
        self.webview.execute_js(f"loadJSON({json_data});")

    ########################################
    #
    ########################################
    def load_lottie(self, filename):
        basename = os.path.basename(filename)
        target_dir = os.path.join(TMP_DIR, basename)
        with zipfile.ZipFile(filename, 'r') as zip_ref:
            zip_ref.extractall(target_dir)
        manifest = os.path.join(target_dir, 'manifest.json')
        if not os.path.isfile(manifest):
            return
        with open(manifest, 'r') as f:
            infos = json.loads(f.read())
        json_file = os.path.join(target_dir, 'animations', infos['animations'][0]['id'] + '.json')
        with open(json_file, 'r') as f:
            json_data = f.read()
        self.webview.execute_js(f"loadJSON({json_data});")

    ########################################
    #
    ########################################
    def load_svg(self, filename):
        with open(filename, 'rb') as f:
            base64_bytes = base64.b64encode(f.read())
        data_uri = 'data:image/svg+xml;base64,' + base64_bytes.decode("ascii")
        self.webview.execute_js(f"loadSVG('{data_uri}');")


if __name__ == '__main__':
    sys.excepthook = traceback.print_exception
    Main().run()
