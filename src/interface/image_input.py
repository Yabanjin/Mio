"""Clipboard and file-drop image attachment inside the existing fixed composer."""
import tkinter as tk
from pathlib import Path
from PIL import Image, ImageGrab, ImageTk
from i18n import set_text
from chat_images import MAX_IMAGES, normalized, save, purge


class ImageInput:
    def __init__(self, app, author_bar):
        self.app = app
        self.images, self.names, self.previews = [], [], []
        self.remove_button = tk.Button(author_bar, text='Remove image', command=self.clear,
                                       bg='#263449', fg='#eef2ff', relief='flat', font=('Segoe UI', 8))
        app.draft.bind('<<Paste>>', self.paste)
        app.draft.bind('<<Modified>>', self.edited, add='+')
        app.draft.bind('<Button-1>', self.remove_clicked, add='+')
        from tkinterdnd2 import DND_FILES
        app.draft.drop_target_register(DND_FILES)
        app.draft.dnd_bind('<<Drop>>', self.drop)
        app.draft.bind('<Control-v>', lambda event: app.draft.event_generate('<<Paste>>') or 'break')
        app.root.bind('<Destroy>', self.closed, add='+')
        self.expire()

    def expire(self):
        try:
            purge()
            for item in self.app.messages.values():
                paths = item.get('images', [])
                remaining = [path for path in paths if Path(path).is_file()]
                if len(remaining) != len(paths):
                    item['images'] = remaining
                    item['images_expired'] = True
            self.clear()
            self.app.render()
        except OSError as error:
            self.app.error('Could not clear the screenshots: ' + str(error))
        from daily_cycle import next_delay_ms
        self.app.root.after(next_delay_ms(), self.expire)

    def closed(self, event):
        if event.widget is not self.app.root:
            return
        import logging
        try:
            purge(all_images=True)
        except OSError:
            logging.exception('Could not clear the screenshots on closing.')
        self.images, self.names, self.previews = [], [], []
        self.app.chat_image_cache = {}
        self.app.chat_image_refs = []

    def set(self, image):
        self.add([normalized(image)])

    def add(self, images):
        if len(self.images) + len(images) > MAX_IMAGES:
            raise ValueError('Three images maximum. Remove a thumbnail before adding another.')
        pending = self.images + images
        self.clear()
        self.images = pending
        for index, image in enumerate(self.images):
            thumbnail = image.copy()
            thumbnail.thumbnail((72, 44))
            photo = ImageTk.PhotoImage(thumbnail, master=self.app.root)
            name = 'mio_capture_' + str(index)
            self.app.draft.image_create(f'1.0+{index}c', image=photo, name=name)
            self.previews.append(photo)
            self.names.append(name)
        set_text(self.remove_button, f'{len(self.images)}/{MAX_IMAGES} · Remove ×')
        self.remove_button.pack(side='right', padx=4)

    def clear(self):
        try:
            for name in self.names:
                if name in self.app.draft.image_names():
                    self.app.draft.delete(name)
        except tk.TclError:
            pass
        self.images, self.names, self.previews = [], [], []
        self.remove_button.pack_forget()

    def edited(self, event=None):
        present = set(self.app.draft.image_names())
        kept = [(image, name, photo) for image, name, photo in zip(self.images, self.names, self.previews) if name in present]
        if len(kept) != len(self.images):
            self.images = [item[0] for item in kept]
            self.names = [item[1] for item in kept]
            self.previews = [item[2] for item in kept]
            set_text(self.remove_button, f'{len(kept)}/{MAX_IMAGES} · Remove ×')
            if not kept:
                self.remove_button.pack_forget()

    def remove_clicked(self, event):
        for name in tuple(self.names):
            box = self.app.draft.bbox(name)
            if box is None:
                continue
            x, y, width, height = box
            if x <= event.x < x + width and y <= event.y < y + height:
                self.app.draft.delete(name)
                self.edited()
                self.app.draft.focus_set()
                return 'break'
        return None

    def paste(self, event=None):
        try:
            image = ImageGrab.grabclipboard()
            if isinstance(image, Image.Image):
                self.set(image)
                return 'break'
            if isinstance(image, list):
                self.files(image)
                return 'break'
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.app.error('Could not paste the image: ' + str(error))
            return 'break'
        # Keep Tk's normal text paste when there is no image.
        return None

    def files(self, paths):
        if len(self.images) + len(paths) > MAX_IMAGES:
            raise ValueError('Three images at most per message.')
        images = []
        for path in paths:
            if Path(path).suffix.lower() not in {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif'}:
                raise ValueError('Image expected: PNG, JPEG, BMP, WebP or GIF (first image).')
            with Image.open(path) as image:
                images.append(normalized(image))
        self.add(images)

    def drop(self, event):
        try:
            paths = self.app.root.tk.splitlist(event.data)
            self.files(paths)
        except (OSError, ValueError, Image.DecompressionBombError) as error:
            self.app.error('Could not drop the image: ' + str(error))
        return 'break'

    def paths(self, message_id):
        return [save(image, message_id, index) for index, image in enumerate(self.images)]
