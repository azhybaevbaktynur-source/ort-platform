"""One-off generator for docs/screens/staff-audit-2026-12/redesign/src/tpl_v2.html (keeps {{SYMBOLS}} / {{CREST}})."""
import sys
from pathlib import Path

SRC = Path(sys.argv[1])
ON = ' class="on"'
NSPAN = ' <span class="n">'
v1 = (SRC / "tpl_v1.html").read_text()
style_end = v1.index("</style>")
head = v1[:style_end].replace("<title>BilimSpace staff redesign v1</title>", "<title>BilimSpace staff redesign v2</title>")

EXTRA_CSS = """
/* ---------- v2 additions ---------- */
.seg{display:inline-flex;border:1px solid var(--line-2);border-radius:9px;padding:2px;gap:2px}
.seg a{padding:5px 12px;border-radius:7px;color:var(--text-2);font-weight:500;text-decoration:none}
.seg a.on{background:var(--co-50);color:var(--co-700)}
.sel{display:inline-flex;align-items:center;gap:6px;height:36px;padding:0 12px;border:1px solid var(--line-2);border-radius:9px;font-weight:500}
.sel svg{width:14px;height:14px;color:var(--muted)}
.mk{font-weight:600;font-variant-numeric:tabular-nums}
.mk small{font-weight:400;color:var(--muted);margin-left:6px;font-size:12px}
.m5{color:var(--ok)}.m2{color:var(--bad)}
.abs{color:var(--warn);font-weight:600}
.cell-edit{outline:2px solid var(--co);outline-offset:-2px;border-radius:4px;background:var(--co-50)!important}
.sug{display:inline-flex;align-items:center;gap:6px}
.sug .q{color:var(--muted);font-size:12px}
.lessonh{font-weight:600;color:var(--text)}
.lessonh small{display:block;font-weight:400;color:var(--muted);max-width:120px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pop{position:absolute;top:66px;width:300px;background:var(--bg);border:1px solid var(--line);border-radius:12px;box-shadow:0 12px 32px -12px rgb(24 24 27/.28);padding:14px;z-index:3;display:grid;gap:10px;font-size:13.5px}
.pop label{display:grid;gap:4px;color:var(--muted);font-size:12.5px}
.pop .inp{border:1px solid var(--line-2);border-radius:8px;padding:7px 10px;color:var(--text);font-size:13.5px;min-height:34px}
.hint{font-size:12.5px;color:var(--muted);margin-top:10px;line-height:1.9}
.hint svg{vertical-align:-3px}
.ph h1{white-space:nowrap}
.gb .tbl th:not(:first-child){min-width:118px}
.kbd{border:1px solid var(--line-2);border-bottom-width:2px;border-radius:5px;padding:0 5px;font-size:11.5px;color:var(--text-2)}
.bar{height:6px;border-radius:3px;background:var(--hover);overflow:hidden;width:90px;display:inline-block;vertical-align:middle;margin-right:8px}
.bar i{display:block;height:100%;background:var(--co)}
.tr-up{color:var(--ok)}.tr-dn{color:var(--bad)}
.tr-up svg,.tr-dn svg{width:14px;height:14px;vertical-align:-2px}
.chip.bad{background:var(--bad-t);color:var(--bad)}
/* question cards */
.qc{border:1px solid var(--line);border-radius:12px;padding:16px 18px;display:grid;gap:12px}
.qc+.qc{margin-top:12px}
.qc .qh{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:13px}
.qc .qh b{color:var(--text);font-size:14px}
.qc .qh .end{margin-left:auto;display:flex;gap:4px;align-items:center}
.qc .stem{font-size:15px}
.frac{display:inline-flex;flex-direction:column;vertical-align:middle;text-align:center;font-size:.86em;line-height:1.05;margin:0 2px}
.frac span+span{border-top:1px solid currentColor}
.ans{display:grid;gap:6px}
.ans div{display:flex;align-items:center;gap:10px;padding:7px 10px;border-radius:8px;border:1px solid var(--line)}
.ans .ok{border-color:#9bd8b0;background:var(--ok-t)}
.ans .ok svg{color:var(--ok)}
.ans svg{width:16px;height:16px}
.radio{width:16px;height:16px;border-radius:50%;border:1.5px solid var(--line-2);flex:none}
.radio.on{border:5px solid var(--co)}
.qc.edit{border-color:var(--co-200);box-shadow:0 0 0 3px var(--co-50)}
.tb{display:flex;gap:2px;border:1px solid var(--line);border-radius:9px;padding:3px;width:max-content}
.tb span{display:inline-flex;align-items:center;gap:5px;height:28px;padding:0 9px;border-radius:6px;color:var(--text-2);font-weight:500;font-size:13px}
.tb span svg{width:15px;height:15px}
.field{border:1px solid var(--line-2);border-radius:9px;padding:10px 12px;font-size:15px;min-height:44px}
.field.sm{padding:6px 10px;font-size:14px;min-height:36px;flex:1}
.ansedit{display:grid;gap:6px}
.ansedit div{display:flex;align-items:center;gap:10px}
.ansedit .x{color:var(--faint)}
.qfoot{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.qfoot .pts{display:inline-flex;align-items:center;gap:6px;color:var(--muted)}
.qfoot .pts .field{width:56px;min-height:32px;padding:4px 8px;text-align:center}
.addrow{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px;padding-top:14px;border-top:1px dashed var(--line-2)}
.lockline{display:flex;align-items:center;gap:8px;padding:10px 12px;border-radius:10px;background:var(--subtle);color:var(--text-2);font-size:13.5px;margin-bottom:14px}
.lockline svg{width:16px;height:16px;color:var(--muted)}
.sech{display:flex;align-items:center;gap:10px;padding:12px 4px 8px;border-bottom:1px solid var(--line)}
.sech b{font-size:15px}
.sech .muted{font-size:13px}
.qrow{display:grid;grid-template-columns:34px minmax(0,1fr) auto auto;gap:10px;align-items:center;padding:9px 4px;border-bottom:1px solid var(--line)}
.qrow .num{color:var(--muted);font-variant-numeric:tabular-nums}
/* settings form */
.form{display:grid;gap:0;max-width:640px}
.fsec{padding:16px 0;border-bottom:1px solid var(--line);display:grid;gap:12px}
.fsec h3{margin:0;font-size:15px}
.frow{display:grid;grid-template-columns:200px minmax(0,1fr);gap:12px;align-items:center}
.frow>span{color:var(--text-2)}
.frow .field{min-height:36px;padding:7px 10px;font-size:14px;max-width:260px}
.note{font-size:12.5px;color:var(--muted)}
.fold{display:flex;align-items:center;gap:8px;color:var(--text-2);font-weight:500}
.fold svg{width:14px;height:14px}
/* modal */
.modalwrap{position:absolute;inset:0;background:rgb(24 24 27/.32);display:grid;place-items:center;z-index:4}
.modal{width:460px;background:var(--bg);border-radius:14px;box-shadow:0 24px 60px -20px rgb(24 24 27/.45);padding:22px;display:grid;gap:12px}
.modal h3{margin:0;font-size:18px}
.modal p{margin:0;color:var(--text-2)}
.check{display:flex;gap:10px;align-items:flex-start;padding:12px;border:1px solid var(--co-200);border-radius:10px;background:var(--co-50)}
.box{width:18px;height:18px;border-radius:5px;background:var(--co);color:#fff;display:grid;place-items:center;flex:none;margin-top:1px}
.box svg{width:13px;height:13px}
.modal .acts{display:flex;justify-content:flex-end;gap:8px}
/* phone journal */
.lnav{display:flex;align-items:center;gap:8px;padding:10px 0;border-bottom:1px solid var(--line)}
.lnav .grow{flex:1;min-width:0}
.lnav b{display:block}
.lnav small{color:var(--muted);font-size:12.5px}
.lnav .btn{width:40px;height:40px;padding:0;justify-content:center}
.prow{display:flex;align-items:center;gap:8px;padding:9px 0;border-bottom:1px solid var(--line)}
.prow .nm{flex:1;min-width:0;font-weight:500}
.mbtn{display:flex;gap:4px}
.mbtn span{width:34px;height:36px;border-radius:8px;border:1px solid var(--line-2);display:grid;place-items:center;font-weight:600;font-size:14px;color:var(--text-2)}
.mbtn span.on{background:var(--co);border-color:var(--co);color:#fff}
.mbtn span.onn{background:var(--warn-t);border-color:#f1c98a;color:var(--warn)}
.v1note{margin-top:40px;padding:14px 16px;border:1px solid var(--line);border-radius:12px;color:var(--text-2);max-width:90ch}
"""

TOP = """<div class="top"><span class="brand"><svg><use href="#crest"/></svg>BilimSpace</span>
      <nav class="areas"><a class="on">Преподавание</a><a>Организация</a></nav>
      <span class="me"><span class="av">ГМ</span>Гулзат Мамбетова<svg class="i" style="width:14px"><use href="#r-caret-down"/></svg></span></div>"""


def side(active):
    main = [("Содержание", ""), ("Задания", ""), ("Ученики", ""), ("Журнал", '<span class="n">1</span>'), ("Аналитика", ""), ("Настройки", "")]
    more = ["Объявления", "Файлы", "Видео", "Практика", "Банки вопросов"]
    a = "".join(f'<a{ON if n == active else ""}>{n} {x}</a>' for n, x in main)
    b = "".join(f'<a{ON if n == active else ""}>{n}</a>' for n in more)
    return f"""<aside class="side">
        <a class="back" style="padding:0 10px;display:inline-flex"><svg class="i"><use href="#r-caret-left"/></svg>Мои курсы</a>
        <div class="who"><div class="cid"><span class="tile" style="color:var(--m-math)"><svg><use href="#d-math-operations"/></svg></span><div><b>Математика, 11 класс</b><small>Опубликован · 3 ученика</small></div></div></div>
        {a}
        <div class="grp">Ещё</div>
        {b}
      </aside>"""


def shot(id_, title, sub, url, active, main, notes, extra_style=""):
    lis = "".join(f"<li>{n}</li>" for n in notes)
    return f"""
<section class="shot" id="{id_}">
  <h2>{title}</h2>
  <p class="sub">{sub}</p>
  <div class="pair">
  <div class="frame"><div class="chrome"><i></i><i></i><i></i><span>{url}</span></div><div class="scroll"><div class="app" style="position:relative{extra_style}">
    {TOP}
    <div class="body">
      {side(active)}
      <main class="main">
{main}
      </main>
    </div>
  </div></div></div>
  <div class="notes"><h3>Что меняется</h3><ul>{lis}</ul></div>
  </div>
</section>"""


STY = lambda s: ' style="' + s + '"' if s else ""

def icon(n, cls="i", style=""):
    return f'<svg class="{cls}"{STY(style)}><use href="#{n}"/></svg>'


DOTS = '<span class="dots">' + icon("r-dots-three") + "</span>"
F34 = '<span class="frac"><span>3</span><span>4</span></span>'
F23 = '<span class="frac"><span>2</span><span>3</span></span>'

# ---------------- 1. course outline ----------------
it = lambda ty, ic, title, sub, chip, date, extra="": f"""          <div class="it{extra}"><span class="h">{icon("r-dots-six-vertical")}</span><span class="ty {ty}">{icon(ic)}</span><span class="t"><b>{title}</b><span>{sub}</span></span>{chip}<span class="d">{date}</span>{DOTS}</div>"""
outline = f"""        <div class="ph"><h1>Содержание</h1><div class="acts"><span class="btn">{icon("r-eye")}Режим ученика</span><span class="btn ic">{icon("r-dots-three")}</span><span class="btn p">{icon("r-plus")}Новый модуль</span></div></div>
        <div class="notice"><span class="dot"></span><span style="flex:1">1 работа ждёт проверки: <b>Задачи на проценты</b></span><a class="link">Проверить</a></div>
        <div class="mod">
          <div class="mh">{icon("r-caret-down", "i muted", "width:15px")}<b>Дроби и проценты</b><span class="muted">3 материала</span><span class="end">{DOTS}</span></div>
{it("ty-page", "r-file-text", "Обыкновенные дроби", "Урок · 8 мин", "<span></span>", "")}
{it("ty-test", "r-list-checks", "Тест: дроби", "Тест · 2 вопроса", '<span class="chip warn">Есть изменения</span>', "до 20 дек.")}
{it("ty-task", "r-pencil-simple", "Задачи на проценты", "Текстовый ответ", '<span class="chip co">1 на проверке</span>', "до 22 дек.")}
          <span class="add">{icon("r-plus")}Добавить</span>
        </div>
        <div class="mod">
          <div class="mh">{icon("r-caret-down", "i muted", "width:15px")}<b>Уравнения</b><span class="muted">3 материала</span><span class="end">{DOTS}</span></div>
{it("ty-page", "r-file-text", "Линейные уравнения", "Урок · 12 мин", "<span></span>", "")}
{it("ty-page", "r-play", "Разбор: уравнения с дробями", "Видео · 9 мин", "<span></span>", "")}
{it("ty-test", "r-list-checks", "Тест: уравнения", "Тест · 5 вопросов", '<span class="chip">Черновик</span>', "до 25 дек.")}
{it("ty-file", "r-upload-simple", "Контрольная работа", "Загрузка файла", '<span class="chip">Скрыто</span>', "до 28 дек.", " hidden-it")}
          <span class="add">{icon("r-plus")}Добавить</span>
        </div>"""
s1 = shot("t-course", "Курс · Содержание", "Строка теста показывает состояние самого теста; клик открывает один экран теста.",
          "bilimspace.org/ru/courses/…", "Содержание", outline, [
              "Состояние теста видно в строке: «Черновик», «Есть изменения» (не опубликованы). Синий переключатель «видно» ушёл; скрытое — метка «Скрыто» (ответ 3).",
              "Клик по тесту открывает один экран теста (ниже). После «Добавить → Тест» сразу открывается редактор вопросов (R2: раньше нужен был ещё клик).",
              "Видео — отдельный пункт «Видео» в меню курса: список, переименование, удаление, субтитры (R1: сейчас можно только загрузить).",
              "Меню курса одно и то же на всех страницах курса, включая тест, задание и результаты попыток.",
          ])

# ---------------- 2. test: questions ----------------
testhead = lambda tab: f"""        <div class="crumb"><a>Содержание</a> / <a>Дроби и проценты</a> / Тест: дроби</div>
        <div class="ph" style="margin-bottom:12px"><h1>Тест: дроби</h1><span class="chip ok" style="margin-top:6px">Опубликован</span><span class="chip warn" style="margin-top:6px">Есть изменения</span>
          <div class="acts"><span class="btn">{icon("r-eye")}Как видит ученик</span><span class="btn ic">{icon("r-dots-three")}</span><span class="btn p">Опубликовать изменения</span></div></div>
        <div class="facts"><span>2 вопроса · 2 балла</span><span>1 попытка</span><span>{icon("r-timer")}20 мин</span><span>{icon("r-calendar")}до 20 дек., 23:59</span><span>Сдали 2 из 3</span></div>
        <div class="tabs">""" + "".join(
    f'<a{ON if t == tab else ""}>{t}{NSPAN + n + "</span>" if n else ""}</a>'
    for t, n in [("Вопросы", "2"), ("Настройки", ""), ("Результаты", "2"), ("Статистика", "")]) + "</div>"

questions = testhead("Вопросы") + f"""
        <div class="qc">
          <div class="qh"><b>1</b>Выбор одного ответа · 1 балл<span class="end"><span class="btn s">{icon("r-pencil-simple")}Изменить</span>{DOTS}</span></div>
          <div class="stem">Какая дробь больше: {F34} или {F23}?</div>
          <div class="ans"><div class="ok">{icon("r-check")}{F34}</div><div><span class="radio"></span>{F23}</div><div><span class="radio"></span>Они равны</div></div>
        </div>
        <div class="qc edit">
          <div class="qh"><b>2</b><span class="sel" style="height:30px">Выбор одного ответа{icon("r-caret-down")}</span><span class="end"><span class="chip">Черновик карточки</span></span></div>
          <div class="tb"><span><b>Ж</b></span><span><i>К</i></span><span>{icon("r-function")}Формула</span><span>{icon("r-image")}Изображение</span></div>
          <div class="field">Сократите дробь {F34.replace("3", "6", 1).replace(">4<", ">8<")} …</div>
          <div class="ansedit">
            <div><span class="radio on"></span><span class="field sm">3/4</span><span class="x">{icon("r-x")}</span></div>
            <div><span class="radio"></span><span class="field sm">6/4</span><span class="x">{icon("r-x")}</span></div>
            <div><span class="radio"></span><span class="field sm">2/3</span><span class="x">{icon("r-x")}</span></div>
            <a class="link" style="padding-left:26px">+ Вариант ответа</a>
          </div>
          <div class="qfoot"><span class="pts">Баллы <span class="field">1</span></span><span class="muted" style="font-size:13px">Правильный ответ: отметьте кружок</span><span style="margin-left:auto;display:flex;gap:8px"><span class="btn s">Отмена</span><span class="btn s p">Готово</span></span></div>
        </div>
        <div class="addrow"><span class="btn">{icon("r-plus")}Новый вопрос</span><span class="btn">{icon("r-books")}Из банка</span><span class="btn">{icon("r-book-open")}Текст для чтения</span><span class="btn">{icon("r-stack")}Случайные из банка</span></div>"""
s2 = shot("t-test-q", "Тест · Вопросы (один экран теста)", "Обзор, редактор, страница задания и список попыток сливаются в один экран с четырьмя вкладками.",
          "bilimspace.org/ru/courses/…/assessments/…?tab=questions", "Содержание", questions, [
              "Один экран вместо четырёх страниц (R2): «Вопросы · Настройки · Результаты · Статистика»; вкладка в адресе, обновление страницы её не теряет.",
              "Одна главная кнопка: «Опубликовать изменения», когда есть правки. «Как видит ученик» — рядом. Редкое — в «⋯»: «Сохранить как шаблон», «Снять с публикации», «История публикаций».",
              "Хлебные крошки по структуре курса: «Содержание / модуль / тест» — откуда бы ни пришли.",
              "Редактор карточек остаётся (он хороший): формулы, изображения, баллы, правильный ответ кружком. Слова: «Текст для чтения» вместо «Текст».",
              "Статистика вопросов (сейчас только из «Аналитики») — своя вкладка теста.",
          ])

# ---------------- 3. ORT test: same editor ----------------
qr = lambda n, t, ty: f'<div class="qrow"><span class="num">{n}</span><span>{t}</span><span class="muted" style="font-size:13px">{ty}</span><span class="btn s">{icon("r-pencil-simple")}Изменить</span></div>'
ort = f"""        <div class="crumb"><a>Содержание</a> / <a>Пробные тесты</a> / Пробный ОРТ №3</div>
        <div class="ph" style="margin-bottom:12px"><h1>Пробный ОРТ №3</h1><span class="chip ok" style="margin-top:6px">Опубликован</span>
          <div class="acts"><span class="btn">{icon("r-eye")}Как видит ученик</span><span class="btn ic">{icon("r-dots-three")}</span></div></div>
        <div class="tabs"><a class="on">Вопросы <span class="n">150</span></a><a>Настройки</a><a>Результаты <span class="n">41</span></a><a>Статистика</a></div>
        <div class="lockline">{icon("r-lock")}Порядок разделов, время и подсчёт баллов ОРТ закреплены. Вопросы можно исправлять.</div>
        <div class="sech"><b>Математика 1</b><span class="muted">30 вопросов · 30 мин · сравнение</span></div>
        {qr(1, "Сравните: A = 0,25 · 12, B = 3", "Сравнение")}
        {qr(2, "Сравните: A = √49, B = 2³ − 1", "Сравнение")}
        {qr(3, "Сравните: A = 15 % от 80, B = 12", "Сравнение")}
        <div class="sech"><b>Математика 2</b><span class="muted">30 вопросов · 60 мин</span></div>
        {qr(31, "Решите уравнение 3x − 7 = 11", "Выбор ответа")}"""
s3 = shot("t-test-ort", "Тест ОРТ · тот же редактор", "Сейчас вопрос ОРТ нельзя открыть из теста; правка идёт через банк вопросов (9+ кликов).",
          "bilimspace.org/ru/courses/…/assessments/…?tab=questions", "Содержание", ort, [
              "У каждого вопроса «Изменить» прямо в тесте: открывается та же карточка, что у обычного теста (R2, сломано сейчас).",
              "Порядок разделов, таймеры и подсчёт ОРТ закреплены — правило 9 (exam rules fixed) не нарушается; эталонные скриншоты ОРТ переутверждаются.",
              "Исправление ответа предлагает пересчитать уже сданные работы (см. «Результаты»).",
          ])

# ---------------- 4. test: settings ----------------
settings = testhead("Настройки") + f"""
        <div class="form">
          <div class="fsec"><h3>Время и попытки</h3>
            <div class="frow"><span>Ограничение времени</span><span class="field">20 мин</span></div>
            <div class="frow"><span>Попыток</span><span class="field">1</span></div>
            <div class="note">После сохранения: «Сохранено. Опубликуйте изменения, чтобы ученики увидели новое время».</div></div>
          <div class="fsec"><h3>Сроки</h3>
            <div class="frow"><span>Открыт с</span><span class="field">15 дек., 08:00</span></div>
            <div class="frow"><span>Сдать до</span><span class="field">20 дек., 23:59</span></div>
            <div class="note">Сроки действуют сразу, публиковать заново не нужно.</div></div>
          <div class="fsec"><h3>Оценивание</h3>
            <div class="frow"><span>Схема</span><span class="field">Оценки 2–5</span></div>
            <div class="frow"><span>Результат ученику</span><span class="field">Сразу после сдачи</span></div></div>
          <div class="fsec"><h3>Исключения для учеников</h3>
            <div class="row" style="border:0;padding:0"><div class="grow"><b>Темирлан Султанов</b><small>+1 попытка · срок до 22 дек.</small></div><span class="btn s">Изменить</span></div>
            <a class="link">+ Добавить исключение</a></div>
          <div class="fsec" style="border:0"><span class="fold">{icon("r-caret-right")}История публикаций · 2</span></div>
        </div>"""
s4 = shot("t-test-s", "Тест · Настройки", "Одна форма вместо двух (настройки теста и настройки задания).",
          "bilimspace.org/ru/courses/…/assessments/…?tab=settings", "Содержание", settings, [
              "Поля из страницы задания (схема, срок, публикация оценок) влились сюда; «Исключения для учеников» — внизу этой же формы (R2: сейчас только на странице задания).",
              "Сроки и код доступа больше не вызывают «Неопубликованные изменения»: они и так действуют сразу.",
              "После сохранения, которому нужна публикация, подсказка говорит об этом словами.",
              "«Версия 1», «Опубликованные версии» → свёрнутая «История публикаций».",
          ])

# ---------------- 5. test: results + republish dialog ----------------
results = testhead("Результаты") + f"""
        <div class="tools"><span class="search">{icon("r-magnifying-glass")}Найти ученика</span><span class="sel">Все{icon("r-caret-down")}</span></div>
        <table class="tbl"><thead><tr><th>Ученик</th><th>Состояние</th><th>Сдано</th><th class="r">Балл</th><th></th></tr></thead><tbody>
          <tr><td><b>Айбек Осмонов</b></td><td>Сдано</td><td>18 дек., 20:02</td><td class="r">2 из 2</td><td class="r"><a class="link">Открыть</a></td></tr>
          <tr><td><b>Элина Жумабаева</b></td><td>Сдано</td><td>19 дек., 14:19</td><td class="r">1 из 2</td><td class="r"><span class="btn s">{icon("r-arrow-counter-clockwise")}Дать ещё попытку</span> <a class="link" style="margin-left:8px">Открыть</a></td></tr>
          <tr><td><b>Темирлан Султанов</b></td><td class="muted">Не начат</td><td class="muted">—</td><td class="r muted">—</td><td></td></tr>
        </tbody></table>
        <div class="modalwrap"><div class="modal">
          <h3>Опубликовать изменения?</h3>
          <p>Вы изменили правильный ответ в вопросе 2. Тест уже сдали 2 ученика.</p>
          <div class="check"><span class="box">{icon("r-check")}</span><div><b>Пересчитать сданные работы</b><div class="muted" style="font-size:13px">Баллы 2 учеников пересчитаются по новому ответу. Старые оценки останутся в истории.</div></div></div>
          <div class="acts"><span class="btn">Отмена</span><span class="btn p">Опубликовать</span></div>
        </div></div>"""
s5 = shot("t-test-r", "Тест · Результаты и повторная публикация", "Пересдача одной кнопкой; исправленный ответ пересчитывает сданные работы.",
          "bilimspace.org/ru/courses/…/assessments/…?tab=results", "Содержание", results, [
              "«Дать ещё попытку» в строке ученика (+1 попытка этому ученику). Сейчас: 7–8 кликов через «Задания → Настройки → Исключения» (R2).",
              "«Аннулировать» остаётся только внутри попытки, с понятным текстом: его нельзя отменить.",
              "Новое: «Пересчитать сданные работы» при публикации исправленного ответа или баллов. Сейчас пересчёта нет — учитель правит баллы вручную по одной попытке. Журнал оценок только дописывается (старое остаётся в истории); проект — с архитектором.",
              "«Попытки» везде называются «Результаты».",
          ])

# ---------------- 6. journal: works ----------------
jhead = lambda view, acts: f"""        <div class="ph"><h1>Журнал</h1><div class="acts">{acts}</div></div>
        <div class="tools"><span class="seg">""" + "".join(f'<a{ON if v == view else ""}>{v}</a>' for v in ["Работы", "Уроки", "Прогресс"]) + f"""</span><span class="sel">{icon("r-calendar")}2-я четверть{icon("r-caret-down")}</span><span class="search" style="width:220px">{icon("r-magnifying-glass")}Найти ученика</span></div>"""
works = jhead("Работы", f'<span class="btn">{icon("r-question")}Обозначения</span><span class="btn">{icon("r-download-simple")}Скачать{icon("r-caret-down")}</span>') + f"""
        <div class="gb"><table class="tbl">
          <thead><tr><th>Ученик</th>
            <th><span class="colh"><span class="ty-test">{icon("r-list-checks")}</span>Тест: дроби</span><small>2 балла · 20 дек.</small></th>
            <th><span class="colh"><span class="ty-task">{icon("r-pencil-simple")}</span>Задачи на проценты</span><small>10 баллов · не опубликовано</small></th>
            <th><span class="colh"><span class="ty-file">{icon("r-upload-simple")}</span>Контрольная работа</span><small>20 баллов · 28 дек.</small></th>
            <th>Среднее</th><th class="r">За четверть</th></tr></thead>
          <tbody>
            <tr><td><b>Айбек Осмонов</b></td><td><span class="mk m5">5<small>2/2</small></span></td><td><span class="mk">4<small>8/10</small></span></td><td class="muted">—</td><td class="mk">4,5</td><td class="r"><span class="sug"><b>5</b><span class="q">предложено</span></span></td></tr>
            <tr><td><b>Элина Жумабаева</b></td><td><span class="mk">3<small>1/2</small></span></td><td><span class="chk">Проверить</span></td><td class="muted">—</td><td class="mk">3,0</td><td class="r"><span class="sug"><b>3</b><span class="q">предложено</span></span></td></tr>
            <tr><td><b>Темирлан Султанов</b></td><td><span class="mk m5">5<small>2/2</small></span></td><td><span class="chip warn">не сдано</span></td><td class="muted">—</td><td class="mk">5,0</td><td class="r"><span class="sug"><b>5</b>{icon("r-check-circle", "i", "width:15px;color:var(--ok)")}</span></td></tr>
          </tbody></table></div>"""
s6 = shot("t-journal-w", "Журнал · Работы", "Бывшие «Оценки»: тесты и задания по четвертям, оценки 2–5 рядом с баллами.",
          "bilimspace.org/ru/courses/…/journal?view=works", "Журнал", works, [
              "«Оценки» → «Журнал» с тремя видами: Работы · Уроки · Прогресс (class-journal.md).",
              "Четверть сверху (официальные даты, можно изменить). Схема 2–5 — системная схема: 87 % показываются как «5», баллы мелко рядом.",
              "«За четверть» предлагается из работ и уроков; учитель подтверждает (галочка). Подсказка объясняет правило.",
              "«Скачать»: журнал за четверть в PDF (как печатают в школе) и XLSX — чтобы перенести оценки в e-Kundoluk вручную (своего API у него нет).",
              "Таблица листается в своей рамке, имя закреплено (T4).",
          ])

# ---------------- 7. journal: lessons (owner j4: no attendance; columns = the course's own lessons) ----------------
cols = [("Обыкновенные дроби", "Урок"), ("Сравнение дробей", "Урок"), ("Проценты", "Видео"), ("Линейные уравнения", "Урок"), ("16 дек.", "Урок в классе")]
rows = [("Айбек Осмонов", ["d5", "d", "d", "d4", "5"]), ("Элина Жумабаева", ["d", "d3", "-", "-", "edit"]),
        ("Темирлан Султанов", ["d", "-", "-", "-", ""])]
DONE = icon("r-check", "i", "width:15px;color:var(--ok)")
def cell(v):
    if v == "edit":
        return '<td class="cell-edit"><span class="mk">4</span></td>'
    if v == "-":
        return '<td class="muted">—</td>'
    if v == "":
        return "<td></td>"
    if v.startswith("d"):
        m = v[1:]
        mk = f' <span class="mk{" m5" if m == "5" else ""}">{m}</span>' if m else ""
        return f"<td>{DONE}{mk}</td>"
    return f'<td><span class="mk{" m5" if v == "5" else ""}">{v}</span></td>'
th = "".join(f'<th><span class="lessonh">{a}<small>{b}</small></span></th>' for a, b in cols)
trs = "".join(f'<tr><td><b>{n}</b></td>{"".join(cell(v) for v in vals)}<td>{sum(1 for v in vals if v.startswith("d"))} из 4</td></tr>' for n, vals in rows)
lessons = jhead("Уроки", f'<span class="btn">{icon("r-download-simple")}Скачать{icon("r-caret-down")}</span><span class="btn">{icon("r-plus")}Урок в классе</span>') + f"""
        <div class="gb"><table class="tbl">
          <thead><tr><th>Ученик</th>{th}<th>Пройдено</th></tr></thead>
          <tbody>{trs}</tbody></table></div>
        <div class="hint">{DONE} урок пройден (отмечается само). Оценка 2–5 по желанию: клик по клетке, цифра <span class="kbd">2</span>–<span class="kbd">5</span>, стрелки — к соседней. Сохраняется сразу.</div>"""
s7 = shot("t-journal-l", "Журнал · Уроки", "Столбцы — уроки самого курса: кто прошёл и, если нужно, оценка учителя. Без отметок «н».",
          "bilimspace.org/ru/courses/…/journal?view=lessons", "Журнал", lessons, [
              "По ответу j4: посещаемости нет — платформа онлайн. Берём из журнала только то, что подходит нам.",
              "Столбец = урок или видео курса (модуль). «Пройдено» ставится само, когда ученик прошёл урок.",
              "Оценка 2–5 за урок — по желанию учителя, ввод с клавиатуры без кнопки «Сохранить».",
              "Учитель живого класса может добавить столбец «Урок в классе» с датой — только для оценки.",
              "Оценки за уроки входят в «За четверть» вместе с работами (правило — в подсказке).",
          ])

# ---------------- 8. journal: progress ----------------
prog_rows = [
    ("Элина Жумабаева", 5, 12, "9 дней назад", "0", "132", "dn", "125–150", '<span class="chip warn">Нет активности 9 дней</span>'),
    ("Темирлан Султанов", 7, 12, "вчера", "14", "158", "dn", "145–170", '<span class="chip warn">Балл падает</span>'),
    ("Айбек Осмонов", 11, 12, "сегодня", "46", "171", "up", "165–190", ""),
]
ptr = ""
for n, done, tot, last, prac, mock, tr, fc, flag in prog_rows:
    arrow = icon("r-trend-up") if tr == "up" else icon("r-trend-down")
    ptr += f"""<tr><td><b>{n}</b>{"<div style='margin-top:4px'>" + flag + "</div>" if flag else ""}</td><td><span class="bar"><i style="width:{round(done / tot * 100)}%"></i></span>{done} из {tot}</td><td>{last}</td><td class="r">{prac}</td><td class="r"><span class="tr-{tr}">{arrow}</span> {mock}</td><td class="r">{fc}</td></tr>"""
progress = jhead("Прогресс", "") + f"""
        <table class="tbl"><thead><tr><th>Ученик</th><th>Уроки</th><th>Последний вход</th><th class="r">Практика за неделю</th><th class="r">Пробный ОРТ</th><th class="r">Прогноз</th></tr></thead>
        <tbody>{ptr}</tbody></table>"""
s8 = shot("t-journal-p", "Журнал · Прогресс", "Кому нужна помощь — сверху. Одна строка на ученика.",
          "bilimspace.org/ru/courses/…/journal?view=progress", "Журнал", progress, [
              "Сводка по каждому ученику: уроки пройдены, последний вход, практика за неделю, последний пробный ОРТ со стрелкой, «Прогноз».",
              "Сначала те, кому нужно внимание: нет активности 7+ дней или балл падает.",
              "Клик по строке открывает страницу ученика (она уже есть в «Ученики»).",
          ])

# ---------------- 9. assignment page with the same menu ----------------
assign = f"""        <div class="crumb"><a>Содержание</a> / <a>Дроби и проценты</a> / Задачи на проценты</div>
        <div class="ph" style="margin-bottom:12px"><h1>Задачи на проценты</h1><span class="chip ok" style="margin-top:6px">Опубликовано</span><div class="acts"><span class="btn">{icon("r-pencil-simple")}Изменить</span><span class="btn ic">{icon("r-dots-three")}</span><span class="btn p">Проверить работы · 1</span></div></div>
        <div class="facts"><span>{icon("r-pencil-simple")}Текстовый ответ</span><span>10 баллов</span><span>{icon("r-calendar")}до 22 дек., 23:59</span><span>Оценки публикуются вручную</span></div>
        <div class="tabs"><a class="on">Работы <span class="n">1</span></a><a>Инструкция</a><a>Настройки</a></div>
        <table class="tbl"><thead><tr><th>Ученик</th><th>Состояние</th><th>Сдано</th><th class="r">Оценка</th><th></th></tr></thead><tbody>
          <tr><td><b>Элина Жумабаева</b></td><td><span class="chip co">Ждёт проверки</span></td><td>19 дек., 14:19</td><td class="r muted">—</td><td class="r"><span class="btn s">Проверить</span></td></tr>
          <tr><td><b>Айбек Осмонов</b></td><td>Оценено</td><td>18 дек., 20:02</td><td class="r">4 <span class="muted">(8 из 10)</span></td><td class="r"><a class="link">Открыть</a></td></tr>
          <tr><td><b>Темирлан Султанов</b></td><td class="muted">Не сдано</td><td class="muted">—</td><td class="r muted">—</td><td class="r"><span class="btn s">{icon("r-clock")}Продлить срок</span></td></tr>
        </tbody></table>"""
s9 = shot("t-task", "Задание (не тест)", "То же меню курса, что и на «Содержании» — в v1 здесь было укороченное меню.",
          "bilimspace.org/ru/courses/…/assignments/…", "Содержание", assign, [
              "Почему меню отличались: в v1 это было сокращение рисунка; в приложении страницы результатов (/attempts) и конструктор шаблона теряют меню курса. Теперь меню одно везде.",
              "Крошки по структуре курса (модуль), а не всегда «Задания».",
              "Вкладки «Работы · Инструкция · Настройки», главная кнопка «Проверить работы» (ответ 4). «Продлить срок» — одному ученику прямо из строки.",
          ])

# ---------------- phones ----------------
PTOP = f"""<div class="p-top"><span class="brand"><svg><use href="#crest"/></svg></span><span class="areasw">Преподавание{icon("r-caret-down")}</span><span class="av" style="margin-left:auto">ГМ</span></div>"""
PCOURSE = f"""<div style="display:flex;gap:10px;align-items:center"><span class="tile" style="color:var(--m-math);width:36px;height:36px"><svg style="width:22px;height:22px"><use href="#d-math-operations"/></svg></span><div><b style="font-size:15px">Математика, 11 класс</b><div class="muted" style="font-size:12.5px">Опубликован · 3 ученика</div></div></div>"""
def mrow(n, pick, done=True):
    btns = "".join(f'<span class="{"on" if v == pick else ""}">{v}</span>' for v in ["2", "3", "4", "5"])
    st = icon("r-check", "i", "width:15px;color:var(--ok)") if done else '<span class="muted" style="font-size:12.5px">не прошёл</span>'
    return f'<div class="prow"><span class="nm">{n}<div>{st}</div></span><div class="mbtn">{btns}</div></div>'
phone1 = f"""<div class="phone">{PTOP}<div class="p-body">{PCOURSE}
        <div class="secbtn">{icon("r-list")}Журнал · Уроки{icon("r-caret-down", "c")}</div>
        <div class="lnav"><span class="btn">{icon("r-caret-left")}</span><div class="grow"><b>Сравнение дробей</b><small>Урок · прошли 2 из 3</small></div><span class="btn">{icon("r-caret-right")}</span></div>
        {mrow("Айбек Осмонов", "")}{mrow("Элина Жумабаева", "3")}{mrow("Темирлан Султанов", "", done=False)}
      </div><div class="cap">Уроки на телефоне: один урок за раз, оценка 2–5 по желанию</div></div>"""
phone2 = f"""<div class="phone">{PTOP}<div class="p-body">{PCOURSE}
        <div class="secbtn">{icon("r-list")}Содержание{icon("r-caret-down", "c")}</div>
        <div class="crumb" style="margin:0 0 6px">Дроби и проценты</div>
        <h1>Тест: дроби</h1>
        <div style="display:flex;gap:6px;margin:-4px 0 12px"><span class="chip ok">Опубликован</span><span class="chip warn">Есть изменения</span></div>
        <div class="tabs" style="overflow-x:auto;margin-bottom:12px"><a class="on">Вопросы</a><a>Настройки</a><a>Результаты</a><a>Статистика</a></div>
        <div class="qc" style="padding:12px 14px"><div class="qh"><b>1</b>Выбор ответа · 1 балл<span class="end">{DOTS}</span></div><div class="stem">Какая дробь больше: {F34} или {F23}?</div>
          <div class="ans"><div class="ok">{icon("r-check")}{F34}</div><div><span class="radio"></span>{F23}</div></div></div>
        <div style="display:flex;gap:8px;margin-top:14px"><span class="btn" style="flex:1;justify-content:center;height:44px">{icon("r-plus")}Вопрос</span><span class="btn p" style="flex:1;justify-content:center;height:44px">Опубликовать</span></div>
      </div><div class="cap">Тест на телефоне: те же вкладки, кнопки внизу</div></div>"""
phones = f"""
<section class="shot" id="phones">
  <h2>Телефон, 375 px</h2>
  <p class="sub">Кнопка раздела открывает меню курса снизу (как в v1, ответ 5).</p>
  <div class="phones">{phone1}{phone2}</div>
</section>"""

questions_sec = """
<section class="qs" id="questions">
  <h2>Вопросы владельцу (v2)</h2>
  <ol>
    <li><b>Строить по v2?</b> Следующий шаг — сборка по частям: каркас и меню → курс, содержание и тест → журнал и задание → организация → админ-панель. Рекомендую: да.</li>
    <li><b>«Задания» оставить отдельным пунктом меню</b> (все тесты и задания со сроками в одном списке), а работу с оценками — в «Журнале». Рекомендую: да; другой вариант — убрать «Задания» и показывать этот список во вкладке «Работы» журнала.</li>
    <li><b>Оценка за четверть</b> предлагается автоматически (работы + оценки за уроки), учитель подтверждает. Рекомендую: да.</li>
    <li><b>«Уроки» по урокам курса</b>, а не по датам (j4: без посещаемости); столбец «Урок в классе» — только по желанию учителя. Рекомендую: да.</li>
    <li><b>«Пересчитать сданные работы»</b> включено по умолчанию при исправлении ответа. Рекомендую: да; старые оценки остаются в истории.</li>
    <li><b>Вопросы ОРТ правятся прямо в тесте</b> (структура закреплена). Рекомендую: да; эталонные снимки ОРТ переутверждаются.</li>
  </ol>
  <p class="muted" style="margin-top:16px">Ответы на вопросы журнала, рейтинга, обсуждений и рассылки — на странице обзора (owner review 20 Dec).</p>
</section>"""

header = """
<div class="sheet">
<header>
  <h1>Кабинет преподавателя: вариант 2</h1>
  <p>Вариант 1 одобрен (все шесть ответов). Здесь — что добавилось после трёх проверок 20 декабря: одно меню курса на всех страницах, один экран теста (вопросы, настройки, результаты, статистика), пересдача и пересчёт, редактор для тестов ОРТ, «Журнал» вместо «Оценок» (без посещаемости, по ответу j4). Данные — пример из тестового курса.</p>
</header>
<nav class="nav" aria-label="Экраны">
  <a href="#t-course">Содержание</a><a href="#t-test-q">Тест: вопросы</a><a href="#t-test-ort">Тест ОРТ</a><a href="#t-test-s">Тест: настройки</a><a href="#t-test-r">Тест: результаты</a><a href="#t-journal-w">Журнал: работы</a><a href="#t-journal-l">Журнал: уроки</a><a href="#t-journal-p">Журнал: прогресс</a><a href="#t-task">Задание</a><a href="#phones">Телефон</a><a href="#questions">Вопросы</a>
</nav>"""

v1note = """
<div class="v1note">Без изменений с варианта 1 (уже одобрены): «Мои курсы» списком, обзор организации, обзор админ-панели, меню снизу у организации — <a class="link" href="https://claude.ai/artifact/5gapfVU3xzPYejQRjdLMKY" target="_blank" rel="noopener">вариант 1</a>. Добавится по проверке R1: у организации — открыть общий банк вопросов и история импорта списков.</div>"""

body = header + s1 + s2 + s3 + s4 + s5 + s6 + s7 + s8 + s9 + phones + v1note + questions_sec + "\n</div>\n"
svg_defs = v1[style_end:v1.index('<div class="sheet">')]  # "</style>" + symbols + crest
out = head + EXTRA_CSS + svg_defs + body
(SRC / "tpl_v2.html").write_text(out)
print("ok", len(out))
