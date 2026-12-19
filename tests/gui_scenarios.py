"""Сквозные сценарии GUI «ЛигаСпорт» с автоматическими скриншотами (ПР № 10, 11).

Предусловия: база развёрнута из sql/deploy.sql на чистом наборе данных,
приложение запущено (python app/app.py). Запуск:
    python tests/gui_scenarios.py [http://127.0.0.1:5000] [каталог_скриншотов]
Каждый шаг проверяет ожидаемое сообщение интерфейса; при расхождении
сценарий завершается с ошибкой и указанием шага.
"""
import os
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "docs", "screenshots")
PASSWORD = os.environ.get("LIGASPORT_TEST_PASSWORD", "ligasport_test")
os.makedirs(OUT, exist_ok=True)
results = []


def trim(path):
    """Обрезает пустой фон под содержимым страницы."""
    from PIL import Image, ImageChops
    img = Image.open(path).convert("RGB")
    bg = Image.new("RGB", img.size, img.getpixel((img.width - 1, img.height - 1)))
    box = ImageChops.difference(img, bg).getbbox()
    if box:
        img.crop((0, 0, img.width, min(img.height, box[3] + 24))).save(path)


def shot(page, name, full=True):
    path = os.path.join(OUT, name + ".png")
    page.screenshot(path=path, full_page=full)
    trim(path)


def expect_flash(page, step, kind, text):
    flashes = page.locator(f".flash.{kind}")
    got = " | ".join(flashes.all_inner_texts())
    ok = text in got
    results.append((step, kind, text, got, ok))
    print(("OK  " if ok else "FAIL"), step, "->", got or "(нет сообщения)")
    if not ok:
        raise SystemExit(f"Шаг {step}: ожидалось {kind} «{text}», получено «{got}»")


def login(page, user, password=PASSWORD):
    page.goto(BASE + "/logout")
    page.fill("#login", user)
    page.fill("#password", password)
    page.click("button[type=submit]")


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("LIGASPORT_BROWSER", "chrome"))
        page = browser.new_page(viewport={"width": 1280, "height": 760}, locale="ru-RU")

        # С1. Вход: ошибка пароля и успешный вход организатора
        page.goto(BASE + "/login")
        shot(page, "01_login")
        login(page, "org_ivanov", "wrong-password")
        expect_flash(page, "С1.1 неверный пароль", "error", "Неверный логин или пароль")
        shot(page, "02_login_error")
        login(page, "org_ivanov")
        page.wait_for_selector("text=Мои турниры")
        shot(page, "03_organizer_home", full=False)

        # С2. Просмотр и поиск турниров
        page.goto(BASE + "/tournaments")
        page.fill("#q", "кубок")
        page.select_option("#status", "registration")
        page.click("text=Найти")
        shot(page, "04_tournaments_filter")
        page.goto(BASE + "/tournaments/2")
        shot(page, "05_tournament_calendar")
        page.goto(BASE + "/tournaments/2?tab=table")
        shot(page, "06_tournament_table")

        # С3. Создание турнира: ошибка CHECK, затем успешное создание и редактирование
        page.goto(BASE + "/tournaments/new")
        page.fill("#name", "Весенний кубок 2027")
        page.fill("#sport", "футбол")
        page.select_option("#format", "knockout")
        page.fill("#start_date", "2027-05-10")
        page.fill("#end_date", "2027-04-10")
        page.click("text=Сохранить")
        expect_flash(page, "С3.1 дата окончания раньше начала", "error", "дата окончания турнира не может быть раньше даты начала")
        shot(page, "07_tournament_check_error")
        page.fill("#end_date", "2027-06-10")
        page.click("text=Сохранить")
        expect_flash(page, "С3.2 турнир создан", "ok", "создан")
        shot(page, "08_tournament_created")
        page.click("text=Редактировать")
        page.select_option("#status", "registration")
        page.check("input[name=registration_open]")
        page.click("text=Сохранить")
        expect_flash(page, "С3.3 турнир изменён", "ok", "Изменения турнира сохранены")
        shot(page, "09_tournament_edited")

        # С4. Календарь: пересечение по времени (триггер) и успешное добавление
        page.goto(BASE + "/tournaments/2/matches/new")
        page.select_option("#home", label="Северный ветер")
        page.select_option("#away", label="Торпедо-Любитель")
        page.fill("#scheduled_at", "2026-12-05T10:00")
        page.fill("#round_no", "6")
        page.fill("#venue", "Стадион «Северный»")
        page.select_option("#referee", index=5)
        page.click("text=Добавить в календарь")
        expect_flash(page, "С4.1 команда занята", "error", "в пределах 2 часов")
        shot(page, "10_match_conflict")
        page.fill("#scheduled_at", "2026-12-13T11:00")
        page.click("text=Добавить в календарь")
        expect_flash(page, "С4.2 матч добавлен", "ok", "Матч добавлен в календарь")

        # С5. Перенос матча процедурой и запись в журнал триггером
        page.goto(BASE + "/matches/16/reschedule")
        page.fill("#new_time", "2026-12-12T13:00")
        page.fill("#reason", "Покрытие манежа отремонтировано, матч назначен на 12.12")
        shot(page, "11_reschedule_form")
        page.click("text=Применить")
        expect_flash(page, "С5.1 матч перенесён", "ok", "Матч перенесён")
        shot(page, "12_rescheduled_history")

        # С6. Рассмотрение заявки организатором своего турнира (триггер журнала)
        login(page, "org_belova")
        page.goto(BASE + "/tournaments/3?tab=apps")
        shot(page, "13_applications_review")
        page.locator("tr", has_text="Атлант").get_by_role("button", name="Одобрить").click()
        expect_flash(page, "С6.1 заявка одобрена", "ok", "Заявка одобрена")
        shot(page, "14_application_approved")

        # С7. Судья: протокол, удаление события, проверка счёта, отправка
        login(page, "ref_orlov")
        shot(page, "15_referee_home")
        page.goto(BASE + "/matches/14")
        page.select_option("#player_id", "31")
        page.select_option("#event_type", "yellow_card")
        page.fill("#minute", "52")
        page.fill("#comment", "Задержка мяча")
        page.click("text=Добавить событие >> nth=-1")
        expect_flash(page, "С7.1 событие добавлено", "ok", "Событие добавлено")
        shot(page, "16_protocol_draft")
        page.locator("tr", has_text="Задержка мяча").get_by_role("link", name="Удалить").click()
        shot(page, "17_event_delete_confirm")
        page.click("button:has-text('Удалить')")
        expect_flash(page, "С7.2 событие удалено", "ok", "Событие удалено")
        page.fill("input[name=home_score]", "2")
        page.click("text=Сохранить счёт")
        page.click("text=Отправить протокол командам")
        expect_flash(page, "С7.3 счёт не совпадает", "error", "не совпадает с голами")
        shot(page, "18_protocol_send_error")
        page.fill("input[name=home_score]", "1")
        page.click("text=Сохранить счёт")
        page.click("text=Отправить протокол командам")
        expect_flash(page, "С7.4 протокол отправлен", "ok", "Протокол отправлен")
        shot(page, "19_protocol_sent")

        # С8. Капитан: подтверждение протокола процедурой и пересчёт таблицы
        login(page, "cap_gusev")
        shot(page, "20_captain_home")
        page.click("text=Рассмотреть")
        shot(page, "21_captain_protocol")
        page.click("text=Подтвердить протокол")
        expect_flash(page, "С8.1 протокол подтверждён", "ok", "Протокол подтверждён")
        page.goto(BASE + "/tournaments/2?tab=table")
        shot(page, "22_table_recalculated")

        # С9. Капитан: спор без обоснования и с обоснованием
        login(page, "cap_romanov")
        page.goto(BASE + "/matches/14")
        page.click("text=Оспорить")
        expect_flash(page, "С9.1 спор без обоснования", "error", "необходимо указать обоснование")
        shot(page, "23_dispute_error")
        page.fill("#comment", "Гол засчитан после финального свистка")
        page.click("text=Оспорить")
        expect_flash(page, "С9.2 протокол оспорен", "ok", "Протокол оспорен")

        # С10. Капитан: состав заявки, ошибка уникальности номера, удаление с подтверждением
        login(page, "cap_medvedev")
        page.goto(BASE + "/applications/13")
        page.select_option("#player_id", "34")
        page.fill("#shirt_number", "24")
        page.click("button:has-text('Добавить')")
        expect_flash(page, "С10.1 номер занят", "error", "игровой номер уже занят")
        shot(page, "24_roster_unique_error")
        page.select_option("#player_id", "34")
        page.fill("#shirt_number", "31")
        page.click("button:has-text('Добавить')")
        expect_flash(page, "С10.2 игрок добавлен", "ok", "Игрок добавлен")
        shot(page, "25_roster_added")
        page.locator("tr", has_text="Филиппов").get_by_role("link", name="Исключить").click()
        shot(page, "26_roster_delete_confirm")
        page.click("button:has-text('Исключить')")
        expect_flash(page, "С10.3 игрок исключён", "ok", "исключён из состава")

        # С11. Капитан: удаление из одобренной заявки отклоняется триггером
        login(page, "cap_gusev")
        page.goto(BASE + "/applications/8")
        page.locator("tr", has_text="Титов").get_by_role("link", name="Исключить").click()
        page.click("button:has-text('Исключить')")
        expect_flash(page, "С11.1 состав одобренной заявки", "error", "изменять нельзя")
        shot(page, "27_roster_approved_error")

        # С12. Капитан: подача заявки процедурой sp_submit_application
        login(page, "cap_novikov")
        page.goto(BASE + "/tournaments/3")
        page.click("text=Подать заявку")
        for pid, num in ((8, 1), (9, 4), (10, 5), (11, 8), (12, 10), (13, 9)):
            page.check(f"input[name=p{pid}]")
            page.fill(f"input[name=n{pid}]", str(num))
        shot(page, "28_apply_form")
        page.click("text=Подать заявку >> nth=-1")
        expect_flash(page, "С12.1 заявка подана", "ok", "Заявка подана")
        shot(page, "29_application_submitted")

        # С13. Различие ролей: капитан и судья не управляют матчем, СУБД отклоняет прямой вызов
        page.goto(BASE + "/matches/15")
        shot(page, "30_captain_match_view")
        page.goto(BASE + "/matches/15/reschedule")
        page.check("input[value=cancel]")
        page.fill("#reason", "Попытка капитана отменить матч")
        page.click("text=Применить")
        expect_flash(page, "С13.1 капитан не может перенести матч", "error", "запрещено выполнять sp_reschedule_match")
        shot(page, "31_captain_forbidden")
        login(page, "ref_sidorov")
        page.goto(BASE + "/history")
        expect_flash(page, "С13.2 судья не видит журнал", "error", "журнал статусов")
        shot(page, "32_referee_forbidden_history")

        # С14. Журнал статусов: записи, созданные триггером при действиях разных ролей
        login(page, "org_ivanov")
        page.goto(BASE + "/matches/15")
        shot(page, "33_organizer_match_view")
        page.goto(BASE + "/history")
        shot(page, "34_status_history")

        # С18 (выполняется до С15, пока спор не решён). Перечень матчей судьи без утверждённого протокола (З-07)
        login(page, "ref_sidorov")
        page.click("text=Только без утверждённого протокола")
        shot(page, "47_referee_open_matches")

        login(page, "org_ivanov")
        # С15. Рассмотрение спора организатором (ПР № 13, замечание З-01)
        page.goto(BASE + "/matches/12")
        page.click("text=Утвердить результат")
        expect_flash(page, "С15.1 решение без обоснования", "error", "Укажите обоснование решения по спору")
        page.fill("#resolve_comment", "Видеозапись подтверждает, что положения вне игры не было")
        shot(page, "43_dispute_resolve_form")
        page.click("text=Утвердить результат")
        expect_flash(page, "С15.2 спор решён", "ok", "Спор решён в пользу результата")
        shot(page, "44_dispute_resolved")

        # С16. Итоговый отчёт по турниру (З-02) и пересчёт таблицы (З-08)
        page.goto(BASE + "/tournaments/2?tab=summary")
        shot(page, "45_tournament_summary")
        page.goto(BASE + "/tournaments/2?tab=table")
        page.click("text=Пересчитать таблицу")
        expect_flash(page, "С16.1 таблица пересчитана", "ok", "пересчитаны")
        shot(page, "46_table_recalc")

        # С17. Ограничение длины поля (З-06)
        page.goto(BASE + "/tournaments/new")
        page.fill("#name", "Т" * 160)
        typed = len(page.input_value("#name"))
        ok = typed == 150
        results.append(("С17.1 поле ограничено 150 символами", "ok", "150", str(typed), ok))
        print(("OK  " if ok else "FAIL"), "С17.1 поле названия принимает", typed, "символов")

        # С19. Открытые данные StatsBomb: турниры групп Кубка Америки 2024 (курсовая работа)
        login(page, "cap_kozlov")
        page.goto(BASE + "/tournaments?q=Америки")
        shot(page, "50_open_tournaments")
        page.goto(BASE + "/tournaments/102")
        shot(page, "51_open_calendar")
        page.goto(BASE + "/tournaments/101?tab=table")
        shot(page, "52_open_table")
        page.goto(BASE + "/tournaments/101?tab=scorers")
        shot(page, "53_open_scorers")
        page.goto(BASE + "/matches/1011")
        shot(page, "54_open_match_own_goal")
        page.goto(BASE + "/tournaments/101?tab=summary")
        shot(page, "55_open_summary")
        txt = page.locator(".kv").inner_text()
        ok = "Аргентина (9 очк.)" in txt and "Lautaro" in txt
        results.append(("С19.1 итоги группы A по открытым данным", "ok", "Аргентина 9", txt, ok))
        print(("OK  " if ok else "FAIL"), "С19.1 итоги группы A:", " ".join(txt.split())[:150])

        browser.close()
    passed = sum(1 for r in results if r[4])
    print(f"Проверок: {len(results)}, успешно: {passed}")


if __name__ == "__main__":
    main()
