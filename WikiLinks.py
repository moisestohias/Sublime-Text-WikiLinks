import sublime
import sublime_plugin
import os
import re

"""
"""

class WikiLinkListener(sublime_plugin.EventListener):
    WIKI_LINK_PATTERN = r'\[\[(.*?)\]\]'
    def __init__(self): print("WikiLinks plugin loaded successfully")
    def _startup_message(self): print("WikiLinks plugin is running")

    def on_hover(self, view, point, hover_zone):
        if hover_zone != sublime.HOVER_TEXT: return

        link_region = self._get_link_at_cursor(view, point)
        if not link_region: return

        file_name = self._extract_file_name(view, link_region)
        self._show_link_popup(view, point, file_name)

    def on_text_command(self, view, command_name, args):

        # Check if args is not None first, because it can be.
        ctrl_pressed = args and args.get('additive') == True

        if command_name == 'drag_select' and ctrl_pressed:
            if len(view.sel()) > 0:
                point = view.sel()[0].begin()
                link_region = self._get_link_at_cursor(view, point)
                if link_region:
                    file_name = self._extract_file_name(view, link_region)
                    print("WikiLinks: CTRL+Click detected on link '{}'".format(file_name))
                    self._navigate_to_file(view, file_name)
                    return ('wiki_link_navigate', {'file_name': file_name})
        return None
    
    def _get_link_at_cursor(self, view, point):
        for region in view.find_all(self.WIKI_LINK_PATTERN):
            if region.contains(point):
                return region
        return None
    
    def _extract_file_name(self, view, region):
        text = view.substr(region)
        match = re.match(self.WIKI_LINK_PATTERN, text)
        if match:
            return match.group(1)
        return text[2:-2]
    
    def _show_link_popup(self, view, point, file_name):
        file_path = self._find_file_in_workspace(view, file_name)
        
        if file_path and os.path.isfile(file_path):
            # Get file preview content
            preview_content = self._get_file_preview(file_path)
            content = """
                <div style="margin: 10px;">
                    <h4 style="margin: 0 0 10px 0;">{}</h4>
                    <div style="padding: 10px; border-radius: 3px; max-height: 200px; overflow-y: auto; font-family: monospace; white-space: pre-wrap; font-size: 0.9em;">
                        {}
                    </div>
                    <div style="margin-top: 10px; font-size: 0.9em;">CTRL+click to open file</div>
                </div>
            """.format(os.path.basename(file_path), preview_content)
        else:
            content = """
                <div style="margin: 10px;">
                    <h4 style="margin: 0 0 10px 0;">{}</h4>
                    <div style="color: #999; font-style: italic;">File not found</div>
                    <div style="margin-top: 10px; font-size: 0.9em;">CTRL+click to create</div>
                </div>
            """.format(file_name)
        
        view.show_popup(
            content, 
            location=point,
            max_width=600,
            max_height=300,
            on_navigate=lambda href: self._navigate_to_file(view, file_name)
        )
    
    def _get_file_preview(self, file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                # Read first few lines (max 15)
                lines = []
                for i, line in enumerate(file):
                    if i >= 15:
                        lines.append("...")
                        break
                    lines.append(self._escape_html(line.rstrip()))
                
                return "<br>".join(lines) if lines else "<em>Empty file</em>"
        except Exception as e:
            return "<em>Error reading file: {}</em>".format(str(e))
    
    def _escape_html(self, text):
        return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    
    def _find_file_in_workspace(self, view, file_name):
        window = view.window()
        if not window:
            return None
        
        folders = window.folders()
        if not folders:
            current_file = view.file_name()
            if current_file:
                folders = [os.path.dirname(current_file)]
            else:
                return None
        
        if '.' not in file_name:
            extensions = ['.txt', '.md', '', '.py', '.html', '.css', '.js']
        else:
            extensions = ['']
        
        for folder in folders:
            for ext in extensions:
                path = os.path.join(folder, file_name + ext)
                if os.path.isfile(path):
                    return path
                
                for root, _, files in os.walk(folder):
                    for file in files:
                        if file == file_name + ext:
                            return os.path.join(root, file)
        
        return None
    
    def _navigate_to_file(self, view, file_name):
        window = view.window()
        if not window:
            return
        
        file_path = self._find_file_in_workspace(view, file_name)
        
        if file_path and os.path.isfile(file_path):
            window.open_file(file_path)
        else:
            if '.' not in file_name:
                file_name += '.md'
            
            folders = window.folders()
            if folders:
                new_file_path = os.path.join(folders[0], file_name)
            else:
                current_file = view.file_name()
                if current_file:
                    new_file_path = os.path.join(os.path.dirname(current_file), file_name)
                else:
                    sublime.error_message("Cannot create file '{}': No workspace folder".format(file_name))
                    return
            
            with open(new_file_path, 'w', encoding='utf-8') as f:
                f.write('')

            window.open_file(new_file_path)

class WikiLinkNavigateAtCursorCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        point = self.view.sel()[0].begin()
        listener = WikiLinkListener()
        link_region = listener._get_link_at_cursor(self.view, point)
        if link_region:
            file_name = listener._extract_file_name(self.view, link_region)
            listener._navigate_to_file(self.view, file_name)