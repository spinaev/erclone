#!/usr/bin/python3
import os
import sys
import cv2
import numpy as np
from PIL import Image
import tesserocr

RUSSIAN_LETTERS = "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
TEMPLATES_DIR = os.path.join("test", "templates")


def get_cell_rect(r, c, x0=0, y0=69, cell_size=578.0 / 15.0):
    x1 = int(round(x0 + c * cell_size))
    y1 = int(round(y0 + r * cell_size))
    x2 = int(round(x0 + (c + 1) * cell_size))
    y2 = int(round(y0 + (r + 1) * cell_size))
    return x1, y1, x2, y2


def classify_cells(full_img, x0=0, y0=69, cell_size=578.0 / 15.0):
    """
    0 - пусто / бонусная клетка
    1 - старая (песочная) фишка
    2 - новая (светло-жёлтая) фишка
    """
    status = np.zeros((15, 15), dtype=int)

    for r in range(15):
        for c in range(15):
            x1, y1, x2, y2 = get_cell_rect(r, c, x0, y0, cell_size)
            patch = full_img[y1 + 6 : y2 - 6, x1 + 6 : x2 - 6]
            if patch.size == 0:
                continue
            gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)

            bg_mask = gray >= np.percentile(gray, 45)
            if np.count_nonzero(bg_mask) < 40:
                continue

            b, g, r_col = np.median(patch[bg_mask], axis=0)

            # Новая (светло-жёлтая/оранжевая) фишка
            if r_col >= 218 and 148 <= g <= 225 and b <= 125 and (r_col - b) >= 90:
                status[r, c] = 2
            # Старая (песочная) фишка
            elif 180 <= r_col <= 217 and 148 <= g <= 195 and 108 <= b <= 155 and (r_col - b) >= 45:
                status[r, c] = 1

    return status


def extract_glyph_pair(cell_bgr):
    """
    Возвращает (ocr_img, tmpl_img):
    - ocr_img: крупное сглаженное изображение (128x128) для tesserocr
    - tmpl_img: нормализованный шаблон (48x48) для точного сравнения
    """
    h, w = cell_bgr.shape[:2]
    y1, y2 = int(round(h * 0.11)), int(round(h * 0.89))
    x1, x2 = int(round(w * 0.11)), int(round(w * 0.88))
    crop = cell_bgr[y1:y2, x1:x2]

    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    ch, cw = gray.shape

    up_gray = cv2.resize(gray, (cw * 4, ch * 4), interpolation=cv2.INTER_CUBIC)
    _, bin_inv = cv2.threshold(up_gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    uh, uw = bin_inv.shape
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(bin_inv, connectivity=8)
    clean_inv = np.zeros_like(bin_inv)

    if num_labels > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        max_area = np.max(areas)
        for lbl in range(1, num_labels):
            area = stats[lbl, cv2.CC_STAT_AREA]
            cx, cy = centroids[lbl]
            # Отбрасываем только мелкую цифру очков в правом нижнем углу
            if cx > uw * 0.68 and cy > uh * 0.66 and area < max_area * 0.40:
                continue
            if area >= max_area * 0.25 or (area >= 40 and cy < uh * 0.35):
                clean_inv[labels == lbl] = 255

    ys, xs = np.where(clean_inv > 0)
    if len(ys) > 20:
        by1, by2 = max(0, ys.min() - 4), min(uh, ys.max() + 5)
        bx1, bx2 = max(0, xs.min() - 4), min(uw, xs.max() + 5)
        glyph_inv = clean_inv[by1:by2, bx1:bx2]

        gh, gw = glyph_inv.shape
        side = max(gh, gw) + 28
        canvas = np.full((side, side), 255, dtype=np.uint8)
        oy = (side - gh) // 2
        ox = (side - gw) // 2
        canvas[oy : oy + gh, ox : ox + gw] = 255 - glyph_inv

        ocr_img = cv2.resize(canvas, (128, 128), interpolation=cv2.INTER_CUBIC)
        ocr_img = cv2.GaussianBlur(ocr_img, (3, 3), 0)
        tmpl_img = cv2.resize(canvas, (48, 48), interpolation=cv2.INTER_AREA)
        return ocr_img, tmpl_img

    fallback = 255 - clean_inv
    return (
        cv2.resize(fallback, (128, 128), interpolation=cv2.INTER_CUBIC),
        cv2.resize(fallback, (48, 48), interpolation=cv2.INTER_AREA),
    )


def load_templates():
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    templates = {}
    for fname in os.listdir(TEMPLATES_DIR):
        if not fname.lower().endswith(".png"):
            continue
        letter = os.path.splitext(fname)[0].upper()
        if len(letter) == 1 and letter in RUSSIAN_LETTERS:
            path = os.path.join(TEMPLATES_DIR, fname)
            data = np.fromfile(path, dtype=np.uint8)
            img = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
            if img is not None:
                templates[letter] = img
    return templates


def save_template(letter, tmpl_img):
    if letter not in RUSSIAN_LETTERS:
        return
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    path = os.path.join(TEMPLATES_DIR, f"{letter}.png")
    if not os.path.exists(path):
        ok, buf = cv2.imencode(".png", tmpl_img)
        if ok:
            buf.tofile(path)


def match_template(tmpl_img, templates, threshold=0.032):
    """Строгое сравнение шаблона 48x48 (не путает Б/В, Д/Л, И/Н)."""
    best_letter = None
    best_diff = 1.0
    g_norm = (tmpl_img < 128).astype(np.float32)

    for letter, tmpl in templates.items():
        if tmpl.shape != tmpl_img.shape:
            tmpl = cv2.resize(tmpl, (tmpl_img.shape[1], tmpl_img.shape[0]), interpolation=cv2.INTER_AREA)
        t_norm = (tmpl < 128).astype(np.float32)
        diff = np.mean(np.abs(g_norm - t_norm))
        if diff < best_diff:
            best_diff = diff
            best_letter = letter

    return best_letter if best_diff <= threshold else None


def ocr_glyph(api_char, api_word, ocr_img):
    """Пробует распознать букву сначала в SINGLE_WORD, затем в SINGLE_CHAR."""
    padded = cv2.copyMakeBorder(ocr_img, 32, 32, 32, 32, cv2.BORDER_CONSTANT, value=255)
    pil_img = Image.fromarray(padded)

    for api in (api_word, api_char):
        api.SetImage(pil_img)
        out = api.GetUTF8Text().strip().upper()
        for ch in out:
            if ch in RUSSIAN_LETTERS:
                return ch
    return "?"


def ocr_score(full_img):
    h, w = full_img.shape[:2]
    crop = full_img[int(h * 0.83) : int(h * 0.88), int(w * 0.05) : int(w * 0.25)]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    _, bin_img = cv2.threshold(gray, 160, 255, cv2.THRESH_BINARY_INV)
    scaled = cv2.resize(bin_img, (0, 0), fx=3, fy=3, interpolation=cv2.INTER_CUBIC)

    with tesserocr.PyTessBaseAPI(lang="eng", psm=tesserocr.PSM.SINGLE_LINE) as score_api:
        score_api.SetVariable("tessedit_char_whitelist", "+0123456789")
        score_api.SetImage(Image.fromarray(scaled))
        out = score_api.GetUTF8Text().strip()
        digits = "".join(ch for ch in out if ch.isdigit())
        return int(digits) if digits else 0


def parse_screenshot(image_path):
    data = np.fromfile(image_path, dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Не удалось открыть {image_path}")

    h, w = img.shape[:2]
    if w != 578:
        new_h = int(round(h * 578.0 / w))
        img = cv2.resize(img, (578, new_h), interpolation=cv2.INTER_AREA)

    status = classify_cells(img)
    templates = load_templates()

    board_lines = []
    new_letters = []

    with tesserocr.PyTessBaseAPI(lang="rus", psm=tesserocr.PSM.SINGLE_CHAR) as api_char, \
         tesserocr.PyTessBaseAPI(lang="rus", psm=tesserocr.PSM.SINGLE_WORD) as api_word:
        api_char.SetVariable("tessedit_char_whitelist", RUSSIAN_LETTERS)
        api_word.SetVariable("tessedit_char_whitelist", RUSSIAN_LETTERS)

        for r in range(15):
            row_chars = []
            for c in range(15):
                st = status[r, c]
                if st == 0:
                    row_chars.append(".")
                else:
                    x1, y1, x2, y2 = get_cell_rect(r, c)
                    cell = img[y1:y2, x1:x2]
                    ocr_img, tmpl_img = extract_glyph_pair(cell)

                    ch = match_template(tmpl_img, templates)
                    if ch is None:
                        ch = ocr_glyph(api_char, api_word, ocr_img)
                        if ch != "?":
                            save_template(ch, tmpl_img)
                            templates[ch] = tmpl_img

                    if st == 1:
                        row_chars.append(ch)
                    else:
                        row_chars.append(".")
                        new_letters.append(ch)
            board_lines.append("".join(row_chars))

    score = ocr_score(img)

    print("    {")
    print('        "board": """')
    for line in board_lines:
        print(line)
    print('""",')
    print(f'        "letters": "{"".join(new_letters)}",')
    print(f'        "result": {score},')
    print("    },")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join("test", "screenshot.png")
    parse_screenshot(path)
