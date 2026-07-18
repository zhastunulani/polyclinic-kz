from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


OUT = Path(__file__).with_name("polyclinic_erd.png")
W, H = 2200, 1650
BG = "#f4f6f7"
SURFACE = "#ffffff"
TEXT = "#17201d"
MUTED = "#66716c"
GREEN = "#167553"
LINE = "#a8b5af"


def font(size, bold=False):
    name = "segoeuib.ttf" if bold else "segoeui.ttf"
    return ImageFont.truetype(str(Path("C:/Windows/Fonts") / name), size)


title_font = font(42, True)
subtitle_font = font(22)
entity_font = font(24, True)
field_font = font(18)
key_font = font(15, True)
label_font = font(17, True)

image = Image.new("RGB", (W, H), BG)
draw = ImageDraw.Draw(image)

entities = {
    "SPECIALTIES": ((70, 150), ["PK  specialty_id", "UK  specialty_name", "description"]),
    "DEPARTMENTS": ((70, 480), ["PK  department_id", "UK  department_code", "department_name", "floor_number", "head_doctor_id FK"]),
    "PATIENTS": ((70, 900), ["PK  patient_id", "full_name", "birth_date", "phone", "email UK", "policy_number UK"]),
    "DIAGNOSES": ((70, 1290), ["PK  diagnosis_id", "UK  diagnosis_code", "diagnosis_name"]),
    "EMPLOYEES": ((600, 430), ["PK  employee_id", "doctor_id FK", "department_id FK", "full_name", "job_title", "phone UK"]),
    "WARDS": ((600, 820), ["PK  ward_id", "department_id FK", "ward_number UK", "floor_number", "bed_count", "ward_type"]),
    "DOCTORS": ((1120, 250), ["PK  doctor_id", "specialty_id FK", "department_id FK", "full_name", "room_number", "active"]),
    "APPOINTMENTS": ((1120, 820), ["PK  appointment_id", "patient_id FK", "doctor_id FK", "diagnosis_id FK", "appointment_date", "status"]),
    "USERS": ((1700, 250), ["PK  user_id", "UK  username", "password_hash", "role_name", "doctor_id FK", "patient_id FK"]),
    "APPOINTMENT_HISTORY": ((1660, 900), ["PK  history_id", "appointment_id FK", "changed_by_user_id FK", "action_name", "old_status", "new_status"]),
}

boxes = {}
for name, (pos, fields) in entities.items():
    x, y = pos
    width = 410 if name != "APPOINTMENT_HISTORY" else 470
    height = 62 + 39 * len(fields)
    boxes[name] = (x, y, x + width, y + height)


def center_left(name):
    x1, y1, _x2, y2 = boxes[name]
    return x1, (y1 + y2) // 2


def center_right(name):
    _x1, y1, x2, y2 = boxes[name]
    return x2, (y1 + y2) // 2


def relation(parent, child, label, y_offset=0):
    x1, y1 = center_right(parent)
    x2, y2 = center_left(child)
    y1 += y_offset
    y2 += y_offset
    mid = (x1 + x2) // 2
    draw.line([(x1, y1), (mid, y1), (mid, y2), (x2, y2)], fill=LINE, width=3)
    draw.line([(x1 + 13, y1 - 12), (x1 + 13, y1 + 12)], fill=GREEN, width=3)
    draw.line([(x1 + 21, y1 - 12), (x1 + 21, y1 + 12)], fill=GREEN, width=3)
    draw.ellipse((x2 - 30, y2 - 8, x2 - 14, y2 + 8), outline=GREEN, width=3)
    draw.line([(x2 - 14, y2), (x2, y2 - 14)], fill=GREEN, width=3)
    draw.line([(x2 - 14, y2), (x2, y2)], fill=GREEN, width=3)
    draw.line([(x2 - 14, y2), (x2, y2 + 14)], fill=GREEN, width=3)
    tx = mid + 8
    ty = min(y1, y2) + abs(y2 - y1) // 2 - 14
    draw.rounded_rectangle((tx - 5, ty - 2, tx + draw.textlength(label, font=label_font) + 7, ty + 26), radius=5, fill=BG)
    draw.text((tx, ty), label, fill=MUTED, font=label_font)


draw.text((70, 42), "Поликлиника: ER-диаграмма", fill=TEXT, font=title_font)
draw.text((70, 96), "SQL Server физикалық схемасы · Crow's Foot кардиналдықтары", fill=MUTED, font=subtitle_font)

# Байланыстар блоктардың астында сызылады.
relation("SPECIALTIES", "DOCTORS", "1 : 0..N", -28)
relation("DEPARTMENTS", "EMPLOYEES", "1 : 0..N", -48)
relation("DEPARTMENTS", "WARDS", "1 : 0..N", 55)
relation("EMPLOYEES", "DOCTORS", "1 : 0..1", 45)
relation("DOCTORS", "USERS", "1 : 0..1", -48)
relation("PATIENTS", "APPOINTMENTS", "1 : 0..N", -45)
relation("DIAGNOSES", "APPOINTMENTS", "0..1 : 0..N", 35)
relation("DOCTORS", "APPOINTMENTS", "1 : 0..N", 50)
relation("APPOINTMENTS", "APPOINTMENT_HISTORY", "1 : 0..N", 15)

for name, (_pos, fields) in entities.items():
    x1, y1, x2, y2 = boxes[name]
    draw.rounded_rectangle((x1, y1, x2, y2), radius=8, fill=SURFACE, outline="#cbd5d0", width=2)
    draw.rounded_rectangle((x1, y1, x2, y1 + 58), radius=8, fill=GREEN)
    draw.rectangle((x1, y1 + 50, x2, y1 + 58), fill=GREEN)
    draw.text((x1 + 18, y1 + 14), name, fill="white", font=entity_font)
    for index, field in enumerate(fields):
        fy = y1 + 72 + index * 39
        if index:
            draw.line((x1 + 14, fy - 8, x2 - 14, fy - 8), fill="#edf1ef", width=1)
        is_key = field.startswith(("PK", "UK")) or " FK" in field
        draw.text((x1 + 18, fy), field, fill=GREEN if is_key else TEXT, font=key_font if is_key else field_font)

draw.rounded_rectangle((1690, 1450, 2110, 1565), radius=8, fill="#e6f4ee", outline="#9ac9b8", width=2)
draw.text((1710, 1467), "Белгілер", fill=GREEN, font=entity_font)
draw.text((1710, 1507), "PK — алғашқы кілт    FK — сыртқы кілт", fill=TEXT, font=field_font)
draw.text((1710, 1535), "1 : 0..N — бірге-көп байланысы", fill=MUTED, font=field_font)

image.save(OUT, quality=95)
print(OUT)
