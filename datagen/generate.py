# -*- coding: utf-8 -*-
"""
generate.py — сборка мира данных: склад звонков, справочник, листы,
выполненные аудиты, накопительная таблица (история), фикстуры хозяйства.

Всё детерминировано (seed из конфига). Активы пишутся атомарно и только при
изменении содержимого: повторная сборка не трогает неизменённые файлы.

Мир:
    - склад звонков datagen/warehouse.db: таблицы calls (октябрь + ноябрь 2026) и orders;
    - справочник филиалов datagen/assets/dictionary_branches.xlsx (11 из 12 филиалов);
    - выполненные аудиты datagen/assets/completed_audits.xlsx (~300 строк);
    - листы-эталон datagen/assets/qa_board.xlsx (3 листа, включая ломаный);
    - история накопительной таблицы datagen/assets/audit_ledger_seed.xlsx;
    - фикстуры хозяйства datagen/assets/housekeeping/.
"""

import os
import io
import random
import datetime as dt
import sqlite3

import pandas as pd
from openpyxl import Workbook

from datagen.names import make_operators
from datagen.categories import CATEGORIES, NOT_FOUND, trigger_for

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
ASSETS = os.path.join(ROOT, "datagen", "assets")

# служебный вызов: результаты пишем колонками C..O
BOARD_HEADERS = [
    "№", "Дата", "Логин аудитора", "ID звонка", "Категория нарушения",
    "Триггер выявлен", "Вид присутствия", "Триггер", "Контекст триггера",
    "Комментарий", "Техническое срабатывание", "Слово, созвучное с триггером",
    "Тайм-код триггера", "Сторона триггера", "Наличие транскрипции",
]

# накопительная таблица (должна совпадать с reports.ledger.LEDGER_COLUMNS)
LEDGER_COLUMNS = [
    "№", "Дата аудита", "Логин аудитора", "ID звонка", "Категория нарушения",
    "Триггер выявлен", "Вид присутствия", "Триггер", "Контекст триггера",
    "Комментарий", "Техническое срабатывание", "Слово, созвучное с триггером",
    "Тайм-код триггера", "Сторона триггера", "Дата заказа",
]

ROSTER = ["PetrovaIM", "SidorovPK", "KuznetsovaAV", "OrlovDN", "BelyaevaES"]

# филиалы: (город, отчётное имя, тип, новый_филиал)
BRANCHES = [
    ("Казань",    "Казань-Центр",    "флагман",  False),
    ("Тверь",     "Тверь-Север",     "стандарт", False),
    ("Тула",      "Тула-Пром",       "стандарт", False),
    ("Рязань",    "Рязань-Юг",       "стандарт", False),
    ("Липецк",    "Липецк-Октябрь",  "стандарт", False),
    ("Смоленск",  "Смоленск-Центр",  "флагман",  False),
    ("Калуга",    "Калуга-Анненки",  "стандарт", False),
    ("Владимир",  "Владимир-Север",  "стандарт", False),
    ("Ярославль", "Ярославль-Центр", "флагман",  False),
    ("Кострома",  "Кострома-Депо",   "стандарт", False),
    ("Иваново",   "Иваново-Центр",   "стандарт", False),
    ("Сургут",    "",                "стандарт", True),   # новый филиал: конца ноября в справочнике нет
]

# горячие группы: 3 филиала x 2 категории — получают основную массу детекций
HOT_BRANCHES = ["Тула", "Рязань", "Липецк"]
HOT_CATEGORIES = ["Некорректное удержание (hold)", "Обещание, которого нет в регламенте"]
HOT_CALLS_PER_GROUP = 170

STATUS_OK = "Завершен"
STATUS_BAD = ["Пропущен", "Сбой соединения"]

SEED = 2026
CALLS_NOV = 9000
CALLS_OCT = 2000

# закладки: идентификаторы звонков (низкие = ранний ноябрь)
W1_ID, W2_ID, W3_ID, W4_ID, W5_ID, W6_ID = 200010, 200020, 200030, 200040, 200050, 200060


def _workdays(year: int, month: int) -> list:
    days = []
    d = dt.date(year, month, 1)
    while d.month == month:
        if d.weekday() < 5:
            days.append(d)
        d += dt.timedelta(days=1)
    return days


def _slot_trigger(rng, category):
    """1-2 триггера слота; часть срабатываний — по служебным фразам."""
    ex = category == "Некорректное удержание (hold)" and rng.random() < 0.25
    return trigger_for(rng, category, excluded=ex)


def _detect_slots(rng, categories_override=None):
    """1-3 заполненных слота; возвращает список пар (категория, триггер)."""
    if categories_override:
        cats = list(categories_override)
    else:
        cats = rng.sample(CATEGORIES, rng.choice([1, 1, 2, 3]))
    pairs = []
    for c in cats:
        pairs.append((c, _slot_trigger(rng, c)))
    return pairs


def _empty_slots():
    return [("", "")] * 10


def _apply_slots(slots):
    """Список 10 слотов: заполненные пары + пустые."""
    filled = list(slots) + _empty_slots()
    return filled[:10]


def build_world(seed=SEED, calls_nov=CALLS_NOV, calls_oct=CALLS_OCT):
    """Собирает весь мир в памяти. Возвращает словарь с таблицами и активами."""
    rng = random.Random(seed)

    branches = BRANCHES
    branch_names = [b[0] for b in branches]
    old_branches = [b[0] for b in branches if not b[3]]
    hot = [b for b in HOT_BRANCHES]

    operators = make_operators(rng, 90, excluded_logins=ROSTER)
    senior_ops = [o for o in operators if o["profile"] != "стажёр"]

    calls = []   # dicts со всеми полями строки склада
    next_id = [100000, 200000]   # октябрь, ноябрь

    def add_call(day, hour, minute, operator, branch, status, slots):
        call_id = next_id[0 if day.month == 10 else 1]
        next_id[day.month == 11] += 1
        rec = {
            "call_id": call_id,
            "branch": branch,
            "operator_name": operator["name"],
            "operator_login": operator["login"],
            "operator_profile": operator["profile"],
            "call_datetime": day.strftime("%Y-%m-%d") + f" {hour:02d}:{minute:02d}:00",
            "call_status": status,
            "slots": slots,
        }
        calls.append(rec)
        return rec

    # ---- октябрь 2026: история (~10% звонков с детекциями)
    oct_days = _workdays(2026, 10)
    oct_detect = []
    per_day = calls_oct // len(oct_days)
    for day in oct_days:
        for _ in range(per_day):
            op = operators[rng.randrange(len(operators))]
            br = old_branches[rng.randrange(len(old_branches))]
            detect = rng.random() < 0.10
            if detect:
                slots = _detect_slots(rng)
                rec = add_call(day, rng.randrange(9, 21), rng.randrange(60), op, br, STATUS_OK, slots)
                oct_detect.append(rec)
            else:
                add_call(day, rng.randrange(9, 21), rng.randrange(60), op, br, STATUS_OK, [])

    # ---- ноябрь 2026: отчётный месяц
    nov_days = _workdays(2026, 11)
    per_day = calls_nov // len(nov_days)   # ~428

    # горячие группы: детекции в основном сюда
    hot_plan = []
    for br in hot:
        for cat in HOT_CATEGORIES:
            hot_plan += [(br, cat)] * HOT_CALLS_PER_GROUP
    rng.shuffle(hot_plan)

    # холодные детекции: остальное + запас на закладки и служебные фразы
    cold_target = len(nov_days) * per_day // 8   # ~12% от месяца, минус горячие
    cold_plan = []
    for _ in range(cold_target):
        br = old_branches[rng.randrange(len(old_branches))]
        cat = CATEGORIES[rng.randrange(len(CATEGORIES))]
        cold_plan.append((br, cat))

    # индекс горячих групп
    hot_set = set(hot_plan)

    bi = 0
    ci = 0
    booked = set()
    for day in nov_days:
        for k in range(per_day):
            if bi < len(hot_plan) and (day.day + k) % 3 != 0:
                br, cat = hot_plan[bi]; bi += 1
                extra = cat if rng.random() < 0.5 else CATEGORIES[rng.randrange(len(CATEGORIES))]
                slots = _detect_slots(rng, [cat] if extra == cat else [cat, extra])
            elif ci < len(cold_plan):
                br, cat = cold_plan[ci]; ci += 1
                slots = _detect_slots(rng, [cat])
            else:
                br = branch_names[rng.randrange(len(branch_names))]
                slots = []
            op = operators[rng.randrange(len(operators))]
            br_name = br if isinstance(br, str) else br
            status = STATUS_OK if rng.random() < 0.97 else STATUS_BAD[rng.randrange(2)]
            if slots and rng.random() < 0.04:
                status = STATUS_BAD[rng.randrange(2)]   # детекция на незавершённом звонке
            add_call(day, rng.randrange(9, 21), rng.randrange(60), op, br_name, status, slots)

    # ---- закладки W-1..W-6 (низкие call_id = ранний ноябрь)
    by_id = {c["call_id"]: c for c in calls}
    nov_first = nov_days[0]

    def ensure_bookmark(call_id, branch, profile=None, slots=None):
        rec = by_id[call_id]
        if profile is None:
            op = next(o for o in senior_ops if o["profile"] != "стажёр")
        else:
            op = next(o for o in operators if o["profile"] == profile)
        rec.update({
            "branch": branch,
            "operator_name": op["name"],
            "operator_login": op["login"],
            "operator_profile": op["profile"],
            "call_status": STATUS_OK,
            "slots": slots,
        })
        return rec

    # W-1: новый филиал, 3 разные категории
    ensure_bookmark(W1_ID, "Сургут", slots=_detect_slots(rng, rng.sample(CATEGORIES, 3)))
    # W-2: дубликат категории в двух слотах
    cat2 = CATEGORIES[0]
    ensure_bookmark(W2_ID, "Тверь", slots=[(cat2, _slot_trigger(rng, cat2))] * 2)
    # W-3: стажёр с детекцией
    ensure_bookmark(W3_ID, "Тула", profile="стажёр",
                    slots=_detect_slots(rng, [CATEGORIES[3]]))
    # W-4: «Триггеры в записи не найдены»
    ensure_bookmark(W4_ID, "Калуга", slots=[(NOT_FOUND, "")])
    # W-5: ключ уйдёт в файл выполненных аудитов
    w5 = ensure_bookmark(W5_ID, "Владимир", slots=_detect_slots(rng, [CATEGORIES[8]]))
    # W-6: ключ уйдёт в лист «в работе»
    w6 = ensure_bookmark(W6_ID, "Ярославль", slots=_detect_slots(rng, [CATEGORIES[6]]))

    # ---- заказы: по одному на звонок, дата заказа не позже даты звонка
    orders = []
    oid = 500000
    for c in calls:
        d = dt.date.fromisoformat(c["call_datetime"][:10]) - dt.timedelta(days=rng.randrange(0, 4))
        orders.append({"order_id": oid, "call_id": c["call_id"], "order_date": d.isoformat()})
        oid += 1

    # ---- выборка строк для активов
    nov_completed_detect = [
        c for c in calls
        if c["call_id"] >= 200000 and c["call_status"] == STATUS_OK and c["slots"]
        and c["operator_profile"] != "стажёр"
        and all(t != NOT_FOUND for _, t in c["slots"])
    ]

    # выполненные аудиты: ~300 строк октябрьских ключей + закладка W-5
    completed_rows = []
    for c in oct_detect[:299]:
        for cat, trg in c["slots"][:1]:
            completed_rows.append({"ID звонка": c["call_id"], "Категория нарушения": cat,
                                   "Триггер": trg})
    w5_key = {"ID звонка": w5["call_id"], "Категория нарушения": w5["slots"][0][0],
              "Триггер": w5["slots"][0][1]}
    completed_rows.append(w5_key)

    # листы «в работе»: октябрьский лист 60 строк, ноябрьский 60 строк (включая W-6)
    oct_sheet = [c for c in oct_detect if c["call_status"] == STATUS_OK][:60]
    nov_sheet_pool = [
        c for c in nov_completed_detect
        if c["call_id"] not in {W1_ID, W2_ID, W3_ID, W4_ID, W5_ID, W6_ID}
    ]
    nov_sheet = nov_sheet_pool[:59] + [w6]
    rng.shuffle(nov_sheet)

    # история накопительной таблицы: три закрытые недели
    seed_rows = _build_ledger_seed(rng, calls, orders)

    world = {
        "branches": branches,
        "operators": operators,
        "roster": ROSTER,
        "calls": calls,
        "orders": orders,
        "completed_rows": completed_rows,
        "oct_sheet": oct_sheet,
        "nov_sheet": nov_sheet,
        "w5_key": (w5["call_id"], w5["slots"][0][0]),
        "w6_key": (w6["call_id"], w6["slots"][0][0]),
        "seed_rows": seed_rows,
        "bookmarks": {
            "W-1": W1_ID, "W-2": W2_ID, "W-3": W3_ID,
            "W-4": W4_ID, "W-5": w5["call_id"], "W-6": w6["call_id"],
        },
    }
    return world


def _build_ledger_seed(rng, calls, orders):
    """История накопительной таблицы: недели 26.10–30.10, 02.11–06.11, 16.11–20.11."""
    order_by_call = {o["call_id"]: o for o in orders}
    weeks = [
        ("2026-10-26", "2026-10-30"),
        ("2026-11-02", "2026-11-06"),
        ("2026-11-16", "2026-11-20"),
    ]
    rows = []
    counter = 1
    pool = [c for c in calls if c["slots"] and c["call_status"] == STATUS_OK
            and c["operator_profile"] != "стажёр"]
    rng.shuffle(pool)
    pi = 0
    for week_from, week_to in weeks:
        d0 = dt.date.fromisoformat(week_from)
        made = 0
        while made < 100 and pi < len(pool):
            c = pool[pi]; pi += 1
            call_day = dt.date.fromisoformat(c["call_datetime"][:10])
            lo = max(d0, call_day - dt.timedelta(days=14))
            hi = dt.date.fromisoformat(week_to)
            if lo > hi:
                continue
            audit_day = lo + dt.timedelta(days=rng.randrange((hi - lo).days + 1))
            if audit_day.weekday() >= 5:
                audit_day -= dt.timedelta(days=audit_day.weekday() - 4)
            # часть звонков проверена по двум категориям — две строки с одним ID
            n_slots = 1 + (1 if rng.random() < 0.18 and len(c["slots"]) > 1 else 0)
            for cat, trg in c["slots"][:n_slots]:
                yes = rng.random() < 0.8
                row = {
                    "№": counter,
                    "Дата аудита": audit_day.isoformat(),
                    "Логин аудитора": ROSTER[counter % len(ROSTER)],
                    "ID звонка": c["call_id"],
                    "Категория нарушения": cat,
                    "Триггер выявлен": "Да" if yes else "Нет",
                    "Вид присутствия": "Полный" if rng.random() < 0.7 else "Частичный",
                    "Триггер": trg,
                    "Контекст триггера": "Да" if rng.random() < 0.6 else "Нет",
                    "Комментарий": "",
                    "Техническое срабатывание": "верно" if rng.random() < 0.85 else "неверно",
                    "Слово, созвучное с триггером": "",
                    "Тайм-код триггера": f"{rng.randrange(0, 12):02d}:{rng.randrange(60):02d}",
                    "Сторона триггера": "оператор" if rng.random() < 0.6 else "клиент",
                    "Дата заказа": order_by_call[c["call_id"]]["order_date"],
                }
                counter += 1
                rows.append(row)
                made += 1
    return rows


# ---------------------------------------------------------------- запись активов
def _calls_frame(calls):
    """Плоский датафрейм склада: слоты развёрнуты в check_type_1..10 / check_trigger_1..10."""
    rows = []
    for c in calls:
        rec = {k: v for k, v in c.items() if k != "slots"}
        slots = _apply_slots(c["slots"])
        for i, (cat, trg) in enumerate(slots, 1):
            rec[f"check_type_{i}"] = cat
            rec[f"check_trigger_{i}"] = trg
        rows.append(rec)
    df = pd.DataFrame(rows)
    cols = ["call_id", "branch", "operator_name", "operator_login", "operator_profile",
            "call_datetime", "call_status"] + \
           [f"check_type_{i}" for i in range(1, 11)] + [f"check_trigger_{i}" for i in range(1, 11)]
    return df[cols].sort_values("call_id").reset_index(drop=True)


def _board_quirks(kind):
    """Заголовки листов с «особыми» различиями: регистр, лишние пробелы, ломаный якорь."""
    h = list(BOARD_HEADERS)
    if kind == "oct":
        h[2] = "логин  аудитора"
        h[3] = "ID звонка"
    elif kind == "nov":
        h[2] = "Логин  аудитора "
        h[3] = "id звонка"
    elif kind == "broken":
        h[2] = "Аудитор"
    return h


def _write_board(path, world, io_module):
    """Листы-эталон: «Задание от 07.10.2026», «Задание от 09.12.2026», «..._broken»."""
    wb = Workbook()
    wb.remove(wb.active)

    def fill(sheet, rows, kind):
        for i, h in enumerate(_board_quirks(kind), 1):
            sheet.cell(row=1, column=i, value=h)
        for n, c in enumerate(rows, 1):
            r = n + 1
            sheet.cell(row=r, column=1, value=n)
            sheet.cell(row=r, column=3, value=world["roster"][n % len(world["roster"])])
            sheet.cell(row=r, column=4, value=int(c["call_id"]))
            sheet.cell(row=r, column=5, value=c["slots"][0][0])

    ws1 = wb.create_sheet("Задание от 07.10.2026")
    fill(ws1, world["oct_sheet"], "oct")
    ws2 = wb.create_sheet("Задание от 09.12.2026")
    fill(ws2, world["nov_sheet"], "nov")
    ws3 = wb.create_sheet("Задание от 09.12.2026_broken")
    fill(ws3, world["nov_sheet"][:5], "broken")

    return io_module.save_workbook(wb, path)


def _write_dictionary(path, world, io_module):
    wb = Workbook()
    ws = wb.active
    ws.title = "branches"
    ws.append(["branch", "branch_report", "branch_type"])
    for name, report, typ, is_new in world["branches"]:
        if is_new:
            continue
        ws.append([name, report, typ])
    return io_module.save_workbook(wb, path)


def _write_completed(path, world, io_module):
    wb = Workbook()
    ws = wb.active
    ws.title = "выполнено"
    ws.append(["ID звонка", "Категория нарушения", "Триггер"])
    for row in world["completed_rows"]:
        ws.append([int(row["ID звонка"]), row["Категория нарушения"], row["Триггер"]])
    return io_module.save_workbook(wb, path)


def _write_ledger_seed(path, world, io_module):
    wb = Workbook()
    ws = wb.active
    ws.title = "ledger"
    ws.append(LEDGER_COLUMNS)
    for row in world["seed_rows"]:
        ws.append([row[c] for c in LEDGER_COLUMNS])
    return io_module.save_workbook(wb, path)


def _write_hk_fixtures(world, io_module, destination):
    """Фикстуры хозяйства: задание июня 2026 и датасет мая 2026 (BI-формат)."""
    os.makedirs(destination, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "задание"
    ws.append(["Логин аудитора", "ID звонка", "Категория нарушения"])
    rng = random.Random(world_seed() + 1)
    for i in range(30):
        ws.append([world["roster"][i % len(world["roster"])], 90000 + i,
                   CATEGORIES[i % len(CATEGORIES)]])
    p1 = os.path.join(destination, "qa_task_15_06_2026.xlsx")
    io_module.save_workbook(wb, p1)

    # датасет мая 2026: BI-формат, с кавычками, запятыми и пустыми ячейками
    rng = random.Random(world_seed() + 2)
    op_names = [o["name"] for o in world["operators"]]
    brs = [(b[0], b[1], b[2]) for b in world["branches"] if not b[3]]
    bi_cols = (["Дата/время звонка", "ID звонка", "Тип филиала", "Филиал", "Филиал_Отчёт",
                "ФИО оператора", "Должность оператора"] +
               ["Тип нарушения", "Триггер нарушения"] +
               [f"Тип нарушения {i}" for i in range(1, 10)] +
               [f"Триггер нарушения {i}" for i in range(1, 10)])
    rows = []
    for i in range(2000):
        day = dt.date(2026, 5, 2) + dt.timedelta(days=rng.randrange(0, 27))
        while day.weekday() >= 5:
            day += dt.timedelta(days=1)
        br, rep, typ = brs[rng.randrange(len(brs))]
        rec = {
            "Дата/время звонка": f"{day.isoformat()} {rng.randrange(9, 21):02d}:{rng.randrange(60):02d}:00",
            "ID звонка": 700000 + i,
            "Тип филиала": typ,
            "Филиал": br,
            "Филиал_Отчёт": rep,
            "ФИО оператора": op_names[rng.randrange(len(op_names))],
            "Должность оператора": "оператор продаж",
        }
        slots = []
        if rng.random() < 0.12:
            n = rng.choice([1, 1, 2])
            for j, cat in enumerate(rng.sample(CATEGORIES, n)):
                slots.append((cat, trigger_for(rng, cat)))
        slots += [("", "")] * (10 - len(slots))
        for j, (cat, trg) in enumerate(slots):
            rec[bi_cols[7 + j * 2]] = cat
            rec[bi_cols[8 + j * 2]] = trg
        rows.append(rec)
    p2 = os.path.join(destination, "dataset_05_2026.csv")
    io_module.write_csv(pd.DataFrame(rows)[bi_cols], p2)
    return p1, p2


def _write_warehouse(path, world):
    """Склад звонков: SQLite (calls + orders). Пишется через временный файл."""
    df = _calls_frame(world["calls"])
    orders = world["orders"]
    tmp = path + ".building"
    if os.path.exists(tmp):
        os.remove(tmp)
    conn = sqlite3.connect(tmp)
    df.to_sql("calls", conn, index=False)
    pd.DataFrame(orders).to_sql("orders", conn, index=False)
    conn.commit()
    conn.close()
    with open(tmp, "rb") as f:
        data = f.read()
    from demo.stable_io import atomic_write_bytes
    changed = atomic_write_bytes(path, data)
    if os.path.exists(tmp):
        os.remove(tmp)
    return changed


def world_seed():
    from demo.config_default import DEFAULT_CONFIG
    return DEFAULT_CONFIG["datagen"]["seed"]


def generate(root=None):
    """Собирает все активы. Возвращает краткий отчёт о сборке."""
    import demo.stable_io as stable_io
    root = root or ROOT
    assets = os.path.join(root, "datagen", "assets")
    hk = os.path.join(assets, "housekeeping")
    os.makedirs(assets, exist_ok=True)
    os.makedirs(hk, exist_ok=True)

    seed = world_seed()
    world = build_world(seed=seed)

    report = {}
    report["warehouse"] = _write_warehouse(os.path.join(root, "datagen", "warehouse.db"), world)
    report["dictionary"] = _write_dictionary(os.path.join(assets, "dictionary_branches.xlsx"), world, stable_io)
    report["completed"] = _write_completed(os.path.join(assets, "completed_audits.xlsx"), world, stable_io)
    report["board"] = _write_board(os.path.join(assets, "qa_board.xlsx"), world, stable_io)
    report["ledger_seed"] = _write_ledger_seed(os.path.join(assets, "audit_ledger_seed.xlsx"), world, stable_io)
    _write_hk_fixtures(world, stable_io, hk)

    report["calls"] = len(world["calls"])
    report["orders"] = len(world["orders"])
    report["completed"] = len(world["completed_rows"])
    report["seed_rows"] = len(world["seed_rows"])
    return report


def main():
    from demo.progress import banner, ok, kv, num
    banner("ПОДГОТОВКА ДАННЫХ")
    rep = generate()
    kv("Звонков", num(rep["calls"]))
    kv("Заказов", num(rep["orders"]))
    kv("Выполненных аудитов", num(rep["completed"]))
    kv("Строк истории таблицы", num(rep["seed_rows"]))
    ok("Данные готовы: datagen/warehouse.db, datagen/assets/")


if __name__ == "__main__":
    main()
