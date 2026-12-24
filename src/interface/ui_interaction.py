"""Clipboard menus and pointer-targeted scrolling for Tk widgets."""
import tkinter as tk
import ctypes
import logging
import os
from i18n import tr


def _windows_copy(text, owner, image_data=None):
    """Transfer real Unicode storage to Windows, without delayed Tk rendering."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user.OpenClipboard.argtypes = [ctypes.c_void_p]
    user.OpenClipboard.restype = ctypes.c_int
    user.EmptyClipboard.restype = ctypes.c_int
    user.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user.SetClipboardData.restype = ctypes.c_void_p
    user.CloseClipboard.restype = ctypes.c_int
    kernel.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel.GlobalAlloc.restype = ctypes.c_void_p
    kernel.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel.GlobalFree.argtypes = [ctypes.c_void_p]
    kernel.GlobalFree.restype = ctypes.c_void_p
    data = image_data if image_data is not None else (text.replace('\r\n', '\n').replace('\n', '\r\n') + '\0').encode('utf-16-le')
    handle = kernel.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    opened = False
    try:
        pointer = kernel.GlobalLock(handle)
        if not pointer:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            ctypes.memmove(pointer, data, len(data))
        finally:
            kernel.GlobalUnlock(handle)
        if not user.OpenClipboard(owner):
            raise ctypes.WinError(ctypes.get_last_error())
        opened = True
        if not user.EmptyClipboard() or not user.SetClipboardData(8 if image_data is not None else 13, handle):  # CF_UNICODETEXT
            raise ctypes.WinError(ctypes.get_last_error())
        handle = None  # Windows now owns this storage, including after Mio exits.
    finally:
        if opened:
            user.CloseClipboard()
        if handle:
            kernel.GlobalFree(handle)


def copy_text(widget, text, attempt=0):
    try:
        if os.name == 'nt':
            _windows_copy(text, widget.winfo_id())
        else:
            widget.clipboard_clear()
            widget.clipboard_append(text)
            widget.update_idletasks()
    except OSError as error:
        # Another program can briefly lock the clipboard. Retry only this copy.
        if attempt < 5:
            widget.after(60, lambda: copy_text(widget, text, attempt + 1))
        else:
            widget.bell()
            logging.warning('Could not copy to the Windows clipboard: %s', error)

def copy_image(widget, path, attempt=0):
    """Copy the retained original as a Windows DIB for ImageGrab."""
    try:
        import io
        from PIL import Image
        from chat_images import validate
        validate([path])
        with Image.open(path) as original:
            output = io.BytesIO()
            original.convert('RGB').save(output, format='BMP')
        _windows_copy('', widget.winfo_id(), image_data=output.getvalue()[14:])
    except (OSError, ValueError) as error:
        if isinstance(error, OSError) and attempt < 5:
            widget.after(60, lambda: copy_image(widget, path, attempt + 1))
        else:
            from tkinter import messagebox
            messagebox.showerror(tr('Copy image'), tr(str(error)), parent=widget.winfo_toplevel())
    return 'break'


def selected_image(widget):
    paths = getattr(widget, '_mio_image_paths', {})
    if paths:
        try:
            for kind, name, index in widget.dump('sel.first', 'sel.last', image=True):
                if kind == 'image' and name in paths:
                    return paths[name]
        except tk.TclError:
            pass
    return None


def image_at(widget, event):
    for name, path in getattr(widget, '_mio_image_paths', {}).items():
        box = widget.bbox(name)
        if box:
            x, y, width, height = box
            if x <= event.x < x + width and y <= event.y < y + height:
                return path
    return None


def install(root):
    def wheel(event):
        widget = root.winfo_containing(event.x_root, event.y_root)
        step = (-1 if event.delta > 0 else 1) if event.delta else (-1 if event.num == 4 else 1)
        amount = max(1, abs(int(event.delta / 120))) if event.delta else 1
        if widget is not None and getattr(widget, '_mio_popup_list', False):
            widget.yview_scroll(step * amount, 'units')
            return 'break'
        if widget is not None:
            page = getattr(widget.winfo_toplevel(), '_mio_global_scroll', None)
            if page is not None:
                if event.state & 1:  # Shift + wheel for horizontal overflow.
                    page.xview_scroll(step * amount * 3, 'units')
                else:
                    page.yview_scroll(step * amount * 3, 'units')
                return 'break'
        while widget:
            if isinstance(widget, (tk.Text, tk.Listbox, tk.Canvas)) or widget.winfo_class() == 'Treeview':
                first, last = widget.yview()
                # At a nested list/text boundary, continue scrolling its page.
                if last - first < .999 and ((step < 0 and first > .001) or (step > 0 and last < .999)):
                    widget.yview_scroll(step * amount * 3, 'units')
                    return 'break'
            widget = getattr(widget, 'master', None)
        return 'break'
    for sequence in ('<MouseWheel>', '<Button-4>', '<Button-5>'):
        root.bind_class('MioWheel', sequence, wheel)

def expand_in_page(widget):
    """Fit field contents; the enclosing settings page owns scrolling."""
    ancestor = widget
    while ancestor is not None and not getattr(ancestor, '_mio_expand_fields', False):
        ancestor = getattr(ancestor, 'master', None)
    if ancestor is None:
        return
    if widget.winfo_class() in ('Scrollbar', 'TScrollbar'):
        if widget.winfo_manager() == 'pack':
            widget.pack_forget()
        elif widget.winfo_manager() == 'grid':
            widget.grid_remove()
        return
    if getattr(widget, '_mio_page_fit', False):
        return
    kind = widget.winfo_class()
    if not isinstance(widget, (tk.Text, tk.Listbox)) and kind != 'Treeview':
        return
    widget._mio_page_fit = True
    pending = [None]
    def fit():
        pending[0] = None
        if isinstance(widget, tk.Text):
            count = widget.count('1.0', 'end', 'displaylines')
            # Grow with the text; a page may ask for a larger minimum (_mio_min_height, in lines).
            height = max(getattr(widget, '_mio_min_height', 2), (count[0] if count else 1) + 1)
        elif isinstance(widget, tk.Listbox):
            height = max(1, widget.size())
        else:
            height = max(1, len(widget.get_children()))
        if int(widget.cget('height')) != height:
            widget.configure(height=height)
    def schedule(*args):
        if pending[0] is None:
            pending[0] = widget.after_idle(fit)
    def destroy(event):
        if event.widget is widget and pending[0] is not None:
            widget.after_cancel(pending[0])
            pending[0] = None
    widget.configure(yscrollcommand=schedule)
    widget.bind('<Configure>', schedule, add='+')
    widget.bind('<Destroy>', destroy, add='+')
    schedule()


def attach(widget):
    expand_in_page(widget)
    page_owner = widget.winfo_toplevel()
    if (hasattr(page_owner, 'resize_page') and hasattr(page_owner, 'area')
            and not getattr(widget, '_mio_page_geometry', False)):
        ancestor = widget
        while ancestor is not None and ancestor is not page_owner.area:
            ancestor = getattr(ancestor, 'master', None)
        if ancestor is page_owner.area:
            widget._mio_page_geometry = True
            def refresh_page(event=None):
                if getattr(page_owner, '_mio_geometry_pending', False):
                    return
                page_owner._mio_geometry_pending = True
                def update():
                    page_owner._mio_geometry_pending = False
                    if page_owner.winfo_exists():
                        page_owner.resize_page()
                page_owner.after_idle(update)
            widget.bind('<Configure>', refresh_page, add='+')
            refresh_page()
    if 'MioWheel' not in widget.bindtags():
        widget.bindtags(('MioWheel',) + widget.bindtags())
    if isinstance(widget, (tk.Text, tk.Entry)) and not getattr(widget, '_mio_clipboard', False):
        widget._mio_clipboard = True
        if isinstance(widget, tk.Text):
            widget.configure(exportselection=False, takefocus=True,
                             selectbackground='#655781', selectforeground='#ffffff',
                             inactiveselectbackground='#655781')
            widget.tag_raise('sel')
        # Disabled Text widgets otherwise leave keyboard focus in the input box.
        widget.bind('<Button-1>', lambda event: widget.focus_set(), add='+')
        def select_all(event=None):
            widget.focus_set()
            if isinstance(widget, tk.Text):
                widget.tag_add('sel', '1.0', 'end-1c')
            else:
                widget.selection_range(0, 'end')
            return 'break'
        def copy(event=None):
            image = selected_image(widget)
            if image:
                return copy_image(widget, image)
            try:
                text = (widget.get('sel.first', 'sel.last') if isinstance(widget, tk.Text)
                        else widget.get()[widget.index('sel.first'):widget.index('sel.last')])
                copy_text(widget, text)
            except tk.TclError:
                pass
            return 'break'
        widget.bind('<Control-a>', select_all)
        widget.bind('<Control-c>', copy)
        widget.bind('<<Copy>>', copy)
        widget.bind('<<SelectAll>>', select_all)
        popup = tk.Menu(widget, tearoff=False)
        def menu(event):
            widget.focus_set()
            popup.delete(0, 'end')
            image = image_at(widget, event) if isinstance(widget, tk.Text) else None
            if image:
                popup.add_command(label=tr('Copy image'), command=lambda: copy_image(widget, image))
            remove = getattr(widget, 'remove_picture', lambda _event: None)(event)
            if remove:
                popup.add_command(label=tr('Delete picture'), command=remove)
            popup.add_command(label=tr('Copy'), command=copy)
            if str(widget.cget('state')) != 'disabled':
                popup.add_command(label=tr('Paste'), command=lambda: widget.event_generate('<<Paste>>'))
                popup.add_command(label=tr('Cut'), command=lambda: widget.event_generate('<<Cut>>'))
            popup.add_command(label=tr('Select all'), command=select_all)
            try:
                popup.tk_popup(event.x_root, event.y_root)
            finally:
                popup.grab_release()
            return 'break'
        widget.bind('<Button-3>', menu)
    for child in widget.winfo_children():
        attach(child)
