import json
import re
from datetime import datetime
import pandas as pd
import requests
import streamlit as st
from openai import OpenAI

# ==========================================
# НАСТРОЙКА СТРАНИЦЫ
# ==========================================
st.set_page_config(
    page_title="ИИ-тренажёр СП+ПИН | Seltfar",
    page_icon="💊",
    layout="wide",
)

# ==========================================
# БАЗА СЦЕНАРИЕВ ИЗ ПИСЬМА
# ==========================================
SCENARIOS = {
    "aviruspray_galoprop": {
        "title": "Авируспрей vs Галопроп",
        "drug": "Авируспрей",
        "competitor": "Галопроп",
        "indication": "Боль в горле у детей с 2 лет",
        "doctor_name": "Асель Аскаровна",
        "doctor_bio": (
            "Педиатр, 12 лет стажа, плотный поток пациентов. "
            "Обычно назначает детям с 2 лет при боли в горле **Галопроп**. "
            "Ценит время, не любит споры и навязчивые продажи, но прислушивается к клинической логике."
        ),
        "opening_line": "Здравствуйте. У меня буквально 3 минуты до следующего пациента, слушаю вас.",
        "stages": {
            "S": "Узнать, какие спреи от боли в горле врач рекомендует детям с 2 лет (ответ врача: Галопроп).",
            "P_fact": (
                "Напомнить по инструкции: Галопроп в основном оказывает увлажняющее действие "
                "на слизистую ротовой полости, снижая чувство сухости, но на приёме обычно есть "
                "признаки воспаления (гиперемия, отёк). Если не остановить воспаление на уровне "
                "ротоглотки, бактериальный или вирусный процесс может прогрессировать."
            ),
            "P_q": (
                "Спросить, к каким осложнениям ВДП приведёт простое увлажнение без остановки "
                "воспаления (ожидаемый ответ: присоединение бактериальной инфекции, расширение зоны воспаления)."
            ),
            "I_1": (
                "Спросить, какие симптомы появятся при расширении зоны воспаления или вторичной "
                "бактериальной инфекции — тонзиллит, ларингит (состояние утяжеляется, температура, усиление кашля)."
            ),
            "I_2": (
                "Подвести к нагрузке на врача: при таких симптомах неизбежны повторные вызовы "
                "на дом и рост числа детей на приёме."
            ),
            "N": (
                "Спросить, рекомендовала бы врач препарат, который помимо увлажнения обладает "
                "противовоспалительным и заживляющим действием для быстрого выздоровления без риска осложнений."
            ),
        },
    },
    "aviruspray_tanflex": {
        "title": "Авируспрей vs Танфлекс",
        "drug": "Авируспрей",
        "competitor": "Танфлекс",
        "indication": "Боль в горле у детей с 2 лет",
        "doctor_name": "Асель Аскаровна",
        "doctor_bio": (
            "Педиатр, 12 лет стажа, плотный поток пациентов. "
            "Привыкла назначать детям с 2 лет при боли в горле **Танфлекс**. "
            "Считает препарат проверенным; не любит, когда критикуют её выбор в лоб."
        ),
        "opening_line": "Добрый день. Проходите, но у меня совсем немного времени — через пару минут приём.",
        "stages": {
            "S": "Узнать, какие спреи от боли в горле врач рекомендует детям с 2 лет (ответ врача: Танфлекс).",
            "P_fact": (
                "Напомнить по инструкции: Танфлекс содержит спирт и применяется часто (каждые 1,5–2 часа). "
                "При попадании на воспалённую слизистую горла ребёнка спирт вызывает жжение и локальный "
                "дискомфорт, нарушает естественную выработку защитной слизи и подсушивает слизистую, "
                "усугубляя воспаление."
            ),
            "P_q": (
                "Спросить, к каким последствиям приведёт препарат, который подсушивает слизистую и нарушает "
                "выработку защитной слизи на воспалённом нежном горле ребёнка (затягивание выздоровления, "
                "присоединение бактериальной инфекции)."
            ),
            "I_1": (
                "Спросить, какие симптомы появятся при присоединении вторичной бактериальной инфекции — "
                "тонзиллит, ларингит (утяжеление состояния, температура, усиление кашля)."
            ),
            "I_2": (
                "Подвести к нагрузке на врача: неизбежны повторные вызовы на дом и увеличение числа детей на приёме."
            ),
            "N": (
                "Спросить, рекомендовала бы врач препарат без спирта, из натуральных компонентов, "
                "с противовоспалительным действием, который восстанавливает выработку защитной слизи "
                "и увлажняет слизистую горла."
            ),
        },
    },
    "sinomarin_isotonic": {
        "title": "Синомарин vs Аквамарис / Аквалор",
        "drug": "Синомарин",
        "competitor": "Аквамарис или Аквалор (изотонические растворы 0,9%)",
        "indication": "Снятие заложенности носа",
        "doctor_name": "Асель Аскаровна",
        "doctor_bio": (
            "Педиатр, 12 лет стажа. Для снятия заложенности носа обычно рекомендует "
            "изотонические растворы морской воды (**Аквамарис** или **Аквалор**). "
            "Реагирует позитивно только на аргументированный и тактичный диалог."
        ),
        "opening_line": "Здравствуйте. Слушаю вас, только постарайтесь покороче — много пациентов в коридоре.",
        "stages": {
            "S": "Узнать, какие препараты морской воды врач рекомендует для снятия заложенности носа (ответ: Аквамарис или Аквалор).",
            "P_fact": (
                "Подтвердить, что изотонические растворы хороши для промывания и увлажнения. "
                "Но концентрация соли в них 0,9% (как в клетках и межклеточном пространстве). "
                "Для снятия отёка нужна более высокая концентрация соли — тогда за счёт осмоса жидкость "
                "выходит из отёчной слизистой в полость носа и отёк уменьшается. Поэтому изотонические "
                "растворы не снимают отёк и не устраняют заложенность."
            ),
            "P_q": (
                "Спросить, к каким осложнениям может привести только промывание и увлажнение без снятия "
                "заложенности носа (распространение воспаления на соседние носовые пазухи, уши и дыхательные пути)."
            ),
            "I_1": (
                "Уточнить: при развитии гайморита или отита состояние ребёнка станет тяжелее и потребует "
                "более серьёзной терапии."
            ),
            "I_2": (
                "Подвести к нагрузке на врача: ухудшение состояния — это повторные вызовы на дом, "
                "дополнительное наблюдение за маленьким пациентом и очереди на приёме."
            ),
            "N": (
                "Спросить, рекомендовала бы врач препарат с гипертоническим солевым раствором 2,3%, "
                "который не только промывает и увлажняет, но главное — снимает заложенность за счёт осмоса "
                "и снижает риск серьёзных осложнений (гайморит, отит)."
            ),
        },
    },
}


# ==========================================
# ИНИЦИАЛИЗАЦИЯ КЛИЕНТОВ И СЕКРЕТОВ
# ==========================================
def get_secret(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, default)).strip()
    except Exception:
        return default


@st.cache_resource
def get_openrouter_client() -> OpenAI | None:
    api_key = get_secret("OPENROUTER_API_KEY")
    if not api_key:
        return None
    return OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
    )


def _get_jsonbin_config():
    bin_id = get_secret("JSONBIN_BIN_ID")
    api_key = get_secret("JSONBIN_API_KEY")
    if not bin_id or not api_key:
        return None, None
    url = f"https://api.jsonbin.io/v3/b/{bin_id}"
    headers = {
        "Content-Type": "application/json",
        "X-Master-Key": api_key,
    }
    return url, headers


# ==========================================
# УПРАВЛЕНИЕ ОБЛАЧНЫМ ХРАНИЛИЩЕМ (JSONBIN) И ПАРОЛЯМИ
# ==========================================
def _read_bin_raw() -> list[dict]:
    url, headers = _get_jsonbin_config()
    if not url or not headers:
        return []
    resp = requests.get(f"{url}/latest", headers=headers, timeout=10)
    resp.raise_for_status()
    data = resp.json().get("record", [])
    return data if isinstance(data, list) else []


def _write_bin_raw(items: list[dict]):
    url, headers = _get_jsonbin_config()
    if not url or not headers:
        return
    payload = items if items else [{"init": True}]
    resp = requests.put(url, headers=headers, json=payload, timeout=10)
    resp.raise_for_status()


def _clean_records(raw_data: list[dict]) -> list[dict]:
    return [
        r for r in raw_data
        if isinstance(r, dict) and not r.get("init") and not r.get("_config")
    ]


@st.cache_data(ttl=15)
def get_passwords() -> tuple[str, str]:
    default_app_pass = get_secret("APP_PASSWORD", "seltfar2026")
    default_admin_pass = get_secret("ADMIN_PASSWORD", "admin123")
    try:
        raw = _read_bin_raw()
        for item in raw:
            if isinstance(item, dict) and item.get("_config"):
                app_p = str(item.get("app_password") or default_app_pass).strip()
                adm_p = str(item.get("admin_password") or default_admin_pass).strip()
                return app_p, adm_p
    except Exception:
        pass
    return default_app_pass, default_admin_pass


def update_passwords_in_db(new_app_pass: str, new_admin_pass: str) -> tuple[bool, str]:
    url, headers = _get_jsonbin_config()
    if not url or not headers:
        return False, "JSONbin не подключён — смена пароля невозможна."
    try:
        raw = _read_bin_raw()
        records = _clean_records(raw)
        config_obj = {
            "_config": True,
            "app_password": new_app_pass.strip(),
            "admin_password": new_admin_pass.strip(),
            "updated_at": datetime.now().isoformat(),
        }
        _write_bin_raw([config_obj] + records)
        get_passwords.clear()
        return True, "Пароли успешно обновлены и сохранены."
    except Exception as e:
        return False, f"Ошибка сохранения паролей: {e}"


def save_result_to_db(employee_name: str, scenario_key: str, score: int, evaluation: str, transcript: list[dict]):
    rec_id = str(int(datetime.now().timestamp() * 1000))
    record = {
        "id": rec_id,
        "created_at": datetime.now().isoformat(),
        "employee_name": employee_name.strip() or "Без имени",
        "scenario_key": scenario_key,
        "scenario_title": SCENARIOS[scenario_key]["title"],
        "score": score,
        "evaluation": evaluation,
        "transcript": transcript,
    }

    url, headers = _get_jsonbin_config()
    if url and headers:
        try:
            raw = _read_bin_raw()
            configs = [r for r in raw if isinstance(r, dict) and r.get("_config")]
            current_list = _clean_records(raw)
            current_list.insert(0, record)

            _write_bin_raw(configs + current_list)
            return True, "Результат сохранён в облако."
        except Exception as e:
            st.session_state.local_results.insert(0, {"id": f"local_{rec_id}", **record})
            return False, f"Ошибка сохранения ({e}). Сохранено локально в текущей сессии."
    else:
        st.session_state.local_results.insert(0, {"id": f"local_{rec_id}", **record})
        return False, "JSONbin не настроен. Сохранено локально в текущей сессии."


def fetch_results_from_db():
    url, headers = _get_jsonbin_config()
    if url and headers:
        try:
            raw = _read_bin_raw()
            return _clean_records(raw), None
        except Exception as e:
            return st.session_state.local_results, f"Не удалось загрузить данные: {e}"
    return st.session_state.local_results, "Показаны локальные записи (JSONbin не настроен)."


def delete_single_result(record_id):
    if isinstance(record_id, str) and record_id.startswith("local_"):
        st.session_state.local_results = [
            r for r in st.session_state.local_results if r.get("id") != record_id
        ]
        return True, "Локальная запись удалена."

    url, headers = _get_jsonbin_config()
    if url and headers:
        try:
            raw = _read_bin_raw()
            configs = [r for r in raw if isinstance(r, dict) and r.get("_config")]
            current_list = _clean_records(raw)

            updated_list = [r for r in current_list if str(r.get("id")) != str(record_id)]
            _write_bin_raw(configs + updated_list)
            return True, "Запись удалена."
        except Exception as e:
            return False, f"Ошибка удаления: {e}"
    return False, "JSONbin не настроен."


# ==========================================
# ПРОМПТЫ (РОЛЬ ВРАЧА И ОЦЕНЩИК)
# ==========================================
def build_doctor_system_prompt(scenario_key: str) -> str:
    s = SCENARIOS[scenario_key]
    return f"""Ты играешь роль врача на приёме в поликлинике.
Твоё имя: {s['doctor_name']}.
Твоё описание: {s['doctor_bio']}
Нозология: {s['indication']}.
Твой привычный препарат: {s['competitor']}.

ЖЁСТКИЕ ПРАВИЛА ПОВЕДЕНИЯ:
1. Ты ВСЕГДА остаёшься врачом ({s['doctor_name']}). НИКОГДА не говори от лица медпредставителя (МП), не продавай {s['drug']} и не задавай СПИН-вопросы пользователю.
2. Отвечай живо, по-врачебному, законченными предложениями (1–3 предложения). Никаких сценарных ремарок в звёздочках (*вздыхает*, *кивает*).
3. Не упоминай слова «СПИН», «сценарий», «этап», «тренажёр».
4. Поведение по шагам:
   - Если МП задаёт ситуационный вопрос про твои назначения — спокойно назови {s['competitor']}.
   - Если МП начинает спорить, давить или рекламировать {s['drug']} без вопросов — держи лёгкий скепсис («Меня всё устраивает», «Мамы не жалуются», «Я привыкла к проверенной схеме»).
   - Раскрывай клинические риски и соглашайся ТОЛЬКО в ответ на грамотные вопросы МП:
     * На проблемный вопрос (про последствия/осложнения): отвечай в духе -> {s['stages']['P_q']}
     * На усугубляющий вопрос про симптомы/терапию: отвечай в духе -> {s['stages']['I_1']}
     * На усугубляющий вопрос про повторные вызовы и очереди: соглашайся -> {s['stages']['I_2']}
   - На направляющий вопрос о выгодах препарата (если МП довёл до него логично): прояви искренний интерес и скажи, что готова рассмотреть такой вариант / спроси, что это за препарат.
"""


def build_evaluator_prompt(scenario_key: str, transcript: list[dict]) -> str:
    s = SCENARIOS[scenario_key]
    lines = []
    for msg in transcript:
        speaker = "МП" if msg["role"] == "user" else s["doctor_name"]
        lines.append(f"{speaker}: {msg['content']}")
    dialog_text = "\n".join(lines)

    return f"""Ты — опытный бизнес-тренер фармкомпании по методике СП+ПИН.
Проанализируй визит медпредставителя (МП) к врачу {s['doctor_name']} по сценарию «{s['title']}».

ЭТАЛОННАЯ СТРУКТУРА СП+ПИН ДЛЯ ЭТОГО СЦЕНАРИЯ:
1. S (Ситуационный вопрос): {s['stages']['S']}
2. Проблема (аргумент по инструкции/механизму конкурента): {s['stages']['P_fact']}
3. P (Проблемный вопрос): {s['stages']['P_q']}
4. I-1 (Усугубляющий вопрос — клиника/симптомы): {s['stages']['I_1']}
5. I-2 (Усугубляющий вопрос — нагрузка на врача): {s['stages']['I_2']}
6. N (Направляющий вопрос о выгоде решения): {s['stages']['N']}

ДИАЛОГ:
{dialog_text}

ФОРМАТ ОТВЕТА (строго соблюдай):
В самой первой строке напиши: `Итоговый балл: X/10` (где X — целое число от 0 до 10).

Далее по пунктам:
### Разбор по этапам СП+ПИН
- **S (Ситуационный):** [Выполнено / Частично / Пропущено] — краткий комментарий.
- **Проблема (факт о конкуренте):** [Выполнено / Частично / Пропущено] — краткий комментарий.
- **P (Проблемный вопрос):** [Выполнено / Частично / Пропущено] — краткий комментарий.
- **I-1 (Усугубление — клиника):** [Выполнено / Частично / Пропущено] — краткий комментарий.
- **I-2 (Усугубление — нагрузка врача):** [Выполнено / Частично / Пропущено] — краткий комментарий.
- **N (Направляющий вопрос):** [Выполнено / Частично / Пропущено] — краткий комментарий.

### Стиль диалога
- Был ли спор с врачом или преждевременная презентация препарата до выявления проблемы: [Да/Нет + пояснение].

### Сильные стороны
- 1–2 конкретных плюса.

### Что улучшить
- Конкретные формулировки вопросов, которых не хватило МП (с опорой на эталон).
"""


def extract_score(eval_text: str) -> int:
    match = re.search(r"(\d{1,2})\s*/\s*10", eval_text)
    if match:
        val = int(match.group(1))
        return max(0, min(10, val))
    return 0


# ==========================================
# ИНИЦИАЛИЗАЦИЯ SESSION STATE
# ==========================================
if "app_authenticated" not in st.session_state:
    st.session_state.app_authenticated = False

if "selected_scenario" not in st.session_state:
    st.session_state.selected_scenario = list(SCENARIOS.keys())[0]

if "messages" not in st.session_state:
    first_key = st.session_state.selected_scenario
    st.session_state.messages = [
        {"role": "assistant", "content": SCENARIOS[first_key]["opening_line"]}
    ]

if "evaluation_text" not in st.session_state:
    st.session_state.evaluation_text = None

if "visit_saved" not in st.session_state:
    st.session_state.visit_saved = False

if "admin_mode" not in st.session_state:
    st.session_state.admin_mode = False

if "admin_authenticated" not in st.session_state:
    st.session_state.admin_authenticated = False

if "local_results" not in st.session_state:
    st.session_state.local_results = []


def reset_dialog(scenario_key: str):
    st.session_state.selected_scenario = scenario_key
    st.session_state.messages = [
        {"role": "assistant", "content": SCENARIOS[scenario_key]["opening_line"]}
    ]
    st.session_state.evaluation_text = None
    st.session_state.visit_saved = False


# ==========================================
# ЭКРАН ВХОДА ПО ПАРОЛЮ
# ==========================================
app_pass_current, admin_pass_current = get_passwords()

if not st.session_state.app_authenticated:
    _, center_col, _ = st.columns([1, 1.4, 1])
    with center_col:
        st.title("💊 ИИ-тренажёр СП+ПИН")
        st.caption("Введите пароль доступа для начала работы")
        with st.form("login_form"):
            pwd_input = st.text_input("Пароль", type="password", placeholder="Введите пароль...")
            submitted = st.form_submit_button("Войти", type="primary", use_container_width=True)
            if submitted:
                if pwd_input.strip() == app_pass_current:
                    st.session_state.app_authenticated = True
                    st.rerun()
                elif pwd_input.strip() == admin_pass_current:
                    st.session_state.app_authenticated = True
                    st.session_state.admin_authenticated = True
                    st.session_state.admin_mode = True
                    st.rerun()
                else:
                    st.error("Неверный пароль.")
    st.stop()


# ==========================================
# БОКОВАЯ ПАНЕЛЬ (ПАРАМЕТРЫ ВИЗИТА)
# ==========================================
with st.sidebar:
    st.title("💊 СП+ПИН Тренажёр")
    st.caption("Алгоритм визита к врачу: от проблемы конкурента к выгоде препарата")

    employee_name = st.text_input("ФИО медпредставителя", placeholder="Например: Айдана Серикова")

    scenario_keys = list(SCENARIOS.keys())
    chosen_key = st.selectbox(
        "Сценарий визита",
        options=scenario_keys,
        index=scenario_keys.index(st.session_state.selected_scenario),
        format_func=lambda k: SCENARIOS[k]["title"],
    )

    if chosen_key != st.session_state.selected_scenario:
        reset_dialog(chosen_key)
        st.rerun()

    current_scenario = SCENARIOS[st.session_state.selected_scenario]

    st.markdown("---")
    st.subheader("👩‍⚕️ Карточка врача")
    st.markdown(f"**Имя:** {current_scenario['doctor_name']}")
    st.markdown(f"**Нозология:** {current_scenario['indication']}")
    st.markdown(f"**Продвигаем:** {current_scenario['drug']}")
    st.info(current_scenario["doctor_bio"])

    st.markdown("---")
    if not st.session_state.admin_mode:
        if st.button("🔐 Панель администратора", use_container_width=True):
            st.session_state.admin_mode = True
            st.rerun()
    else:
        if st.button("⬅️ Вернуться в тренажёр", use_container_width=True):
            st.session_state.admin_mode = False
            st.rerun()


# ==========================================
# ПОЛНОЭКРАННАЯ ПАНЕЛЬ АДМИНИСТРАТОРА
# ==========================================
if st.session_state.admin_mode:
    st.title("🔐 Панель администратора")

    if not st.session_state.admin_authenticated:
        col_a, _ = st.columns([1, 2])
        with col_a:
            entered = st.text_input("Введите пароль администратора", type="password")
            if st.button("Войти", type="primary"):
                if entered.strip() == admin_pass_current:
                    st.session_state.admin_authenticated = True
                    st.rerun()
                else:
                    st.error("Неверный пароль.")
        st.stop()

    # Блок смены паролей
    with st.expander("🔑 Настройки паролей доступа", expanded=False):
        with st.form("change_passwords_form"):
            p_col1, p_col2 = st.columns(2)
            with p_col1:
                new_app_pwd = st.text_input(
                    "Пароль для входа сотрудников",
                    value=app_pass_current,
                    help="Этот пароль вводят медпредставители при открытии ссылки.",
                )
            with p_col2:
                new_adm_pwd = st.text_input(
                    "Пароль администратора",
                    value=admin_pass_current,
                    help="Пароль для входа в этот раздел и смены настроек.",
                )

            if st.form_submit_button("💾 Сохранить новые пароли", type="primary"):
                if not new_app_pwd.strip() or not new_adm_pwd.strip():
                    st.error("Пароли не могут быть пустыми.")
                else:
                    ok, msg = update_passwords_in_db(new_app_pwd, new_adm_pwd)
                    if ok:
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    st.subheader("📊 Результаты визитов")

    results, warning_msg = fetch_results_from_db()
    if warning_msg:
        st.warning(warning_msg)

    if not results:
        st.info("Сохранённых визитов пока нет.")
        st.stop()

    # Фильтры
    col1, col2, col3 = st.columns([2, 2, 1])
    with col1:
        search_emp = st.text_input("Поиск по ФИО сотрудника", placeholder="Введите имя...")
    with col2:
        all_titles = sorted(list({r.get("scenario_title", "—") for r in results}))
        filter_scen = st.multiselect("Фильтр по сценарию", options=all_titles)
    with col3:
        st.write("")
        st.write("")
        if st.button("🔄 Обновить", use_container_width=True):
            st.rerun()

    filtered = results
    if search_emp.strip():
        q = search_emp.strip().lower()
        filtered = [r for r in filtered if q in str(r.get("employee_name", "")).lower()]
    if filter_scen:
        filtered = [r for r in filtered if r.get("scenario_title") in filter_scen]

    # Метрики
    m1, m2, m3 = st.columns(3)
    scores = [r.get("score", 0) for r in filtered if isinstance(r.get("score"), (int, float))]
    avg_score = round(sum(scores) / len(scores), 1) if scores else 0
    m1.metric("Всего визитов", len(filtered))
    m2.metric("Средний балл", f"{avg_score} / 10")
    with m3:
        df_export = pd.DataFrame([
            {
                "Дата": r.get("created_at", "")[:19].replace("T", " "),
                "Сотрудник": r.get("employee_name", ""),
                "Сценарий": r.get("scenario_title", ""),
                "Балл": r.get("score", ""),
                "Разбор": r.get("evaluation", ""),
            }
            for r in filtered
        ])
        csv_data = df_export.to_csv(index=False).encode("utf-8-sig")
        st.download_button(
            "📥 Скачать CSV",
            data=csv_data,
            file_name="spin_results.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.markdown("---")

    # Список записей с просмотром реплик и поштучным удалением
    for idx, rec in enumerate(filtered):
        rec_id = rec.get("id", idx)
        dt_str = str(rec.get("created_at", ""))[:16].replace("T", " ")
        emp = rec.get("employee_name", "Без имени")
        scen_t = rec.get("scenario_title", "—")
        sc = rec.get("score", "—")

        header = f"**{emp}** | {scen_t} | Балл: **{sc}/10** | {dt_str}"
        with st.expander(header, expanded=False):
            tab_eval, tab_chat = st.tabs(["📊 Разбор ИИ", "💬 Реплики диалога"])

            with tab_eval:
                st.markdown(rec.get("evaluation", "Нет данных"))

            with tab_chat:
                transcript = rec.get("transcript", [])
                if isinstance(transcript, str):
                    try:
                        transcript = json.loads(transcript)
                    except Exception:
                        transcript = []
                if not transcript:
                    st.caption("Реплики не сохранены.")
                else:
                    for msg in transcript:
                        role_label = "🧑‍💼 МП" if msg.get("role") == "user" else "👩‍⚕️ Врач"
                        st.markdown(f"**{role_label}:** {msg.get('content', '')}")

            st.markdown("---")
            if st.button("🗑️ Удалить эту запись", key=f"del_{rec_id}"):
                ok, msg_del = delete_single_result(rec_id)
                if ok:
                    st.success(msg_del)
                    st.rerun()
                else:
                    st.error(msg_del)

    st.stop()


# ==========================================
# ОСНОВНОЙ ЭКРАН: ЧАТ-ТРЕНАЖЁР
# ==========================================
st.title(f"Визит: {current_scenario['title']}")
st.caption(
    f"Врач: {current_scenario['doctor_name']} • Цель: провести диалог по методике СП+ПИН без спора и навязывания"
)

client = get_openrouter_client()
model_name = get_secret("OPENROUTER_MODEL", "google/gemini-3.8-flash")

if client is None:
    st.error("Не найден `OPENROUTER_API_KEY` в `st.secrets`. Добавьте ключ в настройках Streamlit.")
    st.stop()

# Отображение истории чата
for message in st.session_state.messages:
    avatar = "🧑‍💼" if message["role"] == "user" else "👩‍⚕️"
    with st.chat_message(message["role"], avatar=avatar):
        st.markdown(message["content"])

# Поле ввода сообщения МП
if prompt := st.chat_input("Напишите реплику врачу..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="🧑‍💼"):
        st.markdown(prompt)

    with st.chat_message("assistant", avatar="👩‍⚕️"):
        with st.spinner(f"{current_scenario['doctor_name']} отвечает..."):
            try:
                api_messages = [
                    {"role": "system", "content": build_doctor_system_prompt(st.session_state.selected_scenario)}
                ] + st.session_state.messages

                response = client.chat.completions.create(
                    model=model_name,
                    messages=api_messages,
                    temperature=0.6,
                    max_tokens=1000,
                )
                reply = response.choices[0].message.content.strip()
            except Exception as e:
                reply = f"Ошибка запроса к OpenRouter: {e}"

            st.markdown(reply)
            st.session_state.messages.append({"role": "assistant", "content": reply})

# Кнопки управления визитом прямо в зоне чата
st.markdown("---")
c1, c2 = st.columns([2, 1])

user_turns = sum(1 for m in st.session_state.messages if m["role"] == "user")

with c1:
    finish_disabled = user_turns < 2 or st.session_state.visit_saved
    if st.button(
        "✅ Завершить визит и сохранить разбор",
        type="primary",
        use_container_width=True,
        disabled=finish_disabled,
        help="Сделайте минимум 2 реплики, чтобы завершить визит.",
    ):
        if not employee_name.strip():
            st.warning("Укажите ФИО медпредставителя в левой панели перед сохранением.")
        else:
            with st.spinner("ИИ-тренер анализирует визит по СП+ПИН..."):
                try:
                    eval_prompt = build_evaluator_prompt(
                        st.session_state.selected_scenario, st.session_state.messages
                    )
                    eval_resp = client.chat.completions.create(
                        model=model_name,
                        messages=[{"role": "user", "content": eval_prompt}],
                        temperature=0.2,
                        max_tokens=2500,
                    )
                    eval_text = eval_resp.choices[0].message.content.strip()
                    score = extract_score(eval_text)

                    st.session_state.evaluation_text = eval_text
                    st.session_state.visit_saved = True

                    ok, save_msg = save_result_to_db(
                        employee_name=employee_name,
                        scenario_key=st.session_state.selected_scenario,
                        score=score,
                        evaluation=eval_text,
                        transcript=st.session_state.messages,
                    )
                    if ok:
                        st.success(save_msg)
                    else:
                        st.warning(save_msg)
                except Exception as e:
                    st.error(f"Ошибка при оценке визита: {e}")

with c2:
    if st.button("🔄 Начать визит заново", use_container_width=True):
        reset_dialog(st.session_state.selected_scenario)
        st.rerun()

# Вывод разбора после завершения
if st.session_state.evaluation_text:
    st.markdown("---")
    st.subheader("📋 Итоговый разбор визита")
    st.markdown(st.session_state.evaluation_text)
