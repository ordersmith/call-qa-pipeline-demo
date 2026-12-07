# -*- coding: utf-8 -*-
"""Списки основ фамилий, инициалов и профилей для операторов контакт-центра."""


SUR_STEMS = [
    "Vetrov", "Krasnov", "Soloviev", "Gavrilov", "Lebedev", "Sorokin",
    "Zimin", "Frolov", "Belov", "Tikhonov", "Maksimov", "Nikitin",
    "Zharov", "Ermolaev", "Kudryavtsev", "Pankratov", "Rybakov", "Sveshnikov",
    "Tsvetkov", "Uspensky", "Filippov", "Kholodov", "Chernov", "Shirokov",
    "Elistratov", "Yudin", "Varlamov", "Gordeev", "Dementiev", "Zhuravlev",
    "Ivlev", "Klyuev", "Larionov", "Melentiev", "Nekrasov", "Ozerov",
    "Prokhorov", "Rudnev", "Severov", "Titerov",
]


INITIALS = [
    "A", "B", "V", "G", "D", "E", "F", "I", "K", "L", "M", "N", "O", "P",
    "R", "S", "T", "U", "Y", "Z",
]


SUR_RU = [
    "Ветров", "Краснов", "Соловьёв", "Гаврилов", "Лебедев", "Сорокин",
    "Зимин", "Фролов", "Белов", "Тихонов", "Максимов", "Никитин",
    "Жаров", "Ермолаев", "Кудрявцев", "Панкратов", "Рыбаков", "Свешников",
    "Цветков", "Успенский", "Филиппов", "Холодов", "Чернов", "Широков",
    "Елистратов", "Юдин", "Варламов", "Гордеев", "Дементьев", "Журавлёв",
    "Ивлев", "Клюев", "Ларионов", "Мелентьев", "Некрасов", "Озеров",
    "Прохоров", "Руднев", "Северов", "Титеров",
]


PROFILES = [
    "оператор продаж",
    "оператор поддержки",
    "старший оператор",
    "стажёр",
]


PROFILE_WEIGHTS = [0.40, 0.35, 0.15, 0.10]


def make_operators(rng, count: int, excluded_logins=()) -> list:
    """Собирает заданное число уникальных логинов и назначает профили с весами."""
    excluded = set(excluded_logins)
    used = set()
    out = []
    i = 0
    while len(out) < count:
        stem = SUR_STEMS[i % len(SUR_STEMS)]
        ru = SUR_RU[i % len(SUR_RU)]
        a = INITIALS[rng.randrange(len(INITIALS))]
        b = INITIALS[rng.randrange(len(INITIALS))]
        login = f"{stem}{a}{b}"
        i += 1
        if login in used or login in excluded:
            continue
        used.add(login)

        r = rng.random()
        acc = 0.0
        profile = PROFILES[-1]
        for prof, w in zip(PROFILES, PROFILE_WEIGHTS):
            acc += w
            if r <= acc:
                profile = prof
                break
        out.append({"name": f"{ru} {a}. {b}.", "login": login, "profile": profile})
    return out
