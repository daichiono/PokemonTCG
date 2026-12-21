"""Display verified official card images in memory for local private viewing."""
import json
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest

from poketcgsim.assets.cards import CardImages, PRINTING_ID
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS


class LiveCardImages(QObject):
    loaded = Signal(str)

    def __init__(self, directory=None, parent=None, online=True):
        super().__init__(parent)
        self.files = CardImages(directory) if directory else CardImages()
        self.links = json.loads((DEFAULT_SCHEMAS.parent / 'rules/official-image-links.json').read_text(encoding='utf-8'))
        self.network = QNetworkAccessManager(self)
        self.pixmaps = {}
        self.pending = set()
        self.failed = set()
        self.online = online

    def official_url(self, printing_id):
        return self.files.official_url(printing_id)

    def pixmap(self, printing_id):
        path = self.files.path(printing_id)
        if path:
            return QPixmap(str(path))
        match = PRINTING_ID.fullmatch(printing_id)
        if not match:
            return QPixmap()
        number = match[1]
        if number in self.pixmaps:
            image = self.pixmaps[number]
            if number == '50411' and match[2]:
                # The official image shows both printed cards side by side (075/076).
                middle = image.width() // 2
                return image.copy(0, 0, middle, image.height()) if match[2] == 'left' else image.copy(middle, 0, image.width()-middle, image.height())
            return image
        url = self.links.get(number)
        if self.online and url and number not in self.pending and number not in self.failed:
            parts = urlsplit(url)
            if parts.scheme != 'https' or parts.netloc != 'www.pokemon-card.com' or not parts.path.startswith('/assets/images/card_images/large/'):
                return QPixmap()
            request = QNetworkRequest(QUrl(url))
            request.setTransferTimeout(15000)
            request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
            request.setRawHeader(b'Accept', b'image/*')
            self.pending.add(number)
            reply = self.network.get(request)
            reply.finished.connect(lambda: self.complete(number, reply))
        return QPixmap()

    def complete(self, number, reply):
        self.pending.discard(number)
        image = QPixmap()
        if reply.error() == reply.NetworkError.NoError and reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute) == 200:
            image.loadFromData(reply.readAll())
        if image.isNull():
            self.failed.add(number)
        else:
            self.pixmaps[number] = image
            self.loaded.emit(number)
        reply.deleteLater()
