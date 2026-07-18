from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
SCREENSHOTS = ROOT / "docs" / "screenshots"
OUT = ROOT / "docs" / "Поликлиника_веб-жүйесі_есеп.docx"

GREEN = "167553"
GREEN_DARK = "0F5D41"
GREEN_SOFT = "E6F4EE"
TEXT = "17201D"
MUTED = "66716C"
LIGHT = "F2F4F7"
LINE = "DCE3DF"
WHITE = "FFFFFF"


def set_font(run, name="Calibri", size=None, color=None, bold=None, italic=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    if size is not None:
        run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_table_geometry(table, widths_dxa, indent=120):
    total = sum(widths_dxa)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    tbl_w.set(qn("w:w"), str(total))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), str(indent))
    tbl_ind.set(qn("w:type"), "dxa")

    grid = table._tbl.tblGrid
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)

    for row in table.rows:
        for index, (cell, width) in enumerate(zip(row.cells, widths_dxa)):
            cell.width = Inches(width / 1440)
            tc_w = cell._tc.get_or_add_tcPr().find(qn("w:tcW"))
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            set_cell_margins(cell)


def add_table(doc, headers, rows, widths_dxa):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    header = table.rows[0]
    set_repeat_table_header(header)
    for index, text in enumerate(headers):
        cell = header.cells[index]
        set_cell_shading(cell, LIGHT)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(text))
        set_font(r, size=9, color=TEXT, bold=True)
    for values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(values):
            p = cells[index].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            r = p.add_run(str(value))
            set_font(r, size=9, color=TEXT)
    set_table_geometry(table, widths_dxa)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.add_run(text)
    return p


def add_body(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    if bold_prefix and text.startswith(bold_prefix):
        first, rest = text.split(":", 1)
        run = p.add_run(first + ":")
        set_font(run, bold=True)
        p.add_run(rest)
    else:
        p.add_run(text)
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Inches(0.5)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.167
        p.add_run(item)


def add_steps(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.left_indent = Inches(0.5)
        p.paragraph_format.first_line_indent = Inches(-0.25)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.line_spacing = 1.167
        p.add_run(item)


def add_figure(doc, path, caption, width=6.35):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    shape = p.add_run().add_picture(str(path), width=Inches(width))
    shape._inline.docPr.set("descr", caption)
    shape._inline.docPr.set("title", caption)
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.space_before = Pt(0)
    cap.paragraph_format.space_after = Pt(10)
    cap.paragraph_format.keep_with_next = True
    r = cap.add_run(caption)
    set_font(r, size=9, color=MUTED, italic=True)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("Бет ")
    set_font(run, size=9, color=MUTED)
    fld_char = OxmlElement("w:fldChar")
    fld_char.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.extend((fld_char, instr, fld_sep, text, fld_end))


def apply_section_furniture(section, label="ПОЛИКЛИНИКА · ОҚУ ЖОБАСЫ"):
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)
    hp = section.header.paragraphs[0]
    hp.text = ""
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hr = hp.add_run(label)
    set_font(hr, size=8.5, color=MUTED, bold=True)
    add_page_number(section.footer.paragraphs[0])


def configure_styles(doc):
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor.from_string(TEXT)
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    values = {
        "Heading 1": (16, GREEN_DARK, 16, 8),
        "Heading 2": (13, GREEN, 12, 6),
        "Heading 3": (12, GREEN_DARK, 8, 4),
    }
    for name, (size, color, before, after) in values.items():
        style = doc.styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color)
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True


doc = Document()
configure_styles(doc)

section = doc.sections[0]
section.page_width = Inches(8.5)
section.page_height = Inches(11)
section.top_margin = Inches(1)
section.bottom_margin = Inches(1)
section.left_margin = Inches(1)
section.right_margin = Inches(1)
section.different_first_page_header_footer = True
apply_section_furniture(section)

# Editorial-cover first page, standard_business_brief preset.
doc.add_paragraph().paragraph_format.space_after = Pt(58)
kicker = doc.add_paragraph()
kicker.alignment = WD_ALIGN_PARAGRAPH.CENTER
kr = kicker.add_run("ДЕРЕКТЕР БАЗАСЫ ЖӘНЕ ВЕБ-ҚОСЫМША")
set_font(kr, size=10, color=GREEN, bold=True)

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_before = Pt(8)
title.paragraph_format.space_after = Pt(10)
tr = title.add_run("«Поликлиника» медициналық\nақпараттық жүйесі")
set_font(tr, size=28, color=TEXT, bold=True)

subtitle = doc.add_paragraph()
subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
subtitle.paragraph_format.space_after = Pt(40)
sr = subtitle.add_run("SQL Server және Python Flask негізіндегі оқу жобасы")
set_font(sr, size=14, color=MUTED)

meta = add_table(
    doc,
    ["Жоба параметрі", "Мәні"],
    [
        ("Деректер базасы", "polyclinic_db · SQL Server Express"),
        ("Қолданба", "Python Flask веб-жүйесі"),
        ("Интерфейс тілі", "Қазақша"),
        ("Дайындалған күні", "19.07.2026"),
    ],
    [2700, 6660],
)
doc.add_paragraph().paragraph_format.space_after = Pt(38)
lead = doc.add_paragraph()
lead.alignment = WD_ALIGN_PARAGRAPH.CENTER
lr = lead.add_run("Бас дәрігер · Дәрігер · Пациент")
set_font(lr, size=12, color=GREEN_DARK, bold=True)
doc.add_page_break()

add_heading(doc, "Мазмұны", 1)
add_steps(
    doc,
    [
        "Жобаның мақсаты және міндеттері",
        "Пәндік аймақ және рөлдер",
        "Жүйе архитектурасы",
        "Деректер базасының физикалық схемасы",
        "Веб-қосымшаның негізгі сценарийлері",
        "Қауіпсіздік және деректер тұтастығы",
        "Тестілеу нәтижелері",
        "Іске қосу тәртібі және қорытынды",
    ],
)

add_heading(doc, "1. Жобаның мақсаты және міндеттері", 1)
add_body(doc, "Жобаның мақсаты — поликлиниканың қызметкерлері, бөлімдері, палаталары, пациенттері және қабылдаулары туралы деректерді бір орталықта сақтайтын және рөлдер бойынша басқарылатын медициналық веб-жүйе құру.")
add_bullets(
    doc,
    [
        "қолданыстағы polyclinic_db базасын деректерді жоймай кеңейту;",
        "бас дәрігер, дәрігер және пациент үшін бөлек жеке кабинет құру;",
        "қабылдауды жазу, растау, аяқтау, болдырмау және басқа уақытқа ауыстыру;",
        "SQL Server шектеулері мен транзакциялар арқылы тұтастықты қамтамасыз ету;",
        "қазақ тіліндегі responsive веб-интерфейс және автоматты тесттер дайындау.",
    ],
)

add_heading(doc, "2. Пәндік аймақ және рөлдер", 1)
add_body(doc, "Жүйе амбулаториялық қабылдауларды және стационар палаталарының анықтамалығын қамтиды. Палаталар бірінші нұсқада пациентті жатқызу үшін емес, бөлім құрылымын көрсету үшін пайдаланылады.")
add_table(
    doc,
    ["Рөл", "Қолжетімді деректер", "Негізгі әрекеттер"],
    [
        ("Бас дәрігер", "Барлық бөлімдер, қызметкерлер, пациенттер, палаталар және қабылдаулар", "Қосу, күйін өзгерту, есептерді қарау"),
        ("Дәрігер", "Тек өзіне жазылған пациенттер мен қабылдаулар", "Растау, аяқтау, ауыстыру, болдырмау"),
        ("Пациент", "Өз қабылдаулары және дәрігерлердің бос уақыты", "Жазылу, өз жазбасын болдырмау, тарихын қарау"),
    ],
    [1700, 3530, 4130],
)
add_body(doc, "Кардиолог және травматолог жүйелік рөл емес. Олар specialties кестесінде сақталатын дәрігер мамандықтары болып табылады.")

add_heading(doc, "3. Жүйе архитектурасы", 1)
add_table(
    doc,
    ["Қабат", "Технология", "Міндеті"],
    [
        ("Интерфейс", "HTML, Jinja, CSS, JavaScript", "Қазақша responsive беттер мен диалогтар"),
        ("Қолданба", "Python Flask", "Маршруттар, рөлдік тексеру және бизнес-логика"),
        ("Деректерге қолжетімділік", "pyodbc", "Параметрленген SQL және транзакциялар"),
        ("Деректер базасы", "SQL Server Express", "Кестелер, кілттер, CHECK/UNIQUE және индекстер"),
    ],
    [1600, 2300, 5460],
)
add_body(doc, "Браузер HTTP сұранысын Flask қолданбасына жібереді. Flask session ішіндегі рөлді тексеріп, параметрленген pyodbc сұранысын орындайды. Өзгеріс сәтті болса транзакция COMMIT жасайды, қате кезінде ROLLBACK орындалады.")
add_figure(doc, SCREENSHOTS / "01_login.png", "1-сурет. Үш рөлге ортақ жүйеге кіру беті")

add_heading(doc, "4. Деректер базасының физикалық схемасы", 1)
add_body(doc, "Бастапқы patients, doctors, specialties, appointments және diagnoses кестелері сақталды. Жаңа функционал үшін departments, employees, wards, users және appointment_history кестелері қосылды.")
add_table(
    doc,
    ["Кесте", "Мақсаты", "Негізгі кілттер мен байланыстар"],
    [
        ("departments", "Медициналық және әкімшілік бөлімдер", "PK department_id; head_doctor_id → doctors"),
        ("employees", "Барлық қызметкерлер", "PK employee_id; department_id → departments; doctor_id → doctors"),
        ("wards", "Палаталар анықтамалығы", "PK ward_id; department_id → departments"),
        ("doctors", "Дәрігер профилі", "PK doctor_id; specialty_id және department_id FK"),
        ("patients", "Пациенттің жеке деректері", "PK patient_id; email және policy_number бірегей"),
        ("appointments", "Қабылдау жазбалары", "patient_id, doctor_id, diagnosis_id FK; doctor+date UNIQUE"),
        ("appointment_history", "Өзгерістер аудиті", "appointment_id және changed_by_user_id FK"),
        ("users", "Веб-жүйе аккаунттары", "username UNIQUE; doctor_id немесе patient_id FK"),
    ],
    [1900, 3050, 4410],
)

# Named override: ERD is wide, so it gets one landscape page.
landscape = doc.add_section(WD_SECTION.NEW_PAGE)
landscape.orientation = WD_ORIENT.LANDSCAPE
landscape.page_width = Inches(11)
landscape.page_height = Inches(8.5)
landscape.top_margin = Inches(0.55)
landscape.bottom_margin = Inches(0.55)
landscape.left_margin = Inches(0.55)
landscape.right_margin = Inches(0.55)
landscape.different_first_page_header_footer = False
apply_section_furniture(landscape, "ПОЛИКЛИНИКА · ER-ДИАГРАММА")
add_heading(doc, "4.1 ER-диаграмма", 2)
add_figure(doc, ROOT / "docs" / "polyclinic_erd.png", "2-сурет. Поликлиника деректер моделінің Crow’s Foot диаграммасы", width=9.75)

portrait = doc.add_section(WD_SECTION.NEW_PAGE)
portrait.orientation = WD_ORIENT.PORTRAIT
portrait.page_width = Inches(8.5)
portrait.page_height = Inches(11)
portrait.top_margin = Inches(1)
portrait.bottom_margin = Inches(1)
portrait.left_margin = Inches(1)
portrait.right_margin = Inches(1)
portrait.different_first_page_header_footer = False
apply_section_furniture(portrait)

add_heading(doc, "4.2 Қабылдау күйлері", 2)
add_table(
    doc,
    ["SQL мәні", "Қазақша атауы", "Қолданылуы"],
    [
        ("scheduled", "Жоспарланған", "Пациент жазылды, дәрігер әлі растаған жоқ"),
        ("confirmed", "Расталған", "Дәрігер қабылдауды растады"),
        ("completed", "Аяқталған", "Қабылдау өткізілді"),
        ("cancelled", "Болдырылмаған", "Пациент, дәрігер немесе бас дәрігер болдырмады"),
        ("no_show", "Келмеді", "Пациент белгіленген уақытта келмеді"),
    ],
    [1900, 2100, 5360],
)

add_heading(doc, "5. Веб-қосымшаның негізгі сценарийлері", 1)
add_heading(doc, "5.1 Бас дәрігер кабинеті", 2)
add_body(doc, "Бас дәрігер панелі пациент, дәрігер және қызметкер санын, сондай-ақ бүгінгі қабылдауларды көрсетеді. Мәзірден қызметкерлер, пациенттер, бөлімдер, палаталар, барлық қабылдаулар және есептер ашылады.")
add_figure(doc, SCREENSHOTS / "02_admin_dashboard.png", "3-сурет. Бас дәрігердің басқару панелі")
add_figure(doc, SCREENSHOTS / "03_employees.png", "4-сурет. Қызметкерлер тізімі және белсенділік күйі")

add_heading(doc, "5.2 Дәрігер кабинеті", 2)
add_body(doc, "Дәрігер тек doctor_id арқылы өзіне тиесілі қабылдауларды көреді. Белсенді жазбаны растауға, аяқтауға, no_show күйіне ауыстыруға, болдырмауға немесе бос уақытқа көшіруге болады.")
add_figure(doc, SCREENSHOTS / "06_doctor_appointments.png", "5-сурет. Дәрігердің қабылдау кестесі")

add_heading(doc, "5.3 Пациент кабинеті", 2)
add_body(doc, "Пациент мамандық пен күнді таңдайды. Жүйе 09:00–16:00 аралығындағы жұмыс слоттарын тексеріп, тек бос уақыттарды көрсетеді. Жазылу кезінде шағым енгізіліп, appointments және appointment_history кестелеріне бір транзакцияда жазылады.")
add_figure(doc, SCREENSHOTS / "05_booking_dialog.png", "6-сурет. Дәрігердің бос уақытына жазылу диалогы")
add_figure(doc, SCREENSHOTS / "04_patient_mobile.png", "7-сурет. Пациент кабинетінің mobile көрінісі", width=2.8)

add_heading(doc, "6. Қауіпсіздік және деректер тұтастығы", 1)
add_bullets(
    doc,
    [
        "құпиясөздер ашық мәтінмен емес, scrypt хэші түрінде сақталады;",
        "әрбір POST форма CSRF токенімен қорғалады;",
        "SQL сұраныстары параметрленген, пайдаланушы мәтіні SQL коды ретінде орындалмайды;",
        "рөлдік декораторлар рұқсатсыз маршрутқа 403 жауабын қайтарады;",
        "UNIQUE (doctor_id, appointment_date) бір уақыттағы қайталама жазылуды тоқтатады;",
        "CHECK шектеулері рөл, қабылдау күйі, палата түрі және төсек санының доменін қорғайды;",
        "өзгерістер транзакция ішінде орындалып, appointment_history кестесіне тіркеледі.",
    ],
)

add_heading(doc, "7. Тестілеу нәтижелері", 1)
add_table(
    doc,
    ["№", "Тест сценарийі", "Күтілетін нәтиже", "Нәтиже"],
    [
        ("1", "Login бетінің ашылуы", "HTTP 200 және форма көрінеді", "Өтті"),
        ("2", "Бас дәрігер admin беттерін ашады", "6 басқару беті HTTP 200", "Өтті"),
        ("3", "Дәрігер admin бөліміне кіреді", "HTTP 403", "Өтті"),
        ("4", "Пациент дәрігер бөліміне кіреді", "HTTP 403", "Өтті"),
        ("5", "Қабылдауды растау және ауыстыру", "Күй/уақыт өзгереді, 2 history жазбасы", "Өтті"),
    ],
    [600, 3100, 4200, 1460],
)
add_body(doc, "Автоматты тесттер саны: 5. Орындау уақыты: шамамен 0,9 секунд. Браузерлік тексеруде 1440×900 және 390×844 viewport қолданылды; көлденең overflow және JavaScript console қатесі табылған жоқ.")

add_heading(doc, "8. Іске қосу тәртібі", 1)
add_steps(
    doc,
    [
        "SQL Server Express және ODBC Driver 18 орнатылғанын тексеру.",
        "polyclinic_webapp бумасындағы run_polyclinic.bat файлын іске қосу.",
        "Скрипт polyclinic_db миграциясын idempotent түрде орындайды.",
        "Браузерде http://127.0.0.1:5050 адресін ашу.",
        "basdariger, dariger немесе pacient демонстрациялық аккаунтымен кіру.",
    ],
)
add_table(
    doc,
    ["Рөл", "Логин", "Құпиясөз"],
    [
        ("Бас дәрігер", "basdariger", "Admin123!"),
        ("Дәрігер", "dariger", "Doctor123!"),
        ("Пациент", "pacient", "Patient123!"),
    ],
    [3000, 3000, 3360],
)

add_heading(doc, "Қорытынды", 1)
add_body(doc, "Жоба нәтижесінде қолданыстағы SQL Server базасымен байланысқан жұмыс істейтін медициналық веб-жүйе құрылды. Рөлдік кабинеттер, қабылдауды басқару, бөлімдер, қызметкерлер, палаталар, пациенттер, аудит тарихы және есептер іске асырылды. База миграциясы бірнеше рет қауіпсіз орындалады және бастапқы деректерді жоймайды.")
add_body(doc, "Миграция алдында polyclinic_db_before_webapp_20260719.bak резервтік көшірмесі жасалып, RESTORE VERIFYONLY командасымен тексерілді.")

doc.core_properties.title = "Поликлиника медициналық ақпараттық жүйесі"
doc.core_properties.subject = "SQL Server және Python Flask оқу жобасының есебі"
doc.core_properties.author = "Eduser Online"
doc.core_properties.keywords = "поликлиника, SQL Server, Flask, деректер базасы"
doc.save(OUT)
print("report_created.docx")
