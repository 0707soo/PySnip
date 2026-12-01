"""Portable, atomic storage for pinned images between normal app runs."""
import base64
import json
import math
from pathlib import Path
from PySide6.QtCore import QBuffer, QIODevice, QSaveFile
from PySide6.QtGui import QPixmap


def save_session(path, pins):
    records = []
    for pin in pins:
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        if not pin.pixmap.save(buffer, 'PNG'):
            raise OSError('이미지를 저장하지 못했습니다.')
        records.append({'png': base64.b64encode(bytes(buffer.data())).decode('ascii'),
                        'x': pin.x(), 'y': pin.y(), 'scale': pin.scale,
                        'dpr': pin.pixmap.devicePixelRatio(), 'locked': pin.locked,
                        'thumbnail': pin.thumbnail, 'text_card': pin.text_card,
                        'text_annotations': pin.has_text_annotations()})
    data = json.dumps({'version': 1, 'pins': records}).encode('utf-8')
    output = QSaveFile(str(path))
    if not output.open(QIODevice.WriteOnly):
        raise OSError(output.errorString())
    if output.write(data) != len(data):
        output.cancelWriting()
        raise OSError(output.errorString())
    if not output.commit():
        raise OSError(output.errorString())


def load_session(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        return []
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('pins'), list):
        raise ValueError('지원하지 않는 이미지 복원 파일입니다.')
    result = []
    for item in data['pins']:
        if not isinstance(item, dict):
            raise ValueError('저장된 이미지 정보가 올바르지 않습니다.')
        x, y = item['x'], item['y']
        if any(type(value) is not int or not -(2**31) <= value < 2**31 for value in (x, y)):
            raise ValueError('저장된 이미지 위치가 올바르지 않습니다.')
        pixmap = QPixmap()
        if not pixmap.loadFromData(base64.b64decode(item['png'], validate=True), 'PNG'):
            raise ValueError('저장된 이미지를 읽지 못했습니다.')
        scale, dpr = float(item['scale']), float(item.get('dpr', 1))
        if not math.isfinite(scale) or not math.isfinite(dpr) or not 0.1 <= scale <= 5 or not 0 < dpr <= 16:
            raise ValueError('저장된 이미지 배율이 올바르지 않습니다.')
        pixmap.setDevicePixelRatio(dpr)
        text_card = None
        if item.get('text_card') is not None:
            from text_pin import normalize_card
            try:
                text_card = normalize_card(item['text_card'])
            except (ValueError, TypeError):
                pass  # A bad optional text field must not prevent restoring the image.
        # Older sessions flattened annotations without recording their presence.
        annotated = text_card is not None and item.get('text_annotations') is not False
        result.append((pixmap, x, y, scale, item.get('locked') is True,
                       item.get('thumbnail') is True, text_card, annotated))
    return result
