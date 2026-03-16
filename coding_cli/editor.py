from prompt_toolkit.application import Application, run_in_terminal
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout.containers import HSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.layout import Layout
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import TextArea, SearchToolbar
from prompt_toolkit.lexers import PygmentsLexer
from pygments.lexers import PythonLexer, HtmlLexer, JavascriptLexer, TextLexer
from pygments.util import ClassNotFound
from pygments.lexers import get_lexer_for_filename
import os

class NanoEditor:
    def __init__(self, filename=None):
        self.filename = filename
        self.text = ""
        self.modified = False
        
        if filename and os.path.exists(filename):
            try:
                with open(filename, 'r', encoding='utf-8') as f:
                    self.text = f.read()
            except Exception as e:
                print(f"Error reading file: {e}")

        self.lexer = self._get_lexer(filename)
        self.search_field = SearchToolbar()
        
        self.text_area = TextArea(
            text=self.text,
            lexer=self.lexer,
            scrollbar=True,
            line_numbers=True,
            search_field=self.search_field,
        )
        try:
            self.text_area.buffer.on_text_changed += self._on_text_changed
        except Exception:
            pass

        self.bindings = KeyBindings()
        self._setup_bindings()

        self.status_bar_field = FormattedTextControl(self._get_status_bar_text)
        self.status_bar_window = Window(content=self.status_bar_field, height=1, style="class:status-bar")

        self.layout = Layout(
            HSplit([
                Window(height=1, content=FormattedTextControl(self._get_title_bar_text), style="class:title-bar"),
                self.text_area,
                self.search_field,
                self.status_bar_window,
            ])
        )

        self.style = Style.from_dict({
            "status-bar": "bg:#000000 #ffffff",
            "title-bar": "bg:#000000 #ffffff bold",
        })

        self.application = Application(
            layout=self.layout,
            key_bindings=self.bindings,
            style=self.style,
            full_screen=True,
            mouse_support=True,
        )

    def _get_lexer(self, filename):
        if not filename:
            return PygmentsLexer(PythonLexer)
        try:
            return PygmentsLexer(get_lexer_for_filename(filename).__class__)
        except ClassNotFound:
            return PygmentsLexer(TextLexer)

    def _get_status_bar_text(self):
        name = self.filename if self.filename else "[New File]"
        flag = "*" if self.modified else ""
        return [("class:status-bar", f" {name}{flag} | Ctrl+S: Save | Ctrl+O: Save As | Ctrl+X: Exit ")]

    def _get_title_bar_text(self):
        fname = self.filename if self.filename else "[New File]"
        flag = "*" if self.modified else ""
        return f" XENO Editor: {fname}{flag} "

    def _setup_bindings(self):
        @self.bindings.add("c-x")
        def _(event):
            event.app.exit()

        @self.bindings.add("c-s")
        def _(event):
            self.save_file()

        @self.bindings.add("c-o")
        def _(event):
            self.save_as()

    def _on_text_changed(self, _=None):
        self.modified = True
        self.application.invalidate()

    def save_file(self):
        if not self.filename:
            self.save_as()
            return
        try:
            with open(self.filename, 'w', encoding='utf-8') as f:
                f.write(self.text_area.text)
            self.modified = False
            self.application.invalidate()
        except Exception:
            pass

    def save_as(self):
        result = {"name": ""}
        def ask_name():
            result["name"] = input("Save as: ").strip()
        if hasattr(self.application, "run_in_terminal"):
            self.application.run_in_terminal(ask_name)
        else:
            run_in_terminal(ask_name)
        new_name = result["name"]
        if not new_name:
            return
        self.filename = new_name
        self.lexer = self._get_lexer(self.filename)
        self.text_area.lexer = self.lexer
        self.save_file()

    def run(self):
        self.application.run()

if __name__ == "__main__":
    import sys
    fname = sys.argv[1] if len(sys.argv) > 1 else None
    editor = NanoEditor(fname)
    editor.run()
