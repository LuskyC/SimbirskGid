"""Сборка каталога Ульяновска в app/catalog/data/*.json и таблицы проверки catalog_check.csv.

Этап 0. Объекты и адреса реальные, собраны из открытых источников (ссылки в поле
sources). Что ещё не проверено вручную, перечислено в needs_check:
  - «координаты»: точки поставлены приблизительно по адресу, их нужно один раз
    уточнить вручную (открыть адрес на карте и переписать точку в таблицу);
  - «часы» и «цена»: взяты из источника, который мог устареть, или оценены.
Кафе пока заглушки (demo=true): свежих надёжных данных в открытом доступе мало,
их нужно собрать вручную по шаблону в catalog_check.csv.

Запуск: python -I scripts/build_catalog.py
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "app" / "catalog" / "data"
CHECKED = "2026-10-14"

SRC_TONKOSTI = "https://tonkosti.ru/Достопримечательности_Ульяновска"
SRC_RG = "https://rg.ru/post/ulianovsk-top-17-dostoprimechatelnostej-chto-posmotret-i-kuda-shodit.html"
SRC_KOMANDIROVKA = "https://www.komandirovka.ru/sights/ulyanovsk/"
SRC_101 = "https://101hotels.com/main/cities/ulyanovsk/center"
SRC_101_ALL = "https://101hotels.com/main/cities/ulyanovsk"
SRC_OOPT = "https://rg.ru/2019/12/20/reg-pfo/v-ulianovske-poiavilis-shest-osobo-ohraniaemyh-prirodnyh-territorij.html"
SRC_PUTEVKA = "https://www.putevka.com/hotels/russia/ulyanovsk/kafe"


def hours(days: list[int], open_: str | None, close: str | None) -> list[dict]:
    return [{"weekday": d, "open": open_ if d in days else None,
             "close": close if d in days else None} for d in range(7)]


EVERY_DAY = list(range(7))
TUE_SUN = [1, 2, 3, 4, 5, 6]
OUTDOOR = hours(EVERY_DAY, "06:00", "23:00")
MUSEUM = hours(TUE_SUN, "10:00", "18:00")
RESERVE = hours(TUE_SUN, "10:00", "17:00")  # музеи заповедника, по RUSSPASS «10:00–17:00»
AVIATION = [{"weekday": 0, "open": None, "close": None}] + \
    [{"weekday": d, "open": "10:00", "close": "17:00"} for d in (1, 2, 3, 4)] + \
    [{"weekday": d, "open": "10:00", "close": "16:00"} for d in (5, 6)]
AQUAPARK = hours(EVERY_DAY, "10:00", "22:00")
ALWAYS = hours(EVERY_DAY, "00:00", "23:59")


def price(adult: int, reduced: int | None = None, source: str | None = None, verified: bool = False) -> dict:
    return {"adult_rub": adult, "reduced_rub": reduced, "source_url": source,
            "checked_at": CHECKED if source else None, "verified": verified}


def place(id, title, zone, category, interests, address, lat, lon, hours_, price_, duration, rating,
          description, tip=None, accessible=False, needs=("координаты",), sources=(), **extra):
    return dict(id=id, title=title, zone=zone, category=category, interests=interests, address=address,
                lat=lat, lon=lon, hours=hours_, price=price_, duration_min=duration, rating=rating,
                description=description, tip=tip, accessible=accessible, demo=False,
                needs_check=list(needs), sources=list(sources), **extra)


# ---------------- Экскурсии с гидом и вечерние события (платные «впечатления»)
# Цены — с агрегаторов экскурсий на 18.10.2026, за группу (кроме аудиогида). Место сбора поставлено
# приблизительно: точное указывает гид при бронировании.
CHECKED_EXP = "2026-10-18"
SPUTNIK = "https://www.sputnik8.com/ru/ulyanovsk/activities/"
GUIDE_HOURS = hours(EVERY_DAY, "10:00", "19:00")
AFTERNOON_HOURS = hours(EVERY_DAY, "16:00", "20:00")
# Драмтеатр по афише октября 2026: вт, чт, пт в 18:00; ср, сб, вс в 17:00; пн выходной
THEATRE_HOURS = [{"weekday": 0, "open": None, "close": None}] + [
    {"weekday": d, "open": t, "close": c} for d, t, c in (
        (1, "18:00", "21:00"), (2, "17:00", "20:00"), (3, "18:00", "21:00"), (4, "18:00", "21:00"),
        (5, "17:00", "20:00"), (6, "17:00", "20:00"))]


def exp_price(amount: int, url: str) -> dict:
    return {"adult_rub": amount, "reduced_rub": None, "source_url": url, "checked_at": CHECKED_EXP,
            "verified": False}


def tour(id, title, sputnik_path, amount, group_max, duration, interests, description, lat, lon,
         address="место встречи уточняется у гида (центр города)", hours_=GUIDE_HOURS, rating=4.8, tip=None):
    url = SPUTNIK + sputnik_path
    return place(id, title, "center", "excursion", interests, address, lat, lon, hours_,
                 exp_price(amount, url), duration, rating, description, tip=tip,
                 needs=("координаты", "цена"), sources=(url,), price_per="group", group_max=group_max)


EXPERIENCES = [
    tour("tour-classic-ulyanovsk", "Экскурсия «Классический Ульяновск»",
         "43295-klassicheskiy-ulyanovsk-otkrytochnye-dostoprimechatelnosti-goroda", 4900, 10, 90,
         ["history", "architecture"], "Индивидуальная прогулка с гидом по «открыточным» местам города: Венец, "
         "площадь Ленина, Гончаровская улица. Хороший старт для первого знакомства с Ульяновском.",
         54.3166, 48.4026),
    tour("tour-neparadny-simbirsk", "Экскурсия «Непарадный Симбирск»", "42541-neparadnyy-simbirsk", 6500, 10, 120,
         ["history", "architecture"], "Тихие колоритные улочки старого Симбирска, деревянные дома и купеческие "
         "особняки в стороне от главных маршрутов.", 54.3205, 48.4070),
    tour("tour-audioguide", "Аудиогид «По улочкам Симбирска и проспектам Ульяновска»",
         "83362-po-ulochkam-simbirska-i-prospektam-ulyanovska-audiogid", 750, 5, 180, ["history", "architecture"],
         "Самостоятельная прогулка с аудиогидом в телефоне: главные места и малоизвестные факты. "
         "Можно начать в любое время.", 54.3166, 48.4026, address="старт у площади Ленина"),
    tour("tour-full-immersion", "Экскурсия «Пешком по Ульяновску: полное погружение»",
         "80864-peshkom-po-ulyanovsku-polnoe-pogruzhenie", 7500, 20, 180, ["history", "architecture", "volga_nature"],
         "Большая трёхчасовая прогулка по историческому центру и Венцу с видами на Волгу.", 54.3178, 48.4046),
    tour("tour-city-legends", "Экскурсия «Городские легенды старого Симбирска»",
         "47183-gorodskie-legendy-starogo-simbirska", 5750, 15, 120, ["history", "kids"],
         "Легенды и необычные истории старого города: от купеческих кладов до историй знаменитых симбирян.",
         54.3190, 48.4040),
    tour("tour-museum-quarter", "Экскурсия в Музейный квартал", "37068-peshehodnaya-ekskursiya-v-muzeynyy-kvartal",
         6150, 5, 120, ["history", "architecture"], "Прогулка с гидом по кварталу музея-заповедника "
         "«Родина В. И. Ленина»: улицы XIX века, усадьбы, быт Симбирска.", 54.3215, 48.4100),
    tour("tour-four-centuries-venets", "Экскурсия «Четыре века Волжского Венца»",
         "46036-chetyre-veka-volzhskogo-ventsa", 4500, 10, 60, ["history", "volga_nature"],
         "Часовая прогулка по Венцу: история высокого берега Волги от крепости XVII века до наших дней.",
         54.3178, 48.4046),
    tour("tour-architecture-treasures", "Экскурсия «Архитектурные сокровища Симбирска»",
         "80936-arhitekturnye-sokrovischa-simbirska", 5900, 10, 120, ["architecture"],
         "Модерн, классицизм и дерево: самые красивые здания центра и истории их владельцев.", 54.3160, 48.4010),
    tour("tour-mystic-simbirsk", "Вечерняя экскурсия «Мистический Симбирск»", "26537-misticheskiy-simbirsk",
         4000, 30, 120, ["history"], "Прогулка в сумерках: городские тайны, легенды о призраках и необычные "
         "места старого Симбирска.", 54.3172, 48.4035, hours_=AFTERNOON_HOURS),
    tour("tour-simbirka", "Экскурсия «По руслу реки Симбирки»", "78586-po-ruslu-reki-simbirki", 4100, 10, 120,
         ["history", "volga_nature"], "Маршрут вдоль исчезнувшей реки Симбирки: как она формировала город и что "
         "от неё осталось.", 54.3110, 48.3950),
    tour("tour-lost-podgorie", "Экскурсия «Утраченное Подгорье»",
         "45095-utrachennoe-podgorie-ili-progulka-po-sklonam-simbirskoy-gory", 9000, 5, 180,
         ["history", "volga_nature"], "Прогулка по склонам Симбирской горы к Волге: исчезнувшие улицы Подгорья "
         "и лучшие виды на реку. Нужна удобная обувь.", 54.3240, 48.4120),
    place("drama-theatre", "Ульяновский драматический театр им. И. А. Гончарова", "center", "theatre",
          ["history", "architecture"], "ул. Спасская, 12а", 54.3188, 48.4053, THEATRE_HOURS,
          {"adult_rub": 500, "reduced_rub": 500,
           "source_url": "https://afisha.yandex.ru/ulyanovsk/theatre/places/dramaticheskii-teatr-im-goncharova",
           "checked_at": CHECKED_EXP, "verified": False},
          180, 4.8, "Один из старейших театров Поволжья. Вечерний спектакль хорошо завершает день: билеты "
          "по афише октября 2026 года от 200 до 600 ₽, лучшие места дороже.",
          tip="Выберите спектакль в афише театра и купите билеты заранее: на выходные их разбирают.",
          needs=("координаты", "цена"),
          sources=("https://afisha.yandex.ru/ulyanovsk/theatre/places/dramaticheskii-teatr-im-goncharova",),
          slot="evening"),
]


FREE = price(0, 0)
EST = ("координаты", "цена", "часы")  # цена и часы оценены по типовым для музеев города

PLACES = [
    # ---------------- Венец и исторический центр (правый берег)
    place("novy-venets", "Бульвар Новый Венец и памятник букве «Ё»", "center", "nature",
          ["volga_nature", "architecture", "kids", "history"], "бульвар Новый Венец", 54.3178, 48.4046,
          OUTDOOR, FREE, 60, 4.8,
          "Главная прогулочная улица города на высоком правом берегу: панорама Волги и Императорского моста, "
          "фонтаны и памятники. Памятник букве «Ё» (2005) стоит у областной научной библиотеки: буква "
          "повторяет ту, что впервые напечатал Н. М. Карамзин в альманахе «Аониды» в 1797 году.",
          "Лучший свет для фото вечером, на закате над Волгой.", accessible=True, sources=[SRC_RG]),
    place("lenin-memorial", "Ленинский мемориал", "center", "museum", ["history", "architecture"],
          "площадь 100-летия со дня рождения В. И. Ленина, 1", 54.3156, 48.4040, MUSEUM, price(200, 100), 60, 4.5,
          "Мемориальный комплекс, построенный к 100-летию со дня рождения Ленина, образец советского модернизма.",
          "Экспозиция на реконструкции (по данным на июнь 2026): работают концертный зал и часть павильонов.",
          accessible=True, needs=EST, sources=[SRC_RG]),
    place("goncharov-center", "Историко-мемориальный центр-музей И. А. Гончарова", "center", "museum",
          ["history"], "ул. Гончарова, 20/134", 54.3166, 48.3990, MUSEUM,
          price(60, 20, "https://tonkosti.ru/Историко-мемориальный_центр-музей_И._А._Гончарова"), 60, 4.7,
          "Музей в купеческом доме XVIII века, где родился писатель Иван Гончаров: личные вещи, рукописи, письма. "
          "Отдельные экспозиции о симбирских городских часах и подвале купеческого дома XIX века.",
          "Понедельник выходной, в первый вторник месяца санитарный день.", sources=[SRC_RG]),
    place("oblomov-sofa", "Памятник дивану Обломова", "center", "monument", ["history", "kids"],
          "ул. Гончарова", 54.3160, 48.3988, OUTDOOR, FREE, 15, 4.5,
          "Городская скульптура в честь дивана из романа Гончарова «Обломов», установлена в 2005 году.",
          accessible=True, sources=[SRC_TONKOSTI]),
    place("goncharov-monument", "Памятник И. А. Гончарову", "center", "monument", ["history"],
          "сквер Гончарова, ул. Гончарова", 54.3171, 48.3993, OUTDOOR, FREE, 10, 4.5,
          "Памятник писателю в сквере его имени на главной улице старого Симбирска.",
          accessible=True, sources=[SRC_KOMANDIROVKA]),
    place("kraeved-museum", "Краеведческий музей им. И. А. Гончарова", "center", "museum", ["history", "kids"],
          "бульвар Новый Венец, 3/4", 54.3168, 48.4050, MUSEUM,
          price(60, 30, "https://tonkosti.ru/Краеведческий_музей_Ульяновска"), 90, 4.6,
          "Один из старейших музеев Поволжья (открыт в 1895 году): природа и история Симбирского края.",
          "Дети до 16 лет бесплатно (по данным источника). Во 2-й и 4-й четверг месяца музей работает 12:00–20:00.",
          needs=("координаты", "цена"), sources=[SRC_TONKOSTI]),
    place("art-museum", "Областной художественный музей", "center", "museum", ["architecture", "history"],
          "бульвар Новый Венец, 3/4", 54.3170, 48.4053, MUSEUM, price(150, 80), 90, 4.7,
          "Одно из старейших художественных собраний Поволжья: русская и западноевропейская живопись XVIII–XX веков, "
          "в том числе «Вечер на море» И. К. Айвазовского (1871).", needs=EST, sources=[SRC_RG]),
    place("lenin-house", "Дом-музей В. И. Ленина", "center", "museum", ["history"],
          "ул. Ленина, 70", 54.3233, 48.4058, RESERVE, price(150, 80), 45, 4.6,
          "Дом, где семья Ульяновых жила в 1878–1887 годах. Объект культурного наследия федерального значения.",
          needs=EST, sources=[SRC_RG]),
    place("rodina-quarter", "Квартал музея-заповедника «Родина В. И. Ленина»", "center", "architecture",
          ["history", "architecture"], "ул. Ленина (квартал от ул. Ленина, 43 до 100)", 54.3225, 48.4055,
          OUTDOOR, FREE, 45, 4.7,
          "Сохранённый квартал деревянной и каменной застройки XIX — начала XX века площадью около 44 га: "
          "в заповедник входят 17 музеев, два выставочных зала и детский музейный центр.",
          "Удобно пройти пешком по улице Ленина и зайти в 1–2 небольших музея по пути.",
          accessible=True, sources=[SRC_RG]),
    place("fire-museum", "Музей «Пожарная охрана Симбирска-Ульяновска»", "center", "museum", ["history", "kids"],
          "ул. Ленина, 43", 54.3195, 48.4045, RESERVE, price(100, 50), 40, 4.6,
          "Музей в отреставрированном здании пожарного обоза 1874 года, входит в музей-заповедник.",
          needs=EST, sources=[SRC_RG, SRC_TONKOSTI]),
    place("post-museum", "Музей «Почтовое дело Симбирска-Ульяновска»", "center", "museum", ["history", "kids"],
          "ул. Ленина, 50А", 54.3203, 48.4040, RESERVE, price(100, 50), 40, 4.6,
          "История почты края со второй половины XVII века; можно попробовать писать гусиным пером.",
          needs=EST, sources=[SRC_RG, SRC_TONKOSTI]),
    place("merchants-museum", "Музей «Симбирское купечество»", "center", "museum", ["history", "food"],
          "ул. Ленина, 75А", 54.3228, 48.4062, RESERVE, price(150, 80), 45, 4.7,
          "Музей в бывшей лавке купцов Жарковых о быте и традициях купечества; есть интерактивные "
          "чайные программы «Чай да сахар».", needs=EST, sources=[SRC_RG, SRC_TONKOSTI]),
    place("shop-museum", "Музей «Мелочная лавка»", "center", "museum", ["history", "kids"],
          "ул. Ленина, 76", 54.3231, 48.4052, RESERVE, price(100, 50), 30, 4.6,
          "Воссозданный небольшой купеческий магазин второй половины XIX века.",
          needs=EST, sources=[SRC_TONKOSTI]),
    place("town-life-museum", "Музей-усадьба городского быта", "center", "museum", ["history", "architecture"],
          "ул. Ленина, 90", 54.3245, 48.4066, RESERVE, price(150, 80), 45, 4.6,
          "Быт горожан конца XIX — начала XX века во флигеле городской усадьбы.",
          needs=EST, sources=[SRC_TONKOSTI]),
    place("photo-museum", "Музей «Симбирская фотография»", "center", "museum", ["history", "architecture", "kids"],
          "ул. Энгельса, 1Б", 54.3238, 48.4045, RESERVE, price(150, 80), 45, 4.7,
          "Музей в деревянном здании в стиле модерн, где в 1904 году открылось первое фотоателье Симбирска; "
          "работает старинный фотопавильон с костюмами эпохи.", needs=EST, sources=[SRC_RG, SRC_TONKOSTI]),
    place("lutheran-church", "Евангелическо-лютеранская церковь Св. Марии", "center", "architecture",
          ["architecture", "history"], "ул. Ленина, 100/22", 54.3257, 48.4072, OUTDOOR, FREE, 15, 4.4,
          "Одна из первых кирх города, 1847 год. Осмотр снаружи.", sources=[SRC_TONKOSTI]),
    place("gymnasium-museum", "Музей «Симбирская классическая гимназия»", "center", "museum", ["history", "kids"],
          "ул. Спасская, 18", 54.3142, 48.4016, MUSEUM, price(150, 80), 60, 4.6,
          "Воссозданная обстановка классической гимназии XIX века.", needs=EST, sources=[SRC_TONKOSTI]),
    place("yazykov-house", "Литературный музей «Дом Языковых»", "center", "museum", ["history", "architecture"],
          "ул. Спасская, 22", 54.3141, 48.4004, MUSEUM, price(150, 80), 45, 4.6,
          "Дворянская усадьба в стиле классицизма, связанная с поэтом Николаем Языковым.",
          needs=EST, sources=[SRC_TONKOSTI]),
    place("karamzin-monument", "Памятник Н. М. Карамзину", "center", "monument", ["history", "architecture"],
          "Карамзинский сквер, ул. Спасская", 54.3138, 48.4030, OUTDOOR, FREE, 15, 4.6,
          "Памятник историку Николаю Карамзину, уроженцу Симбирска, установлен в 1845 году.",
          accessible=True, sources=[SRC_KOMANDIROVKA]),
    place("wind-organ", "Ветровой орган", "center", "monument", ["kids", "architecture"],
          "пл. Ленина, 6", 54.3179, 48.4026, OUTDOOR, FREE, 10, 4.4,
          "Орган, который «играет» от ветра: создан местными кузнецами и установлен напротив филармонии.",
          accessible=True, sources=[SRC_TONKOSTI]),
    place("plastov-museum", "Музей современного изобразительного искусства им. А. А. Пластова", "center",
          "museum", ["architecture", "history"], "ул. Льва Толстого, 51", 54.3188, 48.3947, MUSEUM,
          price(150, 80), 60, 4.6, "Выставки современного искусства и работы художника Аркадия Пластова.",
          needs=EST, sources=[SRC_KOMANDIROVKA]),
    place("meteo-museum", "Музей «Метеорологическая станция Симбирска»", "center", "museum", ["kids", "history"],
          "ул. Льва Толстого, 67", 54.3214, 48.3952, MUSEUM, price(100, 50), 40, 4.6,
          "Единственный в стране музей истории метеорологии, работает с 1998 года.",
          needs=EST, sources=[SRC_TONKOSTI]),
    place("zasechnaya-cherta", "Историко-архитектурный комплекс «Симбирская засечная черта»", "center",
          "architecture", ["history", "kids", "architecture"], "ул. Льва Толстого, 43А", 54.3172, 48.3940,
          MUSEUM, price(150, 80), 45, 4.5,
          "Восстановленный участок оборонительной линии XVII века с валом, рвом и сторожевыми башнями: "
          "с её строительства в 1648 году под руководством Богдана Хитрово начался Симбирск.",
          needs=EST, sources=[SRC_TONKOSTI, SRC_RG]),
    place("chuvash-school", "Музей «Симбирская чувашская школа»", "center", "museum", ["history"],
          "ул. Воробьёва, 12", 54.3250, 48.3995, MUSEUM, price(100, 50), 40, 4.5,
          "Музей первой народной школы региона, основанной в 1868 году.", needs=EST, sources=[SRC_TONKOSTI]),
    place("bokounin-terem", "Дом-теремок купца Бокоунина", "center", "architecture", ["architecture", "kids"],
          "ул. Радищева, 4", 54.3118, 48.3968, OUTDOOR, FREE, 10, 4.5,
          "Деревянная усадьба в стиле сказочного теремка, построенная около ста лет назад. Осмотр снаружи.",
          sources=[SRC_TONKOSTI]),
    place("druzhby-park", "Парк Дружбы народов", "center", "nature", ["volga_nature", "kids"],
          "склон Венца", 54.3205, 48.4110, OUTDOOR, FREE, 60, 4.4,
          "Парк на волжском склоне с видовыми площадками и тенистыми аллеями.",
          "На склоне много лестниц, нужна удобная обувь.", needs=("координаты", "адрес"), sources=[SRC_OOPT]),
    place("vladimirsky-sad", "Владимирский сад", "center", "nature", ["volga_nature", "kids", "history"],
          "исторический центр", 54.3205, 48.3990, OUTDOOR, FREE, 40, 4.4,
          "Старый городской сад в историческом центре.", needs=("координаты", "адрес"), sources=[SRC_OOPT]),
    place("vinnovskaya-roshcha", "Винновская роща", "center", "nature", ["volga_nature", "kids", "history"],
          "Ленинский район, волжский склон", 54.2950, 48.4000, OUTDOOR, FREE, 90, 4.6,
          "Охраняемый природный парк с липово-дубовым лесом; главная достопримечательность — беседка Гончарова.",
          needs=("координаты", "адрес"), sources=[SRC_RG]),
    # ---------------- Засвияжье и Баратаевка (правый берег)
    place("aviation-museum", "Музей истории гражданской авиации (Ту-144)", "zasviyazhye", "aviation",
          ["aviation", "kids", "history"], "ул. Авиационная, 20А", 54.2760, 48.2450, AVIATION,
          price(120, 0, "https://tonkosti.ru/Музей_истории_гражданской_авиации_в_Ульяновске"), 120, 4.8,
          "Коллекция самолётов под открытым небом у аэропорта Ульяновск-Центральный: около 18 га и более "
          "4 000 экспонатов, в том числе сверхзвуковой Ту-144 и единственный сохранившийся АНТ-4 (ТБ-1).",
          "Большая часть экспозиции на улице: одевайтесь по погоде.", accessible=True,
          needs=("координаты", "цена"), sources=[SRC_RG]),
    place("aleksandrovsky-park", "Александровский парк", "zasviyazhye", "nature", ["volga_nature", "kids"],
          "Засвияжский район", 54.2925, 48.3200, OUTDOOR, FREE, 60, 4.5,
          "Молодой парк с лужайками, фонтанами, кафе и детскими площадками.",
          needs=("координаты", "адрес"), sources=[SRC_TONKOSTI, SRC_RG]),
    place("aquapark-ulet", "Аквапарк «Улёт»", "zasviyazhye", "nature", ["kids"],
          "ул. Александровская, 60В", 54.2875, 48.3150, AQUAPARK, price(1500, 1000), 180, 4.6,
          "Круглогодичный аквапарк со скоростными горками для семей и взрослых.",
          needs=EST, sources=[SRC_TONKOSTI]),
    # ---------------- Заволжье (левый берег)
    place("pribrezhny-park", "Парк «Прибрежный»", "zavolzhye", "nature", ["volga_nature", "kids"],
          "Заволжский район", 54.3620, 48.5850, OUTDOOR, FREE, 90, 4.5,
          "Большой парк на левом берегу у воды с видом на правый берег и Венец.",
          needs=("координаты", "адрес"), sources=[SRC_OOPT]),
]


def hotel(id, title, zone, category, address, lat, lon, price_from, capacity, rating10, description,
          source=SRC_101, needs=("координаты",)):
    return dict(id=id, title=title, zone=zone, category=category, address=address, lat=lat, lon=lon,
                hours=ALWAYS, price_per_night=price(price_from, None, source), room_capacity=capacity,
                breakfast_included=False, rating=round(rating10 / 2, 2), description=description,
                demo=False, needs_check=list(needs), sources=[source])


HOTEL_NOTE = "Цена «от» за ночь на сайте-агрегаторе; на конкретные даты может отличаться."
HOTELS = [
    hotel("radisson-ulyanovsk", "Гостиница Radisson Ульяновск", "center", "hotel_4", "ул. Гончарова, 25",
          54.3150, 48.3983, 8085, 2, 9.3,
          "Отель 4* в 500 м от центра (на месте бывшего Hilton Garden Inn). " + HOTEL_NOTE),
    hotel("venets-azimut", "Гостиница «Венец» (AZIMUT Отель Ульяновск)", "center", "hotel_3",
          "ул. Спасская, 19/9", 54.3146, 48.4022, 2900, 2, 8.9,
          "Высотная гостиница у Венца, в 300 м от центра. " + HOTEL_NOTE),
    hotel("sovetskaya", "Гостиница «Советская»", "center", "hotel_4", "ул. Спасская, 8",
          54.3140, 48.4045, 8200, 2, 8.9, "Гостиница в 400 м от центра. " + HOTEL_NOTE),
    hotel("simbirsk-hotel", "Гостиница «Симбирск»", "center", "hotel_3", "ул. Красноармейская, 2",
          54.3128, 48.3957, 3325, 2, 9.4, "Гостиница в 600 м от центра. " + HOTEL_NOTE),
    hotel("oktyabrskaya", "Гостиница «Октябрьская»", "center", "hotel_3", "ул. Плеханова, 1",
          54.3112, 48.4038, 4700, 2, 9.3, "Гостиница в 700 м от центра. " + HOTEL_NOTE),
    hotel("hotel-1881", "Бутик-отель «1881»", "center", "hotel_4", "ул. Карла Маркса, 13/2",
          54.3112, 48.4000, 6900, 2, 9.6, "Мини-отель в 600 м от центра. " + HOTEL_NOTE),
    hotel("barcelona", "Отель «Барселона»", "center", "hotel_4", "ул. Бебеля, 45",
          54.3085, 48.3945, 5550, 2, 9.1, "Отель со спа в 800 м от центра. " + HOTEL_NOTE),
    hotel("volga-hotel", "Отель «Волга»", "center", "hotel_3", "ул. Гончарова, 3/38",
          54.3196, 48.3997, 3040, 2, 8.7, "Отель в 900 м от центра. " + HOTEL_NOTE),
    hotel("art-simbirsk", "Гостиница «Арт Симбирск»", "center", "hotel_3", "ул. Федерации, 52",
          54.3200, 48.3922, 2900, 2, 9.4, "Гостиница в 1,2 км от центра. " + HOTEL_NOTE),
    hotel("stary-simbirsk", "Гостиница «Старый Симбирск»", "center", "hotel_3", "ул. Красноармейская, 93",
          54.3288, 48.3950, 2100, 2, 9.6, "Гостиница в 1,7 км от центра. " + HOTEL_NOTE),
    hotel("hostel-apelsin", "Хостел «Апельсин»", "center", "hostel", "ул. Федерации, 7",
          54.3135, 48.3926, 400, 1, 8.7, "Хостел в 700 м от центра, цена за место. " + HOTEL_NOTE),
    hotel("sweet-home-km", "Апартаменты Sweet home Ulyanovsk", "center", "apartments",
          "ул. Карла Маркса, 24/12", 54.3100, 48.3985, 3360, 3, 9.3,
          "Квартира посуточно в 900 м от центра. " + HOTEL_NOTE),
    hotel("medvedeff-center", "Апартаменты «Медведефф Центр»", "center", "apartments", "ул. Нижнетатарская, 16",
          54.3262, 48.3990, 3500, 3, 8.7, "Апартаменты в 1,1 км от центра. " + HOTEL_NOTE),
    hotel("regata", "Отель «Регата»", "center", "hotel_3", "пр-т Нариманова, 16",
          54.3005, 48.3955, 2547, 2, 9.4, "Отель в 2,4 км от центра. " + HOTEL_NOTE, source=SRC_101_ALL),
    hotel("aeroport-hotel", "Гостиница «Аэропорт»", "zasviyazhye", "hotel_3", "ул. Авиационная, 20, стр. 1",
          54.2755, 48.2440, 2100, 2, 9.4,
          "Рядом с музеем гражданской авиации, 11,5 км от центра. " + HOTEL_NOTE, source=SRC_101_ALL),
    hotel("art-ulyanovsk-right", "Отель «Арт-Ульяновск Правый берег»", "zasviyazhye", "hotel_3",
          "Московское ш., 9, корп. 1", 54.2990, 48.3500, 3800, 2, 9.1,
          "Отель в Засвияжье, 7,7 км от центра. " + HOTEL_NOTE, source=SRC_101_ALL),
    hotel("imperial-resort", "Отель Imperial Resort & SPA", "zasviyazhye", "hotel_4", "ул. Александровская, 60",
          54.2880, 48.3160, 10450, 2, 9.4, "Загородного типа отель со спа рядом с аквапарком. " + HOTEL_NOTE,
          source=SRC_101_ALL),
    hotel("yakhonty-aviator", "Отель «Яхонты Авиатор Ульяновск»", "zavolzhye", "hotel_4",
          "пр-т Ленинского Комсомола, 27А", 54.3690, 48.5900, 3600, 2, 9.1,
          "Отель на левом берегу, 14,4 км от центра. " + HOTEL_NOTE, source=SRC_101_ALL),
]


def rest(id_, title, zone, tier, bill, meals, lat, lon, cuisine, veg=False, late=False, rating=4.4):
    h = hours(EVERY_DAY, "12:00", "23:00") if late else hours(EVERY_DAY, "08:00", "22:00")
    return dict(id=id_, title=title, zone=zone, tier=tier, avg_bill=price(bill), meal_types=meals,
                lat=lat, lon=lon, cuisine=cuisine, vegetarian=veg, hours=h, rating=rating, demo=True,
                needs_check=["существование", "адрес", "координаты", "цена", "часы"],
                address="заглушка: заменить реальным заведением",
                description="Заглушка для расчёта бюджета. Заменить реальным заведением с проверенным средним чеком.")


RESTAURANTS = [
    rest("demo-coffee-venets", "Кофейня у Венца (заглушка)", "center", 1, 350, ["breakfast"], 54.3178, 48.4025, "кофейня", True),
    rest("demo-canteen-center", "Столовая в центре (заглушка)", "center", 1, 400, ["breakfast", "lunch"], 54.3158, 48.3995, "домашняя"),
    rest("demo-pelmeni-center", "Пельменная в центре (заглушка)", "center", 1, 450, ["lunch", "dinner"], 54.3170, 48.4005, "домашняя", late=True),
    rest("demo-canteen-lenina", "Столовая на ул. Ленина (заглушка)", "center", 1, 380, ["breakfast", "lunch", "dinner"], 54.3222, 48.4050, "домашняя"),
    rest("demo-cafe-volga", "Кафе волжской кухни (заглушка)", "center", 2, 900, ["lunch", "dinner"], 54.3190, 48.4030, "русская, волжская"),
    rest("demo-veg-cafe", "Вегетарианское кафе (заглушка)", "center", 2, 750, ["breakfast", "lunch", "dinner"], 54.3165, 48.4010, "вегетарианская", True),
    rest("demo-breakfast-cafe", "Кафе завтраков (заглушка)", "center", 2, 600, ["breakfast", "lunch"], 54.3145, 48.4005, "европейская", True),
    rest("demo-tea-lenina", "Чайная в купеческом квартале (заглушка)", "center", 2, 650, ["lunch", "dinner"], 54.3236, 48.4060, "русская"),
    rest("demo-panorama", "Ресторан с панорамой Волги (заглушка)", "center", 3, 1900, ["lunch", "dinner"], 54.3182, 48.4060, "русская, авторская", late=True, rating=4.7),
    rest("demo-canteen-tolstogo", "Кафе на ул. Льва Толстого (заглушка)", "center", 1, 420, ["lunch", "dinner"], 54.3195, 48.3950, "домашняя", True),
    rest("demo-canteen-roshcha", "Кафе у Винновской рощи (заглушка)", "center", 1, 420, ["lunch", "dinner"], 54.2965, 48.3990, "домашняя"),
    rest("demo-canteen-zasv", "Столовая в Засвияжье (заглушка)", "zasviyazhye", 1, 350, ["breakfast", "lunch"], 54.2805, 48.2500, "домашняя"),
    rest("demo-shawarma-zasv", "Стритфуд в Засвияжье (заглушка)", "zasviyazhye", 1, 350, ["lunch", "dinner"], 54.2890, 48.3170, "стритфуд", late=True),
    rest("demo-cafe-zasv", "Кафе в Засвияжье (заглушка)", "zasviyazhye", 2, 800, ["lunch", "dinner"], 54.2900, 48.3190, "европейская", True),
    rest("demo-canteen-zavolzhye", "Столовая в Заволжье (заглушка)", "zavolzhye", 1, 380, ["breakfast", "lunch"], 54.3600, 48.5820, "домашняя"),
    rest("demo-pizza-zavolzhye", "Пиццерия в Заволжье (заглушка)", "zavolzhye", 1, 450, ["lunch", "dinner"], 54.3610, 48.5840, "итальянская", True, late=True),
    rest("demo-cafe-zavolzhye", "Кафе в Заволжье (заглушка)", "zavolzhye", 2, 850, ["lunch", "dinner"], 54.3630, 48.5880, "русская", True),
    rest("demo-rest-zavolzhye", "Ресторан на берегу (заглушка)", "zavolzhye", 3, 1600, ["dinner"], 54.3640, 48.5900, "рыбная", late=True, rating=4.6),
]


def write_check_csv(rows_by_kind: dict[str, list[dict]]) -> Path:
    """Таблица для ручной проверки: открыть адрес на карте, сверить и заполнить колонки «проверено»."""
    path = ROOT / "catalog_check.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["тип", "id", "название", "адрес", "lat", "lon", "цена_руб", "что_проверить",
                    "источник", "проверенные_lat", "проверенные_lon", "проверенная_цена", "комментарий"])
        for kind, rows in rows_by_kind.items():
            for r in rows:
                p = r.get("price") or r.get("price_per_night") or r.get("avg_bill")
                w.writerow([kind, r["id"], r["title"], r["address"], r["lat"], r["lon"], p["adult_rub"],
                            ", ".join(r.get("needs_check", [])), " ".join(r.get("sources", [])), "", "", "", ""])
    return path


# Фото: scripts/photos.json (id записи -> фото). Файлы лежат в frontend/public/photos, авторы и лицензии
# (Wikimedia Commons, CC BY / CC BY-SA) показываются в карточке места.
PHOTOS = json.loads((Path(__file__).parent / "photos.json").read_text(encoding="utf-8"))


# Ссылки для оформления (проверены 20.10.2026). Даты и число гостей к ссылкам Островка сайт добавляет сам.
OSTROVOK = "https://ostrovok.ru/hotel/russia/ulyanovsk/"
HOTEL_PAGES = {
    "simbirsk-hotel": "mid8579771/simbirsk", "venets-azimut": "mid8035509/gostinitsa_venets",
    "oktyabrskaya": "mid8374906/gostinitsa_oktyabrskaya", "stary-simbirsk": "mid8683379/staryy_simbirsk",
    "art-simbirsk": "mid9082782/art_simbirsk_guest_house", "hotel-1881": "mid8852653/1881_butik_hotel",
    "volga-hotel": "mid6830134/volga_4", "art-ulyanovsk-right": "mid8684627/artulyanovsk_pravyij_bereg_hotel",
    "aeroport-hotel": "mid8880928/aeroport_hotel_6", "sweet-home-km": "mid13344259/sweet_home_ulyanovsk_apartments_3_2",
    "imperial-resort": "mid7811081/imperial_klab_deliuks", "medvedeff-center": "mid8375315/hotel_medvedeff",
}
ZAPOVEDNIK = "https://www.ulzapovednik.ru/"  # музей-заповедник «Родина В. И. Ленина»: его музеи и Мемориал
ZAPOVEDNIK_IDS = {"lenin-memorial", "lenin-house", "rodina-quarter", "fire-museum", "post-museum", "merchants-museum",
                  "shop-museum", "town-life-museum", "photo-museum", "gymnasium-museum", "meteo-museum",
                  "zasechnaya-cherta", "chuvash-school"}


def links_for(kind: str, r: dict) -> list[dict]:
    if kind == "hotels":
        page = HOTEL_PAGES.get(r["id"])
        return [{"kind": "book", "title": "Островок", "url": OSTROVOK + (page + "/" if page else "")}]
    src = (r.get("price") or {}).get("source_url") or ""
    if r.get("category") == "excursion" and src.startswith("https://www.sputnik8.com/"):
        return [{"kind": "book", "title": "Спутник8", "url": src}]
    if r.get("category") == "theatre" and src.startswith("https://afisha.yandex.ru/"):
        return [{"kind": "tickets", "title": "Яндекс Афиша", "url": src}]
    if r["id"] in ZAPOVEDNIK_IDS:
        return [{"kind": "site", "title": "Сайт музея-заповедника", "url": ZAPOVEDNIK}]
    return []


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = {"places": PLACES + EXPERIENCES, "hotels": HOTELS, "restaurants": RESTAURANTS}
    for data in rows.values():
        for r in data:
            if r["id"] in PHOTOS:
                r["photos"] = PHOTOS[r["id"]]
    for kind, data in rows.items():
        for r in data:
            if links := links_for(kind, r):
                r["links"] = links
    for name, data in rows.items():
        (OUT / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(name, len(data))
    print("csv:", write_check_csv({"место": PLACES + EXPERIENCES, "жильё": HOTELS, "кафе": RESTAURANTS}).name)


if __name__ == "__main__":
    main()
