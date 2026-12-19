"""Параметры подключения приложения «ЛигаСпорт».

Значения берутся из переменных окружения, а при их отсутствии из файла
app/settings.ini (если он создан по образцу settings.example.ini).
Логин и пароль пользователя СУБД здесь не хранятся: каждый пользователь
вводит их на странице входа, и приложение подключается к базе от его имени.
"""
import configparser
import os
import secrets

_HERE = os.path.dirname(os.path.abspath(__file__))
_ini = configparser.ConfigParser()
_ini.read(os.path.join(_HERE, "settings.ini"), encoding="utf-8")


def _get(name, default):
    env = os.environ.get("LIGASPORT_" + name.upper())
    if env:
        return env
    return _ini.get("ligasport", name, fallback=default)


DB_HOST = _get("db_host", "localhost")
DB_PORT = int(_get("db_port", "5432"))
DB_NAME = _get("db_name", "ligasport")
APP_HOST = _get("app_host", "127.0.0.1")
APP_PORT = int(_get("app_port", "5000"))
# Ключ подписи cookie сеанса; если не задан, генерируется при каждом запуске.
SECRET_KEY = _get("secret_key", "") or secrets.token_hex(32)
# Часовой пояс отображения дат и времени.
TIMEZONE = _get("timezone", "Europe/Moscow")
