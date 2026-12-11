import sublime
import sublime_plugin
import os
import re

class WikiLinkListener(sublime_plugin.EventListener):
    WIKI_LINK_PATTERN = r'\[\[(.*?)\]\]'
    
    def __init__(self): print("WikiLinks plugin loaded successfully")
    def _startup_message(self): print("WikiLinks plugin is running")

    def on_hover(self, view, point, hover_zone):
        if hover_zone != sublime.HOVER_TEXT: return

        link_region = self._get_link_at_cursor(view, point)
        if not link_region: return

        file_name, fragment = self._extract_file_name(view, link_region)
        self._show_link_popup(view, point, file_name, fragment)

    def on_text_command(self, view, command_name, args):

        # Check if args is not None first, because it can be.
        ctrl_pressed = args and args.get('additive') == True

        if command_name == 'drag_select' and ctrl_pressed:
            if len(view.sel()) > 0:
                point = view.sel()[0].begin()
                link_region = self._get_link_at_cursor(view, point)
                if link_region:
                    file_name, fragment = self._extract_file_name(view, link_region)
                    print("WikiLinks: CTRL+Click detected on link '{}'".format(file_name))
                    self._navigate_to_file(view, file_name, fragment)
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
            link_content = match.group(1)
            # Ignore optional display text / alias (e.g., [[file|Display Text]] or [[file\|Display Text]])
            link_content = re.split(r'\\?\|', link_content, maxsplit=1)[0].strip()
            # Check for fragment identifier (e.g., [[file#section]])
            if '#' in link_content:
                parts = link_content.split('#', 1)
                return parts[0].strip(), parts[1].strip() or None
            return link_content, None
        return text[2:-2], None
    
    def _show_link_popup(self, view, point, file_name, fragment=None):
        if file_name:
            file_path = self._find_file_in_workspace(view, file_name)
            file_exists = bool(file_path and os.path.isfile(file_path))
            display_base = os.path.basename(file_path) if file_exists else file_name
        else:
            # Internal link ([[#Section]]): target the current document
            file_path = view.file_name()
            file_exists = bool(file_path and os.path.isfile(file_path))
            display_base = os.path.basename(file_path) if file_exists else "current file"

        display_name = "{}#{}".format(display_base, fragment) if fragment else display_base

        if file_exists:
            preview_content = self._get_file_preview(file_path, fragment)
            footer = "CTRL+click to open file"
        elif not file_name:
            # Unsaved/untitled buffer: preview it directly
            preview_content = self._get_content_preview(
                view.substr(sublime.Region(0, view.size())), fragment)
            footer = "CTRL+click to navigate"
        else:
            preview_content = '<div style="color: #999; font-style: italic;">File not found</div>'
            footer = "CTRL+click to create"

        content = """
            <div style="margin: 10px;">
                <h4 style="margin: 0 0 10px 0;">{}</h4>
                <div style="padding: 10px; border-radius: 3px; max-height: 200px; overflow-y: auto; font-family: monospace; white-space: pre-wrap; font-size: 0.9em;">
                    {}
                </div>
                <div style="margin-top: 10px; font-size: 0.9em;">{}</div>
            </div>
        """.format(display_name, preview_content, footer)

        view.show_popup(
            content,
            location=point,
            max_width=600,
            max_height=300,
            on_navigate=lambda href: self._navigate_to_file(view, file_name, fragment)
        )
    
    def _get_file_preview(self, file_path, fragment=None):
        try:
            with open(file_path, 'r', encoding='utf-8') as file:
                return self._get_content_preview(file.read(), fragment)
        except Exception as e:
            return "<em>Error reading file: {}</em>".format(str(e))

    def _get_content_preview(self, content, fragment=None):
        # If fragment is specified, try to find the section
        if fragment:
            section_content = self._extract_section(content, fragment)
            if section_content:
                lines = []
                for i, line in enumerate(section_content.split('\n')[:15]):
                    if i >= 15:
                        lines.append("...")
                        break
                    lines.append(self._escape_html(line))
                return "<br>".join(lines) if lines else "<em>Empty section</em>"

        # Default: read first few lines (max 15)
        lines = []
        for i, line in enumerate(content.split('\n')):
            if i >= 15:
                lines.append("...")
                break
            lines.append(self._escape_html(line))

        return "<br>".join(lines) if lines else "<em>Empty file</em>"
    
    def _extract_section(self, content, fragment):
        """Extract section content based on fragment identifier."""
        # Try to find markdown-style headers (## Section, # Section, etc.)
        # Also supports plain text matching
        
        # Build pattern to match the fragment as a header
        # Matches: # Fragment, ## Fragment, ### Fragment, etc.
        header_pattern = re.compile(r'^#{1,6}\s+' + re.escape(fragment) + r'\s*$', re.MULTILINE | re.IGNORECASE)
        
        # Also try to match fragment as plain text
        text_pattern = re.compile(r'^' + re.escape(fragment) + r'\s*$', re.MULTILINE | re.IGNORECASE)
        
        # Try matching with hyphens/underscores converted to spaces
        normalized = fragment.replace('-', ' ').replace('_', ' ')
        normalized_header_pattern = re.compile(r'^#{1,6}\s+' + re.escape(normalized) + r'\s*$', re.MULTILINE | re.IGNORECASE)
        
        # Find header match
        match = header_pattern.search(content) or text_pattern.search(content) or normalized_header_pattern.search(content)
        
        if not match:
            return None
        
        # Found the section header, extract content until next header of same or higher level
        start_pos = match.end()
        remaining = content[start_pos:]
        
        # Determine header level of the match
        matched_text = match.group(0)
        header_level = matched_text.count('#') if matched_text.startswith('#') else 1
        
        # Find next header of same or higher level
        next_header_pattern = re.compile(r'^#{1,' + str(header_level) + r'}\s+', re.MULTILINE)
        next_match = next_header_pattern.search(remaining)
        
        if next_match:
            return remaining[:next_match.start()].strip()
        else:
            return remaining.strip()
    
    def _escape_html(self, text):
        return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    
    def _find_file_in_workspace(self, view, file_name):
        """Find file in workspace, supporting relative paths and extensions."""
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

        # Check if file_name has an extension
        has_extension = '.' in os.path.basename(file_name)

        # Determine extensions to try
        if has_extension:
            extensions = ['']
        else:
            extensions = ['.txt', '.md', '', '.py', '.html', '.css', '.js']

        is_path_like = '/' in file_name or '\\' in file_name

        # 1. Try relative to current file's directory first
        current_file = view.file_name()
        if current_file:
            current_dir = os.path.dirname(current_file)
            for ext in extensions:
                path = os.path.join(current_dir, file_name + ext)
                if os.path.isfile(path):
                    print("WikiLinks: Found (1-relative): {}".format(path))
                    return path

        # 2. Try direct join in workspace folders
        for folder in folders:
            for ext in extensions:
                path = os.path.join(folder, file_name + ext)
                if os.path.isfile(path):
                    print("WikiLinks: Found (2-direct): {}".format(path))
                    return path

        # 3. For path-like links, walk each workspace folder ONCE,
        #    then check every file against all candidate suffix targets
        if is_path_like:
            target = file_name.replace('\\', '/').lstrip('/')
            for folder in folders:
                # Pre-compute candidates: target + each ext
                candidates = set()
                for ext in extensions:
                    candidates.add(target + ext)

                for root, _, files in os.walk(folder):
                    for f in files:
                        full = os.path.join(root, f)
                        rel = os.path.relpath(full, folder).replace('\\', '/')
                        # Exact match
                        if rel in candidates:
                            print("WikiLinks: Found (3-exact): {}".format(full))
                            return full
                        # Suffix match: e.g. "MyMe/Languages/English/main/Adjectives.md" ends with "English/main/Adjectives.md"
                        for candidate in candidates:
                            if rel.endswith('/' + candidate) or rel == candidate:
                                print("WikiLinks: Found (3-suffix): {}".format(full))
                                return full

        # 4. For bare filenames (no path), do a full recursive search
        if not is_path_like:
            for folder in folders:
                for ext in extensions:
                    for root, _, files in os.walk(folder):
                        for f in files:
                            if f == file_name + ext:
                                return os.path.join(root, f)

        print("WikiLinks: NOT FOUND. file_name='{}' is_path={} folders={} current={}".format(
            file_name, is_path_like, folders, current_file))
        return None
    
    def _navigate_to_file(self, view, file_name, fragment=None):
        # Internal link ([[#Section]]): navigate within the current document
        if not file_name:
            if fragment:
                self._navigate_to_fragment(view, fragment)
            return

        window = view.window()
        if not window:
            return

        file_path = self._find_file_in_workspace(view, file_name)

        if file_path and os.path.isfile(file_path):
            # Open the file
            opened_view = window.open_file(file_path)
            
            # If there's a fragment, try to navigate to it
            if fragment and opened_view:
                # Schedule the search to run after the file is loaded
                sublime.set_timeout(lambda: self._navigate_to_fragment(opened_view, fragment), 100)
        else:
            # File doesn't exist, create it
            # Check if file_name already has an extension
            if '.' in os.path.basename(file_name):
                new_file_path = self._get_create_path(view, file_name)
            else:
                new_file_path = self._get_create_path(view, file_name + '.md')

            with open(new_file_path, 'w', encoding='utf-8') as f:
                f.write('')

            opened_view = window.open_file(new_file_path)
            
            # If there's a fragment, add a header for it
            if fragment:
                sublime.set_timeout(lambda: self._create_fragment_header(opened_view, fragment), 200)
    
    def _get_create_path(self, view, file_name):
        """Get the path to create a new file."""
        window = view.window()
        folders = window.folders() if window else []

        # If file_name contains a path, resolve it
        if '/' in file_name or '\\' in file_name:
            # Relative path from current file's directory
            current_file = view.file_name()
            if current_file:
                current_dir = os.path.dirname(current_file)
                result = os.path.join(current_dir, file_name)
            elif folders:
                result = os.path.join(folders[0], file_name)
            else:
                sublime.error_message("Cannot create file '{}': No workspace folder".format(file_name))
                return None
        else:
            # No path info, use first workspace folder or current file's directory
            if folders:
                result = os.path.join(folders[0], file_name)
            else:
                current_file = view.file_name()
                if current_file:
                    result = os.path.join(os.path.dirname(current_file), file_name)
                else:
                    sublime.error_message("Cannot create file '{}': No workspace folder".format(file_name))
                    return None

        # Ensure parent directories exist
        os.makedirs(os.path.dirname(result), exist_ok=True)
        return result
    
    def _navigate_to_fragment(self, view, fragment):
        """Navigate to a fragment (section) in the file."""
        content = view.substr(sublime.Region(0, view.size()))
        section_pos = self._find_fragment_position(content, fragment)
        
        if section_pos is not None:
            # Navigate to the section
            view.sel().clear()
            view.sel().add(sublime.Region(section_pos))
            view.show_at_center(section_pos)
    
    def _find_fragment_position(self, content, fragment):
        """Find the position of a fragment in the content."""
        # Try to find markdown-style headers (## Section, # Section, etc.)
        header_pattern = re.compile(r'^#{1,6}\s+' + re.escape(fragment) + r'\s*$', re.MULTILINE | re.IGNORECASE)
        match = header_pattern.search(content)
        
        if match:
            return match.start()
        
        # Also try to match fragment as plain text line
        text_pattern = re.compile(r'^' + re.escape(fragment) + r'\s*$', re.MULTILINE | re.IGNORECASE)
        match = text_pattern.search(content)
        
        if match:
            return match.start()
        
        # Try matching with hyphens/underscores converted to spaces
        normalized = fragment.replace('-', ' ').replace('_', ' ')
        normalized_pattern = re.compile(r'^#{1,6}\s+' + re.escape(normalized) + r'\s*$', re.MULTILINE | re.IGNORECASE)
        match = normalized_pattern.search(content)
        
        if match:
            return match.start()
        
        return None
    
    def _create_fragment_header(self, view, fragment):
        """Create a header for a new file with a fragment."""
        # Insert a markdown header for the fragment
        header = "# {}\n\n".format(fragment.replace('-', ' ').replace('_', ' '))
        view.run_command('append', {'characters': header})

class WikiLinkNavigateAtCursorCommand(sublime_plugin.TextCommand):
    def run(self, edit):
        point = self.view.sel()[0].begin()
        listener = WikiLinkListener()
        link_region = listener._get_link_at_cursor(self.view, point)
        if link_region:
            file_name, fragment = listener._extract_file_name(self.view, link_region)
            listener._navigate_to_file(self.view, file_name, fragment)