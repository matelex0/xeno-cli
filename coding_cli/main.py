import os
import sys
import threading
import re
import difflib
import subprocess
import json
import time
from prompt_toolkit.application import Application
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout.containers import HSplit, Window, VSplit
from prompt_toolkit.layout.controls import FormattedTextControl, BufferControl
from prompt_toolkit.layout.layout import Layout
from prompt_toolkit.widgets import TextArea
from prompt_toolkit.styles import Style
from prompt_toolkit.buffer import Buffer
from prompt_toolkit.document import Document
from prompt_toolkit.lexers import PygmentsLexer
from pygments.lexers import MarkdownLexer
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.auto_suggest import AutoSuggestFromHistory
from prompt_toolkit.history import FileHistory

try:
    from coding_cli.ai_handler import AIHandler
    from coding_cli.editor import NanoEditor
except ImportError:
    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from coding_cli.ai_handler import AIHandler
    from coding_cli.editor import NanoEditor

ai_handler = None
try:
    ai_handler = AIHandler()
except:
    pass

class XenoShell:
    def __init__(self):
        self.autosave = True
        self.system_log_enabled = False
        if ai_handler and isinstance(ai_handler.config, dict):
            self.autosave = bool(ai_handler.config.get("autosave", True))
            self.system_log_enabled = bool(ai_handler.config.get("system_logs", False))
        self.last_code_blocks = []
        self.last_prompt = None
        self.last_model = ai_handler.model if ai_handler else "N/A"
        self.header_text = [
            " ",
            "  ██╗  ██╗ ███████╗ ███╗   ██╗  ██████╗ ",
            "  ╚██╗██╔╝ ██╔════╝ ████╗  ██║ ██╔═══██╗",
            "   ╚███╔╝  █████╗   ██╔██╗ ██║ ██║   ██║",
            "   ██╔██╗  ██╔══╝   ██║╚██╗██║ ██║   ██║",
            "  ██╔╝ ██╗ ███████╗ ██║ ╚████║ ╚██████╔╝",
            "  ╚═╝  ╚═╝ ╚══════╝ ╚═╝  ╚═══╝  ╚═════╝ ",
            " "
        ]

        self.header_control = FormattedTextControl(text=self.get_header_text)
        self.header_window = Window(content=self.header_control, height=len(self.header_text), style="class:header")

        self.status_control = FormattedTextControl(text=self.get_status_text)
        self.status_window = Window(content=self.status_control, height=1, style="class:status")

        self.output_field = TextArea(
            style="class:output",
            scrollbar=True,
            wrap_lines=True,
            read_only=True,
            lexer=PygmentsLexer(MarkdownLexer)
        )

        self.commands = [
            "/help", "/edit", "/open", "/new", "/clear", "/exit", "/quit", "/model",
            "/behavior", "/autosave", "/save", "/save-last", "/ls", "/cat", "/install",
            "/update", "/retry", "/history", "/status", "/settings"
        ]
        self.command_completer = WordCompleter(self.commands, ignore_case=True)

        home = os.path.expanduser("~")
        history_dir = os.path.join(home, "AppData", "Local", "Xeno")
        os.makedirs(history_dir, exist_ok=True)
        history_path = os.path.join(history_dir, "xeno.history")

        self.input_buffer = Buffer(
            multiline=False,
            completer=self.command_completer,
            auto_suggest=AutoSuggestFromHistory(),
            history=FileHistory(history_path),
            complete_while_typing=False,
            on_text_changed=self.on_input_change
        )
        self.input_control = BufferControl(buffer=self.input_buffer)
        self.input_window = Window(content=self.input_control, height=1, style="class:input")

        self.prompt_window = Window(content=FormattedTextControl(" you > "), width=7, style="class:prompt")

        self.behavior_control = FormattedTextControl(text=self.get_behavior_text)
        self.behavior_window = Window(content=self.behavior_control, height=1, style="class:behavior")

        self.toast_text = ""
        self.toast_timer = None
        self.menu_active = False
        self.menu_items = []
        self.menu_index = 0
        self.menu_title = ""
        self.menu_on_select = None

        self.suggest_control = FormattedTextControl(text=self.get_suggest_text)
        self.suggest_window = Window(content=self.suggest_control, height=6, style="class:hint")

        self.file_browser_active = False
        self.file_entries = []
        self.file_index = 0
        self.file_control = FormattedTextControl(text=self.get_file_browser_text)
        self.file_window = Window(content=self.file_control, height=8, style="class:filebox")

        self.root_container = HSplit([
            self.header_window,
            self.status_window,
            self.file_window,
            self.output_field,
            self.behavior_window,
            self.suggest_window,
            Window(height=1, char="─", style="class:separator"),
            VSplit([self.prompt_window, self.input_window])
        ])

        self.kb = KeyBindings()
        self.kb.add("c-c")(self.exit_app)
        self.kb.add("c-d")(self.exit_app)
        self.kb.add("enter")(self.handle_enter)
        self.kb.add("tab")(self.handle_tab)
        self.kb.add("c-b")(self.cycle_behavior)
        self.kb.add("up")(self.handle_up)
        self.kb.add("down")(self.handle_down)
        self.kb.add("escape", "up")(self.file_cursor_up)
        self.kb.add("escape", "down")(self.file_cursor_down)
        self.kb.add("escape", "right")(self.file_open)
        self.kb.add("escape", "left")(self.file_parent)
        self.kb.add("escape", "enter")(self.file_open)
        self.kb.add("pageup")(self.scroll_output_up)
        self.kb.add("pagedown")(self.scroll_output_down)

        self.style = Style.from_dict({
            "header": "#a78bfa bg:#0b0d10",
            "status": "#9ca3af bg:#0b0d10",
            "filebox": "#cbd5f5 bg:#0b0d10",
            "output": "#e5e7eb bg:#0b0d10",
            "input": "#ffffff bg:#111827",
            "prompt": "#a78bfa bg:#111827",
            "behavior": "#cbd5f5 bg:#0b0d10",
            "hint": "#94a3b8 bg:#0b0d10",
            "separator": "#1f2937 bg:#0b0d10",
        })

        self.app = Application(
            layout=Layout(self.root_container, focused_element=self.input_window),
            key_bindings=self.kb,
            style=self.style,
            full_screen=True,
            mouse_support=True
        )

        self.log_system("XENO ready. Type a prompt or /help.")
        if not ai_handler:
            self.log_system("AI module failed to load.")
        elif ai_handler.provider == "gemini" and not os.environ.get("GEMINI_API_KEY"):
            self.log_system("WARNING: GEMINI_API_KEY is missing/empty in config!")
            self.log_system("Use: /settings set-gemini <YOUR_KEY>")

    def get_header_text(self):
        return "\n".join(self.header_text)

    def get_status_text(self):
        model = ai_handler.model if ai_handler else "N/A"
        provider = ai_handler.provider if ai_handler else "N/A"
        behavior = ai_handler.behavior if ai_handler else "N/A"
        autosave = "ON" if self.autosave else "OFF"
        cwd = os.path.basename(os.getcwd())
        return f" Provider: {provider} | Model: {model} | Behavior: {behavior} | Autosave: {autosave} | CWD: {cwd} "

    def get_behavior_text(self):
        if not ai_handler:
            return " Behavior: N/A "
        behaviors = ai_handler.list_behaviors()
        parts = []
        for name in behaviors:
            if name == ai_handler.behavior:
                parts.append(f"[{name.upper()}]")
            else:
                parts.append(name)
        return " Behavior: " + " | ".join(parts) + "  (Ctrl+B)"

    def get_suggest_text(self):
        if self.menu_active:
            lines = [f" {self.menu_title} "]
            if self.menu_items:
                window_size = 5
                start = max(0, min(self.menu_index - 2, max(0, len(self.menu_items) - window_size)))
                end = min(len(self.menu_items), start + window_size)
                if start > 0:
                    lines.append("  ...")
                for i in range(start, end):
                    item = self.menu_items[i]
                    prefix = "▸ " if i == self.menu_index else "  "
                    lines.append(prefix + item)
                if end < len(self.menu_items):
                    lines.append("  ...")
            return "\n".join(lines)
        if self.toast_text:
            return self.toast_text
        text = self.input_buffer.text.strip()
        if text.startswith("/"):
            matches = [c for c in self.commands if c.startswith(text)]
            if not matches:
                matches = difflib.get_close_matches(text, self.commands, n=5, cutoff=0.4)
            if matches:
                return " Suggestions: " + "  ".join(matches)
            return " Suggestions: /help /model /edit /save /autosave"
        return ""

    def get_file_browser_text(self):
        if not self.file_browser_active:
            return ""
        lines = [" Files & Folders (Alt+Up/Down, Alt+Right to open, Alt+Left to go back) "]
        if not self.file_entries:
            return "\n".join(lines + ["  (empty)"])
        window_size = 6
        start = max(0, min(self.file_index - 2, max(0, len(self.file_entries) - window_size)))
        end = min(len(self.file_entries), start + window_size)
        if start > 0:
            lines.append("  ...")
        for i in range(start, end):
            name, is_dir = self.file_entries[i]
            prefix = "▸ " if i == self.file_index else "  "
            label = f"{name}/" if is_dir else name
            lines.append(prefix + label)
        if end < len(self.file_entries):
            lines.append("  ...")
        return "\n".join(lines)

    def exit_app(self, event):
        event.app.exit()

    def log_message(self, text, end="\n"):
        self.output_field.read_only = False
        new_text = self.output_field.text + text + end
        self.output_field.buffer.document = Document(new_text, cursor_position=len(new_text))
        self.output_field.read_only = True
        self.scroll_output_end()
        self.app.invalidate()

    def log_command(self, text, end="\n", seconds=4):
        message = text + end if end else text
        self.toast_text = message.strip("\n")
        if self.toast_timer:
            self.toast_timer.cancel()
        def clear_toast():
            self.toast_text = ""
            self.app.invalidate()
        self.toast_timer = threading.Timer(seconds, clear_toast)
        self.toast_timer.daemon = True
        self.toast_timer.start()
        self.app.invalidate()

    def log_user(self, text):
        self.log_message(f"\nYOU ▸ {text}")

    def log_xeno(self, text, end="\n"):
        self.log_message(f"\nXENO ▸ {text}", end=end)

    def log_system(self, text):
        t = text.lower()
        if self.system_log_enabled or "error" in t or "failed" in t:
            self.log_command(f"\nSYSTEM ▸ {text}")

    def scroll_output_end(self):
        try:
            self.output_field.buffer.cursor_position = len(self.output_field.buffer.text)
        except Exception:
            pass

    def scroll_output_up(self, event):
        self.scroll_output(-15)

    def scroll_output_down(self, event):
        self.scroll_output(15)

    def scroll_output(self, delta):
        try:
            buff = self.output_field.buffer
            doc = buff.document
            row = doc.cursor_position_row
            new_row = max(0, min(doc.line_count - 1, row + delta))
            buff.cursor_position = doc.translate_row_col_to_index(new_row, 0)
        except Exception:
            pass

    def handle_up(self, event):
        if self.menu_active and self.menu_items:
            self.menu_index = (self.menu_index - 1) % len(self.menu_items)
            self.app.invalidate()
            return
        event.app.current_buffer.history_backward()

    def handle_down(self, event):
        if self.menu_active and self.menu_items:
            self.menu_index = (self.menu_index + 1) % len(self.menu_items)
            self.app.invalidate()
            return
        event.app.current_buffer.history_forward()

    def open_menu(self, title, items, on_select):
        self.menu_active = True
        self.menu_title = title
        self.menu_items = items
        self.menu_index = 0
        self.menu_on_select = on_select
        self.toast_text = ""
        self.app.invalidate()

    def close_menu(self):
        self.menu_active = False
        self.menu_items = []
        self.menu_title = ""
        self.menu_on_select = None
        self.app.invalidate()

    def prompt_input(self, message):
        result = {"value": ""}
        def ask():
            result["value"] = input(message).strip()
        if hasattr(self.app, "run_in_terminal"):
            self.app.run_in_terminal(ask)
        else:
            from prompt_toolkit.application import run_in_terminal
            run_in_terminal(ask)
        return result["value"]

    def load_config(self):
        if ai_handler and hasattr(ai_handler, "config_path"):
            path = ai_handler.config_path
        else:
            repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            path = os.path.join(repo_root, "xeno.config.json")
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f), path
        except Exception:
            return {}, path

    def save_config(self, config, path):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2)
            return True
        except Exception:
            return False

    def settings_api_keys(self):
        config, path = self.load_config()
        keys = config.get("api_keys", {})
        for name in ["openai", "anthropic", "gemini", "mistral", "groq", "together"]:
            value = self.prompt_input(f"{name} key (blank keep): ")
            if value:
                keys[name] = value
        config["api_keys"] = keys
        if self.save_config(config, path):
            if ai_handler:
                ai_handler.config = config
                if hasattr(ai_handler, "_apply_api_keys"):
                    ai_handler._apply_api_keys()
            self.log_command("API keys updated", seconds=4)
        else:
            self.log_system("Failed to save config.")

    def set_gemini_key_direct(self, key):
        config, path = self.load_config()
        keys = config.get("api_keys", {})
        keys["gemini"] = key.strip()
        config["api_keys"] = keys
        config["provider"] = "gemini"
        if self.save_config(config, path):
            if ai_handler:
                ai_handler.config = config
                ai_handler.reload_config()
            self.log_command("Gemini Key updated and enabled", seconds=4)
        else:
            self.log_system("Failed to save config.")

    def on_input_change(self, _):
        if hasattr(self, "app"):
            self.app.invalidate()

    def refresh_file_entries(self):
        entries = []
        try:
            items = os.listdir(".")
            dirs = sorted([d for d in items if os.path.isdir(d)])
            files = sorted([f for f in items if os.path.isfile(f)])
            for d in dirs:
                entries.append((d, True))
            for f in files:
                entries.append((f, False))
        except:
            entries = []
        self.file_entries = entries
        if self.file_index >= len(self.file_entries):
            self.file_index = max(0, len(self.file_entries) - 1)

    def file_cursor_up(self, event):
        if not self.file_browser_active:
            self.file_browser_active = True
            self.refresh_file_entries()
        if self.file_entries:
            self.file_index = (self.file_index - 1) % len(self.file_entries)
        self.app.invalidate()

    def file_cursor_down(self, event):
        if not self.file_browser_active:
            self.file_browser_active = True
            self.refresh_file_entries()
        if self.file_entries:
            self.file_index = (self.file_index + 1) % len(self.file_entries)
        self.app.invalidate()

    def file_open(self, event):
        if not self.file_browser_active:
            return
        if not self.file_entries:
            return
        name, is_dir = self.file_entries[self.file_index]
        if is_dir:
            os.chdir(name)
            self.refresh_file_entries()
            self.app.invalidate()
            return
        self.open_editor(name)
        self.app.invalidate()

    def file_parent(self, event):
        if not self.file_browser_active:
            return
        os.chdir("..")
        self.refresh_file_entries()
        self.app.invalidate()

    def handle_enter(self, event):
        if self.menu_active and self.menu_on_select and self.menu_items:
            selected = self.menu_items[self.menu_index]
            handler = self.menu_on_select
            self.close_menu()
            handler(selected)
            return

        text = self.input_buffer.text.strip()
        if not text and self.file_browser_active and self.file_entries:
            self.file_open(event)
            return

        if not text:
            return

        self.input_buffer.reset()

        if text.startswith("/"):
            self.process_command(text)
        else:
            self.log_user(text)
            if ai_handler:
                self.run_ai_query(text)
            else:
                self.log_system("AI unavailable.")

    def process_command(self, text):
        parts = text.split(" ", 1)
        cmd = parts[0].lower()
        args = parts[1] if len(parts) > 1 else ""

        valid_commands = ["/exit", "/quit", "/clear", "/help", "/ls", "/cat", "/edit", "/open", "/new",
                          "/model", "/behavior", "/autosave", "/save", "/save-last", "/install",
                          "/update", "/retry", "/history", "/status", "/settings"]

        if cmd in ["/exit", "/quit"]:
            self.app.exit()
        elif cmd == "/clear":
            self.output_field.read_only = False
            self.output_field.buffer.document = Document("", cursor_position=0)
            self.output_field.read_only = True
            self.toast_text = ""
            self.close_menu()
        elif cmd == "/help":
            self.log_command("/model /behavior /settings /edit /ls /cat /save /autosave /update /status", seconds=6)
        elif cmd == "/ls":
            try:
                files = os.listdir(".")
                self.log_command("\n".join(files))
            except Exception as e:
                self.log_system(f"Error: {e}")
        elif cmd == "/cat":
            if os.path.exists(args):
                try:
                    with open(args, "r", encoding="utf-8") as f:
                        self.log_command(f.read())
                except Exception as e:
                    self.log_system(f"Error: {e}")
            else:
                self.log_system("File not found.")
        elif cmd in ["/edit", "/open"]:
            if not args:
                self.log_system("Usage: /edit <filename>")
                return
            self.open_editor(args)
        elif cmd == "/new":
            if not args:
                self.log_system("Usage: /new <filename>")
                return
            if not os.path.exists(args):
                with open(args, "w", encoding="utf-8") as f:
                    f.write("")
            self.open_editor(args)
        elif cmd == "/model":
            if not ai_handler:
                self.log_system("AI unavailable.")
                return
            if args:
                ai_handler.set_model(args.strip())
                self.log_system(f"Model set to {args.strip()}")
                self.app.invalidate()
            else:
                def on_select(item):
                    ai_handler.set_model(item)
                    self.log_command(f"Model set to {item}", seconds=4)
                    self.app.invalidate()
                
                models = ai_handler.list_models()
                if models:
                    self.open_menu(f"Select Model ({ai_handler.provider})", models, on_select)
                else:
                    self.log_system(f"No models defined for provider {ai_handler.provider}")
                    self.log_system("Usage: /model <model_name>")

        elif cmd == "/provider":
            if not ai_handler:
                self.log_system("AI unavailable.")
                return
            valid_providers = ["gemini", "openai", "anthropic", "mistral", "groq", "together"]
            if args:
                p = args.strip().lower()
                if p in valid_providers:
                    ai_handler.set_provider(p)
                    self.log_system(f"Provider set to {p}")
                    self.app.invalidate()
                else:
                    self.log_system(f"Invalid provider. Choose: {', '.join(valid_providers)}")
            else:
                def on_select(item):
                    ai_handler.set_provider(item)
                    self.log_command(f"Provider set to {item}", seconds=4)
                    self.app.invalidate()
                self.open_menu("Select Provider", valid_providers, on_select)
        elif cmd == "/behavior":
            if not ai_handler:
                self.log_system("AI unavailable.")
                return
            if args:
                if ai_handler.set_behavior(args):
                    self.log_system(f"Behavior set to {args}")
                    self.app.invalidate()
                else:
                    self.log_system(f"Behavior not found. Available: {', '.join(ai_handler.list_behaviors())}")
            else:
                def on_select(item):
                    ai_handler.set_behavior(item)
                    self.log_command(f"Behavior set to {item}", seconds=4)
                    self.app.invalidate()
                behaviors = sorted(ai_handler.list_behaviors())
                self.open_menu("Select Behavior (Enter)", behaviors, on_select)
        elif cmd == "/autosave":
            if args.lower() == "on":
                self.autosave = True
                self.log_system("Autosave enabled.")
                self.app.invalidate()
            elif args.lower() == "off":
                self.autosave = False
                self.log_system("Autosave disabled.")
                self.app.invalidate()
            else:
                self.log_command("Usage: /autosave on|off")
        elif cmd == "/save":
            self.save_last_code(args)
        elif cmd == "/save-last":
            self.save_last_code("")
        elif cmd == "/history":
            if args.strip().lower() == "clear" and ai_handler:
                ai_handler.clear_history()
                self.log_system("AI history cleared.")
        elif cmd == "/retry":
            if self.last_prompt and ai_handler:
                self.run_ai_query(self.last_prompt)
            else:
                self.log_system("Nothing to retry.")
        elif cmd == "/settings":
            if args.strip().lower() in ["api", "api_keys", "apikeys"]:
                self.settings_api_keys()
            elif args.strip().lower().startswith("set-gemini ") or args.strip().lower().startswith("gemini "):
                parts = args.strip().split(" ", 1)
                self.set_gemini_key_direct(parts[1])
            else:
                def on_select(item):
                    if item == "API Keys":
                        self.settings_api_keys()
                self.open_menu("Settings (Enter)", ["API Keys"], on_select)
        elif cmd == "/install":
            self.install_global()
        elif cmd == "/update":
            self.update_install()
        elif cmd == "/status":
            status = self.get_status_text()
            self.log_command(status)
            if ai_handler and ai_handler.last_error:
                self.log_command(f"Last error: {ai_handler.last_error}")
        else:
            matches = difflib.get_close_matches(cmd, valid_commands, n=1, cutoff=0.6)
            if matches:
                self.log_command(f"Unknown command '{cmd}'. Did you mean '{matches[0]}'?")
            else:
                self.log_command(f"Unknown command '{cmd}'. Type /help.")

    def open_editor(self, filename):
        def run_editor():
            try:
                subprocess.run([sys.executable, "-m", "coding_cli.editor", filename])
            except Exception as e:
                print(f"Editor Error: {e}")
        if hasattr(self.app, "run_in_terminal"):
            self.app.run_in_terminal(run_editor)
        else:
            from prompt_toolkit.application import run_in_terminal
            run_in_terminal(run_editor)
        self.log_system(f"Closed editor for {filename}")

    def run_ai_query(self, prompt):
        self.last_prompt = prompt
        def target():
            try:
                result, used_model = ai_handler.chat(prompt, stream=True)
                if isinstance(result, str):
                    self.log_xeno(result)
                    return

                self.last_model = used_model
                self.log_xeno("", end="")
                full_content = ""
                for chunk in result:
                    if chunk.choices[0].delta.content:
                        content = chunk.choices[0].delta.content
                        full_content += content
                        self.output_field.read_only = False
                        doc = self.output_field.buffer.document
                        new_text = doc.text + content
                        self.output_field.buffer.document = Document(new_text, cursor_position=len(new_text))
                        self.output_field.read_only = True
                        self.scroll_output_end()
                        self.app.invalidate()

                self.log_message("\n")
                ai_handler.append_history("assistant", full_content)
                self.process_code_blocks(full_content)
            except Exception as e:
                self.log_xeno(f"Error: {e}")
        threading.Thread(target=target, daemon=True).start()

    def sanitize_filename(self, name):
        name = name.replace("\\", "/")
        name = name.split("/")[-1]
        name = name.replace("..", "")
        return name.strip()

    def extract_code_blocks(self, content):
        blocks = []
        for match in re.finditer(r"```(.*?)\n([\s\S]*?)```", content):
            header = match.group(1).strip()
            code = match.group(2).rstrip("\n")
            lang = header.split()[0] if header else ""
            filename = None
            m = re.search(r"filename=([^\s]+)", header)
            if m:
                filename = m.group(1)
            elif header and "." in header and " " not in header:
                filename = header
            if filename:
                filename = self.sanitize_filename(filename)
            blocks.append({"filename": filename, "code": code, "lang": lang})
        return blocks

    def process_code_blocks(self, content):
        blocks = self.extract_code_blocks(content)
        self.last_code_blocks = blocks
        if not blocks:
            return
        if self.autosave:
            saved = 0
            for block in blocks:
                filename = block["filename"]
                if not filename:
                    filename = self.guess_filename(block["lang"])
                if filename:
                    if self.save_file(filename, block["code"]):
                        saved += 1
            if saved == 0:
                self.log_system("No filename detected in code blocks.")
        else:
            self.log_system("Autosave is OFF. Use /save <file>.")

    def guess_filename(self, lang):
        lang = (lang or "").lower()
        mapping = {
            "html": "index.html",
            "css": "styles.css",
            "javascript": "app.js",
            "js": "app.js",
            "typescript": "app.ts",
            "ts": "app.ts",
            "python": "main.py",
            "py": "main.py",
            "markdown": "README.md",
            "md": "README.md"
        }
        name = mapping.get(lang, "")
        return self.unique_filename(name) if name else ""

    def unique_filename(self, name):
        if not name:
            return ""
        base, ext = os.path.splitext(name)
        candidate = name
        idx = 1
        while os.path.exists(candidate):
            candidate = f"{base}_{idx}{ext}"
            idx += 1
        return candidate

    def save_file(self, filename, content):
        try:
            filename = self.sanitize_filename(filename)
            if not filename:
                return False
            with open(filename, "w", encoding="utf-8") as f:
                f.write(content)
            self.log_system(f"Auto-saved {filename}")
            return True
        except Exception as e:
            self.log_system(f"Failed to save {filename}: {e}")
            return False

    def save_last_code(self, filename):
        if not self.last_code_blocks:
            self.log_system("No code blocks to save.")
            return
        if filename:
            for block in self.last_code_blocks:
                if block["filename"] == filename:
                    self.save_file(filename, block["code"])
                    return
            self.save_file(filename, self.last_code_blocks[0]["code"])
            return
        for block in self.last_code_blocks:
            if block["filename"]:
                self.save_file(block["filename"], block["code"])
                return
        self.log_system("No filename found. Use /save <filename>.")

    def write_launcher(self, target_dir):
        os.makedirs(target_dir, exist_ok=True)
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        launcher_path = os.path.join(target_dir, "xeno.bat")
        content = f"@echo off\nsetlocal\nset \"PYTHONPATH={repo_root};%PYTHONPATH%\"\npython -m coding_cli.main %*\nendlocal\n"
        with open(launcher_path, "w", encoding="utf-8") as f:
            f.write(content)
        return launcher_path

    def install_global(self):
        home = os.path.expanduser("~")
        bin_dir = os.path.join(home, "AppData", "Local", "Xeno", "bin")
        launcher_path = self.write_launcher(bin_dir)
        current_path = os.environ.get("PATH", "")
        if bin_dir.lower() not in current_path.lower():
            new_path = current_path + ";" + bin_dir
            subprocess.run(f'setx PATH "{new_path}"', shell=True)
        self.log_system(f"Installed global command at {launcher_path}")
        self.log_system("Restart your terminal to use 'xeno' command.")
        if bin_dir.lower() not in current_path.lower():
            self.log_system(f"If it still doesn't work, add this to PATH: {bin_dir}")

    def update_install(self):
        repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        req_path = os.path.join(repo_root, "coding_cli", "requirements.txt")
        self.write_launcher(repo_root)
        home = os.path.expanduser("~")
        bin_dir = os.path.join(home, "AppData", "Local", "Xeno", "bin")
        self.write_launcher(bin_dir)
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "-r", req_path], check=False)
            self.log_system("Dependencies updated.")
        except Exception as e:
            self.log_system(f"Update failed: {e}")

    def handle_tab(self, event):
        event.app.current_buffer.complete_next()

    def cycle_behavior(self, event):
        if not ai_handler:
            return
        behaviors = ai_handler.list_behaviors()
        if not behaviors:
            return
        current = ai_handler.behavior
        if current in behaviors:
            idx = behaviors.index(current)
            next_behavior = behaviors[(idx + 1) % len(behaviors)]
        else:
            next_behavior = behaviors[0]
        ai_handler.set_behavior(next_behavior)
        self.log_system(f"Behavior set to {next_behavior}")
        self.app.invalidate()

    def run(self):
        self.app.run()

def handle_args():
    if "--install" in sys.argv:
        shell = XenoShell()
        shell.install_global()
        return True
    if "--update" in sys.argv:
        shell = XenoShell()
        shell.update_install()
        return True
    return False

if __name__ == "__main__":
    if not handle_args():
        shell = XenoShell()
        shell.run()
