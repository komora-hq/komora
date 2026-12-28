"""Who and what the sample data is about."""

from dataclasses import dataclass

from komora.fields import Language
from komora.models import LoanStatus


@dataclass(frozen=True)
class SamplePerson:
    first_name: str
    last_name: str
    language: Language
    phone: str = ""
    telegram: str = ""
    whatsapp: str = ""
    """Made up: 555 numbers and usernames that nobody has."""


@dataclass(frozen=True)
class Thing:
    owner: str
    category_id: str
    title: str
    other_names: str
    uses: str
    """The same that the AI service writes, so that search by meaning works at once."""
    description: str = ""
    photo: str | None = None
    also_at_work: bool = False


@dataclass(frozen=True)
class SampleLoan:
    thing: str
    borrower: str
    first: int
    """The days are counted from today."""
    last: int
    status: LoanStatus
    note: str = ""
    """What the borrower wrote with the question."""


@dataclass(frozen=True)
class SampleRequest:
    author: str
    title: str
    details: str
    days: int
    answer: str | None = None
    """The thing that its owner offered."""


PEOPLE = {
    "olena": SamplePerson("Олена", "Коваль", "uk", telegram="olena_sample_komora"),
    "taras": SamplePerson("Тарас", "Бондар", "uk", phone="+380 55 555 01 02"),
    "iryna": SamplePerson("Ірина", "Мельник", "uk", whatsapp="+380 55 555 01 03"),
    "emma": SamplePerson("Emma", "Wilson", "en", phone="+44 20 5555 0104"),
}

HOME = "Садова, 12"
WORK = "The office"
COMMUNITIES = {HOME: ("olena", "taras", "iryna", "emma"), WORK: ("emma", "olena", "iryna")}
"""The first person owns it."""

THINGS = [  # Newest first.
    Thing(
        "olena",
        "tools",
        "Драбина, 3 м",
        "стрем'янка, сходи, ladder, stepladder",
        "дістати до стелі; замінити лампочку; зібрати яблука; "
        "reach the ceiling; change a light bulb; pick apples",
        "Алюмінієва, розкладна, вісім сходинок. Забирати після 18:00.",
        photo="ladder",
        also_at_work=True,
    ),
    Thing(
        "taras",
        "tools",
        "Дриль-шуруповерт Bosch",
        "шурупокрут, cordless drill, screwdriver",
        "просвердлити дірку; повісити полицю; зібрати меблі; "
        "drill a hole; put up a shelf; assemble furniture",
        "Два акумулятори й набір біт. Для дерева та гіпсокартону, бетон не бере.",
        photo="drill",
    ),
    Thing(
        "olena",
        "outdoors",
        "Намет на трьох",
        "палатка, tent",
        "переночувати в лісі; піти в похід; sleep in the forest; go camping",
        "Важить 3,5 кг, ставиться за десять хвилин.",
        photo="tent",
        also_at_work=True,
    ),
    Thing(
        "iryna",
        "electronics",
        "Проєктор",
        "projector, beamer",
        "подивитися кіно; показати презентацію; watch a film; show slides",
        "Full HD. Кабель HDMI і пульт у коробці.",
        photo="projector",
        also_at_work=True,
    ),
    Thing(
        "emma",
        "music",
        "Acoustic guitar",
        "гітара, акустична гітара",
        "play at a party; learn to play; грати на вечірці; навчитися грати",
        "Yamaha, with a soft case and spare strings.",
        photo="guitar",
    ),
    Thing(
        "olena",
        "home",
        "Швейна машинка",
        "машинка для шиття, sewing machine",
        "підшити штори; вкоротити джинси; shorten curtains; mend clothes",
        "Шиє навіть джинс. Голки й нитки додам.",
        photo="sewing-machine",
    ),
    Thing(
        "taras",
        "outdoors",
        "Велика валіза",
        "чемодан, suitcase, luggage",
        "поїхати у відпустку; скласти одяг; go on holiday; pack clothes",
        "90 літрів, на колесах.",
        photo="suitcase",
    ),
    Thing(
        "emma",
        "games",
        "Board game for four",
        "настільна гра, настілка",
        "evening with friends; family weekend; вечір із друзями; вихідні з родиною",
        "Takes about an hour. All the pieces are there, I counted.",
        photo="board-game",
        also_at_work=True,
    ),
    Thing(
        "taras",
        "power",
        "Генератор, 2,8 кВт",
        "електрогенератор, generator, power generator",
        "світло без електрики; зарядити техніку; light during a blackout; charge devices",
        "Бензиновий. Вмикати лише надворі.",
    ),
    Thing(
        "iryna",
        "party",
        "Костюм Миколая",
        "костюм Санти, Saint Nicholas costume, Santa costume",
        "привітати дітей; свято в садочку; surprise the children; school party",
        "Розмір L. З бородою і мішком.",
    ),
    Thing(
        "emma",
        "kitchen",
        "Raclette grill",
        "раклетниця, раклет",
        "cheese dinner; feed many guests; сирна вечеря; пригостити гостей",
        "For eight people. The small pans are in the box.",
    ),
    Thing(
        "taras",
        "cleaning",
        "Мийка високого тиску",
        "мінімийка, pressure washer",
        "помити машину; помити балкон; wash the car; clean the balcony",
    ),
    Thing(
        "iryna",
        "children",
        "Дитяче автокрісло",
        "car seat, child seat",
        "перевезти дитину в машині; take a child by car",
        "Від 9 до 18 кг.",
    ),
    Thing(
        "olena",
        "kitchen",
        "Велика каструля, 10 л",
        "баняк, stockpot, large pot",
        "борщ на велику компанію; зварити варення; cook for many people; make jam",
    ),
    Thing(
        "taras",
        "vehicles",
        "Багажник на дах",
        "roof rack",
        "перевезти лижі; перевезти довгі речі; carry skis; carry long things",
        "На рейлінги, до 75 кг.",
    ),
    Thing(
        "iryna",
        "pets",
        "Переноска для кота",
        "cat carrier, pet carrier",
        "відвезти кота до ветеринара; take the cat to the vet",
    ),
    Thing(
        "emma",
        "sport",
        "Badminton set",
        "бадмінтон, ракетки",
        "play in the park; get some exercise; пограти в парку; розім'ятися",
        "Four rackets, a net and some shuttlecocks.",
        also_at_work=True,
    ),
    Thing(
        "iryna",
        "garden",
        "Лопата для снігу",
        "snow shovel",
        "прибрати сніг; відкопати машину; clear the snow; dig out the car",
    ),
    Thing(
        "emma",
        "health",
        "Crutches",
        "милиці",
        "walk with a broken leg; ходити зі зламаною ногою",
        "Adjustable, for people between 1.50 and 1.90 m.",
    ),
    Thing(
        "olena",
        "books",
        "Англійська для подорожей",
        "розмовник, English phrasebook",
        "вивчити англійську; поїхати за кордон; learn English; travel abroad",
    ),
]

LOANS = [
    SampleLoan(
        "Драбина, 3 м",
        "taras",
        -1,
        3,
        LoanStatus.ACCEPTED,
        "Привіт! Хочу пофарбувати стелю. Можна зайти ввечері?",
    ),
    SampleLoan("Проєктор", "olena", -6, -2, LoanStatus.ACCEPTED),  # Should be back already.
    SampleLoan(
        "Дриль-шуруповерт Bosch",
        "olena",
        5,
        6,
        LoanStatus.REQUESTED,
        "Треба повісити дві полиці.",
    ),
    SampleLoan(
        "Дриль-шуруповерт Bosch",
        "emma",
        6,
        7,
        LoanStatus.REQUESTED,
        "Hi! I have a wardrobe to put together.",
    ),
    SampleLoan("Raclette grill", "taras", 7, 8, LoanStatus.ACCEPTED),
    SampleLoan("Генератор, 2,8 кВт", "emma", -9, -9, LoanStatus.DECLINED),
    SampleLoan("Acoustic guitar", "iryna", -24, -18, LoanStatus.RETURNED),
    SampleLoan("Намет на трьох", "emma", -45, -40, LoanStatus.RETURNED),
]

REQUESTS = [
    SampleRequest("iryna", "Відпарювач", "На один вечір, щоб привести до ладу штори.", 10),
    SampleRequest("emma", "Sewing machine", "To shorten a pair of curtains.", 20, "Швейна машинка"),
]
