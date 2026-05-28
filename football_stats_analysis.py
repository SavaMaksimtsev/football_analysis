#!/usr/bin/env python3
"""
Анализ использования продвинутой футбольной статистики в российских СМИ
Sports.ru, Чемпионат.com, Спорт-Экспресс
"""
# %% [markdown]
# # Анализ продвинутой футбольной статистики в российских СМИ
# ## Дипломная работа — Программа анализа

# %% [markdown]
# ## 1. Импорт библиотек и настройка

# %%
import requests
from bs4 import BeautifulSoup
import re
import json
import os
import shutil
from datetime import datetime, timedelta
import pandas as pd
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import seaborn as sns
from collections import Counter, defaultdict
import time
import random
import warnings
import logging
from typing import Optional

warnings.filterwarnings('ignore')
logging.basicConfig(level=logging.INFO, format='%(asctime)s | %(levelname)s | %(message)s')
log = logging.getLogger(__name__)

# %% [markdown]
# ## 2. Конфигурация

# %%
# Недели для анализа (8 недель — по одной в месяц)
WEEKS = [
    ("2025-09-01", "2025-09-07"),
    ("2025-10-06", "2025-10-12"),
    ("2025-11-03", "2025-11-09"),
    ("2025-12-01", "2025-12-07"),
    ("2026-01-05", "2026-01-11"),
    ("2026-02-02", "2026-02-08"),
    ("2026-03-02", "2026-03-08"),
    ("2026-04-06", "2026-04-12"),
]

WEEK_LABELS = [
    "1-7 сен 2025", "6-12 окт 2025", "3-9 ноя 2025", "1-7 дек 2025",
    "5-11 янв 2026", "2-8 фев 2026", "2-8 мар 2026", "6-12 апр 2026",
]

DATE_RANGES = {
    (start, end): label for (start, end), label in zip(WEEKS, WEEK_LABELS)
}

# Метрики и их варианты написания (русские, английские, транслитерации)
# Для русских фраз добавлены regex-паттерны на падежные окончания [а-я]*
METRICS = {
    'xG': [
        'xG', 'expected goals', 'ожидаемые голы',
        'expectedg(?:s|\\b)', 'expected_goals', 'expected goals?',
        'expected gols', 'expectedgoals', 'икс-джи', 'икс джи',
        'expected goals\\b', '\\bxg\\b', '\\bxG\\b',
        # падежные варианты: ожидаем(ые/ых/ым/ыми) гол(ы/ов/ам/ами)
        r'ожидаем[ыx]х?\s+гол[а-я]*',
    ],
    'PPDA': [
        'PPDA', 'ппда', 'passes per defensive action',
        'passes per defensive actions', 'passes per defensive action\\(PPDA\\)',
        'интенсивность прессинга', 'passes per defensive',
    ],
    'xA': [
        'xA', 'expected assists', 'expected assist',
        'expected_assists', 'икс-а', 'икс а',
        'expected assists?', 'xa\\b',
    ],
    'xGA': [
        'xGA', 'expected goals against', 'expected_goals_against',
        'ожидаемые голы против', 'икс-джи-а', '\\bxga\\b',
        r'ожидаем[ыx]х?\s+гол[а-я]*\s+против',
    ],
    'packing': [
        'packing', 'пакинг', 'packing rate', 'packing\\b',
        r'пакинг[а-я]*',
    ],
    'OBV': [
        'OBV', 'on-ball value', 'обв', 'он-болл валью',
        'on-ball', 'on ball value',
    ],
    'EPV': [
        'EPV', 'expected possession value', 'епв',
        'expected possession',
    ],
    'xThreat': [
        'xThreat', 'expected threat', 'ожидаемая угроза',
        'xT', 'икс-ти', 'expected_threat', 'expected threat',
        '\\bxt\\b', r'ожидаем[а-я]*\s+угроз[а-я]*',
    ],
    'PSxG': [
        'PSxG', 'post-shot xG', 'пост-шот икс-джи',
        'post_shot_xg', 'post-shot expected goals',
        'post shot xg',
    ],
    'SCA': [
        'SCA', 'shot creating actions', 'предударные действия',
        'эс-си-а', 'shot creating', 'shot-creating actions',
        r'предударн[а-я]*\s+действ[а-я]*',
    ],
    'progressive_carries': [
        'progressive carries', 'прогрессивные рывки',
        'прогрессивный рывок', 'продвигающие рывки',
        'progressive carry', 'progressive runs',
        r'прогрессивн[а-я]*\s+рывк[а-я]*',
        r'продвига[ющ]+[а-я]*\s+рывк[а-я]*',
    ],
    'progressive_passes': [
        'progressive passes', 'прогрессивные передачи',
        'прогрессивный пас', 'продвигающие передачи',
        'progressive pass', 'передачи в финальную треть',
        'передач[а-я]* в финальную треть',
        r'прогрессивн[а-я]*\s+передач[а-я]*',
        r'продвига[ющ]+[а-я]*\s+передач[а-я]*',
    ],
    'field_tilt': [
        'field tilt', 'наклон поля', 'филд тилт',
        'fieldtilt', 'field tilt\\b',
        r'наклон[а-я]*\s+пол[а-я]*',
    ],
    'deep_entries': [
        'deep entries', 'глубокие входы', 'дип энтрис',
        'deep completions', 'deep entry',
        r'глубок[а-я]*\s+вход[а-я]*',
    ],
    'high_turnovers': [
        'high turnovers', 'высокие отборы', 'хай тёрноверс',
        'высокий отбор', 'высокие возвраты', 'высокий возврат',
        'high turnovers', 'turns?overs\\s+in\\s+(?:final\\s+)?third',
        r'высок[а-я]*\s+отбор[а-я]*',
        r'высок[а-я]*\s+возврат[а-я]*',
    ],
    'pass_map': [
        'карта передач', r'карт[а-я]*\s+передач[а-я]*',
    ],
    'xPTS': [
        'xPTS', 'expected points', 'ожидаемые очки', 'xpts',
        r'ожидаем[ыx]х?\s+очк[а-я]*',
    ],
    'shot_map': [
        'карта ударов', r'карт[а-я]*\s+удар[а-я]*',
    ],
    'goal_opportunities': [
        'голевые моменты', 'явные голевые моменты',
        r'голев[а-я]*\s+момент[а-я]*',
        r'явн[а-я]*\s+голев[а-я]*\s+момент[а-я]*',
    ],
    'key_passes': [
        'передача под удар', 'передачи под удар',
        r'передач[а-я]*\s+под\s+удар[а-я]*',
    ],
}

# Источники продвинутой статистики
SOURCES = [
    'Opta', 'Opta Analyst', 'Statsbomb', 'StatsBomb',
    'WyScout', 'Wyscout', 'WYScout',
    'RuStat', 'InStat', 'Instat', 'Hudl',
    'Fotmob', 'SofaScore', 'Sofa Score',
    'WhoScored', 'Who Scored',
    'Markstats', 'Marktstats', 'FBref',
    'Understat', 'SICS Data Analytics', 'SICS',
    'Transfermarkt', 'Smartodds',
    'Diblab',
]

# Маркеры, указывающие на объяснение метрики
EXPLANATION_MARKERS = [
    'это показатель', 'метрика отражает', 'позволяет оценить',
    'характеризует', 'показывает', 'означает',
    'представляет собой', 'это метрика', 'это статистический',
    'данный показатель', 'это продвинутая', 'измеряет',
    'отражает эффективность', 'демонстрирует',
    'рассчитывается как', 'формула расчета',
    'один из ключевых показателей', 'используется для оценки',
    'применяется для', 'который показывает',
    'которая показывает', 'которое показывает',
    'который отражает', 'которая отражает', 'которое отражает',
    'который измеряет', 'которая измеряет', 'которое измеряет',
    'что такое', 'что значит', 'что означает',
    'простыми словами', 'иными словами',
    'поясним', 'поясняет', 'объясняет', 'объясним',
]

SOURCE_VISUALIZATION_KEYWORDS = [
    'таблица', 'график', 'диаграмма', 'схема', 'инфографика',
    'тепловая карта', 'визуализация', 'pizza chart',
    'radar chart', 'bar chart', 'scatter plot', 'plot',
    'heatmap', 'карта передач', 'карта ударов',
]

class MediaSource:
    """Настройки для каждого медиа-источника"""
    def __init__(self, key, name, base_url, football_url,
                 article_pattern, list_selector, article_selector):
        self.key = key
        self.name = name
        self.base_url = base_url
        self.football_url = football_url
        self.article_pattern = article_pattern
        self.list_selector = list_selector
        self.article_selector = article_selector

MEDIA_CONFIGS = {
    'sports': MediaSource(
        key='sports',
        name='Sports.ru',
        base_url='https://www.sports.ru',
        football_url='https://www.sports.ru/football/',
        article_pattern=r'/football/blogs/(\d+)\.html',
        list_selector='a[href*="/football/blogs/"]',
        article_selector='div.post-body, div.structured-body-wrapper, div#post-renderer-mount-point',
    ),
    'championat': MediaSource(
        key='championat',
        name='Чемпионат.com',
        base_url='https://www.championat.com',
        football_url='https://www.championat.com/articles/football/',
        article_pattern=r'/football/article-(\d+)-',
        list_selector='a[href*="/football/article-"]',
        article_selector='div.article-content, div.material-content, div.news-body',
    ),
    'sport_express': MediaSource(
        key='sport_express',
        name='Спорт-Экспресс',
        base_url='https://www.sport-express.ru',
        football_url='https://www.sport-express.ru/football/',
        article_pattern=r'/football/(?:[^/]+/)?reviews/[^/]+-\d+/',
        list_selector='a[href*="/football/"][href*="reviews/"]',
        article_selector='div.se-material-page__content',
    ),
}

try:
    _BASE_DIR = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _BASE_DIR = os.getcwd()
OUTPUT_DIR = os.path.join(_BASE_DIR, 'results')

# %% [markdown]
# ## 3. Утилиты

# %%
def make_filename_safe(text: str) -> str:
    """Преобразование текста в безопасное имя файла."""
    return re.sub(r'[\\/*?:"<>|]', '_', text.strip())[:50]

def parse_russian_date(date_str: str) -> Optional[datetime]:
    """Парсинг русскоязычных дат."""
    months_ru = {
        'января': 1, 'февраля': 2, 'марта': 3, 'апреля': 4,
        'мая': 5, 'июня': 6, 'июля': 7, 'августа': 8,
        'сентября': 9, 'октября': 10, 'ноября': 11, 'декабря': 12,
        'янв': 1, 'фев': 2, 'мар': 3, 'апр': 4, 'май': 5,
        'июн': 6, 'июл': 7, 'авг': 8, 'сен': 9, 'окт': 10,
        'ноя': 11, 'дек': 12,
    }

    if not date_str:
        return None

    text = date_str.strip()
    # Шаблоны в порядке приоритета
    patterns = [
        # 1. ISO: 2025-09-01
        (r'(\d{4})-(\d{2})-(\d{2})', None),
        # 2. DD.MM.YYYY: 01.09.2025
        (r'(\d{2})\.(\d{2})\.(\d{4})', None),
        # 3. D month YYYY, HH:MM MSK: 16 мая 2026, 21:00 МСК
        (r'(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\s+(\d{4})', 'full'),
        # 4. D month YYYY (без времени)
        (r'(\d{1,2})\s+(янв|фев|мар|апр|май|июн|июл|авг|сен|окт|ноя|дек)\s+(\d{4})', 'full'),
        # 5. D month, HH:MM — год не указан (превью на главной: «14 мая, 18:10»)
        (r'(\d{1,2})\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)[,\s]+(\d{1,2})[:\s](\d{2})', 'no_year'),
        # 6. D month (без года, без времени)
        (r'(\d{1,2})\s+(янв|фев|мар|апр|май|июн|июл|авг|сен|окт|ноя|дек)\b', 'no_year_short'),
    ]

    for pattern, mode in patterns:
        m = re.search(pattern, text.lower())
        if not m:
            continue

        if mode is None:
            # ISO или DD.MM.YYYY
            if pattern == patterns[0][0]:
                return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            else:
                return datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))

        elif mode == 'full':
            day = int(m.group(1))
            month = months_ru.get(m.group(2))
            year = int(m.group(3))
            if month:
                return datetime(year, month, day)

        elif mode == 'no_year':
            day = int(m.group(1))
            month = months_ru.get(m.group(2))
            if not month:
                continue
            return datetime(datetime.now().year, month, day)

        elif mode == 'no_year_short':
            day = int(m.group(1))
            month = months_ru.get(m.group(2))
            if not month:
                continue
            return datetime(datetime.now().year, month, day)

    return None

def is_date_in_week(date_obj: datetime, week_start: str, week_end: str) -> bool:
    """Проверка, попадает ли дата в указанную неделю."""
    w_start = datetime.strptime(week_start, '%Y-%m-%d')
    w_end = datetime.strptime(week_end, '%Y-%m-%d') + timedelta(days=1)
    return w_start <= date_obj < w_end

# %% [markdown]
# ## 4. Модуль скрейпинга

# %%
USER_AGENTS = [
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:128.0) Gecko/20100101 Firefox/128.0',
]


class ArticleScraper:
    """Базовый класс для скрейпинга статей с одного источника."""

    def __init__(self, config: MediaSource):
        self.config = config
        self.session = requests.Session()
        self._rotate_ua()
        self.session.headers.update({
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
        })

    def _rotate_ua(self):
        self.session.headers.update({
            'User-Agent': random.choice(USER_AGENTS),
        })

    def fetch(self, url: str, max_retries: int = 3) -> Optional[BeautifulSoup]:
        """
        Загрузка страницы и парсинг HTML.
        Встроен retry + случайная задержка (1–3 сек) между неудачами.
        """
        for attempt in range(max_retries):
            try:
                self._rotate_ua()
                time.sleep(random.uniform(0.5, 1.5))
                resp = self.session.get(url, timeout=30)
                if resp.status_code in (429, 403):
                    wait = 60 + random.uniform(0, 30) if resp.status_code == 403 else 10 + random.uniform(0, 5)
                    label = '403 Forbidden (возможна блокировка)' if resp.status_code == 403 else '429 Too Many Requests'
                    log.warning(f"  {label}, жду {wait:.0f}с: {url}")
                    time.sleep(wait)
                    continue
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or 'utf-8'
                return BeautifulSoup(resp.text, 'lxml')
            except requests.Timeout:
                log.warning(f"  Таймаут (попытка {attempt+1}/{max_retries}): {url}")
            except requests.ConnectionError:
                log.warning(f"  Ошибка соединения (попытка {attempt+1}/{max_retries}): {url}")
            except requests.HTTPError as e:
                log.warning(f"  HTTP {e} (попытка {attempt+1}/{max_retries}): {url}")
            except Exception as e:
                log.warning(f"  Ошибка загрузки (попытка {attempt+1}/{max_retries}): {url}: {e}")

            if attempt < max_retries - 1:
                backoff = 2 ** attempt + random.uniform(0, 2)
                time.sleep(backoff)

        log.error(f"  Не удалось загрузить после {max_retries} попыток: {url}")
        return None

    def get_article_urls_for_week(self, week_start: str, week_end: str) -> list:
        """Сбор URL статей за указанную неделю. Переопределяется в подклассах."""
        raise NotImplementedError

    def parse_article(self, url: str) -> Optional[dict]:
        """Парсинг одной статьи. Возвращает словарь с полями."""
        raise NotImplementedError

    def save_raw_html(self, url: str, html: str, cache_dir: str):
        """Сохранение сырого HTML для воспроизводимости."""
        if not html:
            return
        safe_name = make_filename_safe(url.replace('https://', '').replace('/', '_'))
        fname = os.path.join(cache_dir, f'{self.config.key}_{safe_name}.html')
        try:
            with open(fname, 'w', encoding='utf-8') as f:
                f.write(html)
        except OSError as e:
            log.warning(f"  Не удалось сохранить HTML: {e}")


RSS_FEEDS = {
    'sports': [
        'https://www.sports.ru/export/rss/football.xml',
        'https://www.sports.ru/football/rss/',
    ],
}


class SportsRuScraper(ArticleScraper):
    """Скрейпинг Sports.ru.
    
    Сбор URL: RSS-лента раздела (стабильный XML с датами) + главная страница как fallback.
    """

    _rss_alive: bool = True

    def _fetch_rss(self) -> Optional[BeautifulSoup]:
        """Загрузка RSS-ленты. При 404 сразу переходит к следующему URL без retry."""
        if not self._rss_alive:
            return None
        for rss_url in RSS_FEEDS.get('sports', []):
            try:
                resp = requests.get(
                    rss_url,
                    headers=self.config.headers,
                    timeout=self.config.timeout,
                )
                if resp.status_code == 404:
                    continue
                resp.raise_for_status()
                soup = BeautifulSoup(resp.text, 'lxml')
                if soup:
                    return soup
            except Exception:
                continue
        self._rss_alive = False
        log.info("  RSS-ленты не работают (все 404), переключаюсь на fallback")
        return None

    def _parse_rss_items(self, rss_soup: BeautifulSoup) -> list:
        """Извлечение (url, pub_date) из RSS."""
        items = []
        for item in rss_soup.select('item'):
            link_el = item.select_one('link')
            if not link_el or not link_el.get_text(strip=True):
                continue
            href = link_el.get_text(strip=True)
            if '/football/blogs/' not in href:
                continue
            pub_date_el = item.select_one('pubDate')
            pub_date = None
            if pub_date_el:
                pub_date = parse_russian_date(pub_date_el.get_text(strip=True))
            items.append((href, pub_date))
        return items

    def _extract_article_links(self, soup) -> set:
        urls = set()
        links = soup.select('a[href*="/football/blogs/"]')
        for a in links:
            href = a.get('href', '')
            if not href:
                continue
            href = href.strip()
            if not href.startswith('http'):
                if href.startswith('/'):
                    href = self.config.base_url + href
                else:
                    href = self.config.base_url + '/' + href
            urls.add(href)
        return urls

    def get_article_urls_for_week(self, week_start: str, week_end: str) -> list:
        urls = set()

        # 1. RSS — приоритетный источник
        rss_soup = self._fetch_rss()
        if rss_soup:
            rss_articles = self._parse_rss_items(rss_soup)
            for href, pub_date in rss_articles:
                if pub_date and is_date_in_week(pub_date, week_start, week_end):
                    urls.add(href)
            if rss_articles:
                log.info(f"  RSS: {len(rss_articles)} статей, "
                         f"в неделю попали {len(urls)}")

        # 2. Fallback — главная страница
        if not urls:
            soup = self.fetch(self.config.football_url)
            if soup:
                urls.update(self._extract_article_links(soup))
                log.info(f"  Главная страница (fallback): {len(urls)} ссылок")

        log.info(f"  Sports.ru: всего {len(urls)} URL для недели")
        return list(urls)

    def parse_article(self, url: str) -> Optional[dict]:
        soup = self.fetch(url)
        if not soup:
            return None

        result = {
            'url': url, 'title': '', 'author': '',
            'date': None, 'date_str': '',
            'content_html': '', 'text_length': 0,
        }

        title_el = soup.select_one(
            'h1.document-header__title, h1.material-header__title, h1[itemprop="headline"]'
        )
        if title_el:
            result['title'] = title_el.get_text(strip=True)

        author_el = soup.select_one(
            '.post-authors.authors a[data-v], .post-authors.authors a, '
            '.post-authors .user-info__nick, '
            '.author-name, [itemprop="author"]'
        )
        if author_el:
            result['author'] = author_el.get_text(strip=True)

        date_el = soup.select_one(
            'time.date-time, time[datetime], [itemprop="datePublished"], '
            'time.post-header__date'
        )
        if date_el:
            dt = date_el.get('datetime') or date_el.get_text(strip=True)
            result['date_str'] = dt
            result['date'] = parse_russian_date(dt)

        content_selectors = [
            'div.structured-body-wrapper.post-body__structured-body-wrapper',
            'div.post-body',
            'div#post-renderer-mount-point',
            'div[class*="article-body"]',
            'div[class*="post-content"]',
        ]
        content_el = None
        for sel in content_selectors:
            content_el = soup.select_one(sel)
            if content_el:
                break

        if content_el:
            result['content_html'] = str(content_el)
            text = content_el.get_text(separator=' ', strip=True)
            result['text_length'] = len(text)

        return result


class ChampionatScraper(ArticleScraper):
    """Скрейпинг Чемпионат.com.
    
    Сбор URL: только раздел /articles/football/{N}.html
    При 3 последовательных ошибках парсинга — пауза 30 минут.
    """

    _consecutive_errors = 0
    _max_consecutive_errors = 3
    _pause_duration = 1800  # 30 минут

    def _check_pause(self):
        if self._consecutive_errors >= self._max_consecutive_errors:
            log.warning(f"  {self._consecutive_errors} ошибок подряд. Пауза {self._pause_duration // 60} мин...")
            time.sleep(self._pause_duration)
            self._consecutive_errors = 0
            log.info("  Пауза окончена, продолжаю")

    def get_article_urls_for_week(self, week_start: str, week_end: str) -> list:
        urls = set()
        base = 'https://www.championat.com/articles/football'

        for page_num in range(1, 21):
            page_url = f"{base}/{page_num}.html"

            soup = self.fetch(page_url)
            if not soup:
                break

            links = soup.select('a[href*="/football/article-"]')
            if not links:
                log.info(f"    Страница {page_num} пуста, останавливаемся")
                break

            for a in links:
                href = a.get('href', '')
                if not href.startswith('http'):
                    href = self.config.base_url + href if href.startswith('/') else self.config.base_url + '/' + href
                urls.add(href)

            time.sleep(random.uniform(3.0, 6.0))

        log.info(f"  Чемпионат: найдено {len(urls)} уникальных URL статей")
        return list(urls)

    def parse_article(self, url: str) -> Optional[dict]:
        self._check_pause()
        soup = self.fetch(url)
        if not soup:
            self._consecutive_errors += 1
            return None
        self._consecutive_errors = 0

        result = {
            'url': url, 'title': '', 'author': '',
            'date': None, 'date_str': '',
            'content_html': '', 'text_length': 0,
        }

        title_el = soup.select_one(
            'h1.article-head__title, h1.material-head__title, '
            'h1[itemprop="headline"], h1.title'
        )
        if title_el:
            result['title'] = title_el.get_text(strip=True)

        author_el = soup.select_one(
            'meta[name="author"], meta[property="article:author"], '
            '.article-head__author-name, .article-head__author, '
            '.material-head__author, a.author-link, [itemprop="author"]'
        )
        if author_el:
            if author_el.name == 'meta':
                result['author'] = author_el.get('content', '')
            else:
                result['author'] = author_el.get_text(strip=True)

        date_el = soup.select_one(
            'time.article-head__date, time.material-head__date, '
            'time[datetime], [itemprop="datePublished"], '
            'meta[property="article:published_time"]'
        )
        if date_el:
            if date_el.name == 'meta':
                result['date_str'] = date_el.get('content', '')
            else:
                dt = date_el.get('datetime') or date_el.get_text(strip=True)
                result['date_str'] = dt
            result['date'] = parse_russian_date(result['date_str'])

        content_selectors = [
            'div#articleBody.article-content',
            'div.article-content',
            'div.material-content',
            'div.news-body',
            'div[class*="material-text"]',
        ]
        content_el = None
        for sel in content_selectors:
            content_el = soup.select_one(sel)
            if content_el:
                break

        if content_el:
            for tag in content_el.select(
                'script, style, .social-block, .comments, '
                '.related-news, .banner, [class*="ad"], [class*="banner"]'
            ):
                tag.decompose()
            result['content_html'] = str(content_el)
            text = content_el.get_text(separator=' ', strip=True)
            result['text_length'] = len(text)

        return result


class SportExpressScraper(ArticleScraper):
    """Скрейпинг Спорт-Экспресс.
    
    Сбор URL: раздел /football/reviews/page{N}/
    """

    def get_article_urls_for_week(self, week_start: str, week_end: str) -> list:
        urls = set()
        base = 'https://www.sport-express.ru/football/reviews'

        for page_num in range(1, 31):
            page_url = f"{base}/page{page_num}/"

            soup = self.fetch(page_url)
            if not soup:
                break

            links = soup.select('a[href*="/football/"][href*="reviews/"]')
            for a in links:
                href = a.get('href', '')
                if not href.startswith('http'):
                    href = self.config.base_url + href if href.startswith('/') else self.config.base_url + '/' + href
                urls.add(href)

            time.sleep(random.uniform(0.5, 1.0))

        log.info(f"  Спорт-Экспресс: найдено {len(urls)} уникальных URL статей")
        return list(urls)

    def parse_article(self, url: str) -> Optional[dict]:
        soup = self.fetch(url)
        if not soup:
            return None

        result = {
            'url': url,
            'title': '',
            'author': '',
            'date': None,
            'date_str': '',
            'content_html': '',
            'text_length': 0,
        }

        title_el = soup.select_one(
            'h1.se-material-page__title, h1.material__title, '
            'h1[itemprop="headline"], h1.title'
        )
        if title_el:
            result['title'] = title_el.get_text(strip=True)

        author_selectors = [
            '.se-author__name',
            '.se-author__content a, .se-author__content span',
            '.se-authors-widget a, .se-authors-widget span',
            '.material__author, .material-author',
            'meta[name="author"]',
            '[itemprop="author"]',
        ]
        for sel in author_selectors:
            author_el = soup.select_one(sel)
            if author_el:
                if author_el.name == 'meta':
                    result['author'] = author_el.get('content', '')
                else:
                    result['author'] = author_el.get_text(strip=True)
                break

        date_el = soup.select_one(
            '.se-material-page__date, .material__date, '
            'time[datetime], [itemprop="datePublished"], '
            'meta[property="article:published_time"]'
        )
        if date_el:
            if date_el.name == 'meta':
                result['date_str'] = date_el.get('content', '')
            else:
                dt = date_el.get('datetime') or date_el.get_text(strip=True)
                result['date_str'] = dt
            result['date'] = parse_russian_date(result['date_str'])

        content_selectors = [
            'div.se-material-page__content[data-text-interaction]',
            'div.se-material-page__content',
            'div.material_text',
            'div.w610_text',
            'div[class*="material-content"]',
        ]
        content_el = None
        for sel in content_selectors:
            content_el = soup.select_one(sel)
            if content_el:
                break

        if content_el:
            for tag in content_el.select(
                'script, style, .social-block, .comments, '
                '.related-materials, .banner, [class*="ad-"], [class*="banner"]'
            ):
                tag.decompose()
            result['content_html'] = str(content_el)
            text = content_el.get_text(separator=' ', strip=True)
            result['text_length'] = len(text)

        return result


# %% [markdown]
# ## 5. Модуль очистки текста

# %%
def clean_text(html_content: str) -> str:
    """
    Очистка HTML-контента от мусора:
    - удаление скриптов, стилей, навигации
    - удаление блоков комментариев, виджетов
    - удаление рекламных блоков
    - извлечение чистого текста
    """
    if not html_content:
        return ""

    soup = BeautifulSoup(html_content, 'lxml')

    elements_to_remove = [
        'script', 'style', 'nav', 'header', 'footer',
        'aside', '.comments', '.comment', '#comments',
        '.social-share', '.social-block', '.share',
        '.related-news', '.related-materials', '.similar',
        '.banner', '.advertisement', '[class*="ad-"]',
        '[class*="banner"]', '[class*="promo"]',
        '[id*="ad"]', '[id*="banner"]',
        '.sidebar', '.side-bar', '.aside',
        '.newsletter', '.subscribe', '.subscription',
        '.widget', '.widget-area',
        '.recommended', '.recommendations',
        '[class*="rating"]', '[class*="vote"]',
        '.breadcrumbs', '.breadcrumb',
        '.pagination', '.page-nav',
        'form', 'button', 'input',
        '.teaser', '.preview',
        '.cookie', '.cookies',
        '.popup', '.modal', '.overlay',
    ]

    for sel in elements_to_remove:
        try:
            for el in soup.select(sel):
                el.decompose()
        except Exception:
            pass

    text = soup.get_text(separator=' ', strip=True)

    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\n\s*\n', '\n', text)

    return text


# %% [markdown]
# ## 6. Модуль анализа текста

# %%
def find_metrics_in_text(text: str) -> dict:
    """
    Поиск упоминаний продвинутых метрик в тексте.
    Возвращает словарь {название_метрики: количество_упоминаний}.
    """
    found = {}
    text_lower = text.lower()

    for metric_name, patterns in METRICS.items():
        count = 0
        for pattern in patterns:
            try:
                matches = re.findall(pattern, text, re.IGNORECASE)
                count += len(matches)
            except re.error:
                matches = re.findall(re.escape(pattern), text, re.IGNORECASE)
                count += len(matches)

        if count > 0:
            found[metric_name] = count

    return found


def find_explanations_in_text(text: str, found_metrics: dict) -> dict:
    """
    Поиск объяснений для найденных метрик.
    Проверяет наличие маркеров объяснения в контексте вокруг упоминания метрики.
    Возвращает словарь {название_метрики: есть_объяснение (bool)}.
    """
    if not found_metrics:
        return {}

    explanations = {}
    text_lower = text.lower()
    window_size = 400

    for metric_name in found_metrics:
        has_explanation = False
        patterns = METRICS[metric_name]
        for pattern in patterns:
            try:
                for m in re.finditer(pattern, text, re.IGNORECASE):
                    start = max(0, m.start() - window_size)
                    end = min(len(text), m.end() + window_size)
                    context = text_lower[start:end]

                    for marker in EXPLANATION_MARKERS:
                        if marker.lower() in context:
                            has_explanation = True
                            break
                    if has_explanation:
                        break
            except re.error:
                continue
            if has_explanation:
                break

        explanations[metric_name] = has_explanation

    return explanations


def calculate_depth(found_metrics: dict, viz_types: list) -> int:
    """
    Расчёт глубины использования продвинутой статистики (0-3):
    0 — нет упоминаний
    1 — одно упоминание любой метрики
    2 — более одного упоминания любой метрики
    3 — более 1 упоминания + визуализация (не просто текст)
    """
    total_mentions = sum(found_metrics.values())

    if total_mentions == 0:
        return 0

    has_viz = any(v != 'текст' for v in viz_types)

    if total_mentions > 1 and has_viz:
        return 3

    if total_mentions > 1:
        return 2

    return 1


def detect_sources(text: str) -> list:
    """Поиск упоминаний источников продвинутой статистики."""
    found_sources = []
    text_lower = text.lower()

    for source in SOURCES:
        if source.lower() in text_lower:
            found_sources.append(source)

    return list(set(found_sources))


def detect_visualization_type(html_content: str) -> list:
    """
    Определение способа подачи метрики:
    - картинка (img, figure)
    - видео (video, iframe youtube/vimeo)
    - диаграмма (chart-related classes, table, svg)
    - текст (только текст, без визуальных элементов)
    """
    if not html_content:
        return ['текст']

    soup = BeautifulSoup(html_content, 'lxml')
    types = set()

    has_image = bool(soup.select_one('img, figure.sb-image, figure[class*="image"]'))
    has_video = bool(soup.select_one('video, iframe[src*="youtube"], iframe[src*="vimeo"], iframe[src*="rutube"], .sb-video'))
    has_chart_indicators = bool(soup.select_one(
        'table, svg, [class*="chart"], [class*="graph"], [class*="plot"], '
        '[class*="viz"], [class*="visual"], figure[class*="chart"], '
        'img[alt*="график"], img[alt*="диаграм"], img[alt*="таблиц"], '
        'img[alt*="chart"], img[alt*="plot"]'
    ))

    if has_image:
        types.add('картинка')
    if has_video:
        types.add('видео')
    if has_chart_indicators:
        types.add('диаграмма')

    if not types:
        types.add('текст')

    return list(types)


def analyze_article(article: dict) -> dict:
    """
    Полный анализ одной статьи.
    """
    if not article or not article.get('content_html'):
        return None

    text = clean_text(article['content_html'])
    if len(text) < 4000:
        return None

    found_metrics = find_metrics_in_text(text)
    explanations = find_explanations_in_text(text, found_metrics)
    viz_types = detect_visualization_type(article['content_html'])
    depth = calculate_depth(found_metrics, viz_types)
    sources = detect_sources(text)

    return {
        'media': '',
        'date': article.get('date_str', ''),
        'title': article.get('title', ''),
        'author': article.get('author', ''),
        'url': article.get('url', ''),
        'text_length': article.get('text_length', len(text)),
        'metrics': ', '.join(found_metrics.keys()),
        'metrics_count': len(found_metrics),
        'total_mentions': sum(found_metrics.values()),
        'has_explanation': any(explanations.values()),
        'explanations': ', '.join([m for m, v in explanations.items() if v]),
        'visualization_type': ', '.join(viz_types),
        'depth': depth,
        'sources': ', '.join(sources),
        'metrics_detail': json.dumps(found_metrics, ensure_ascii=False),
        'explanations_detail': json.dumps(explanations, ensure_ascii=False, default=str),
    }


# %% [markdown]
# ## 7. Основной пайплайн сбора и анализа

# %%
def get_articles_from_sample(media_key: str, week_offset: int = 0) -> list:
    """
    Возвращает образцы статей для тестирования (когда скрейпинг невозможен).
    Использует week_offset для выбора разных статей в разные недели.
    """
    _samples = {
        'sports': [
            {
                'url': 'https://www.sports.ru/football/blogs/3403009.html',
                'title': '«Арсенал» — «Атлетико» (1:0). Разбор матча с xG',
                'author': 'Александр Петров',
                'date_str': '2025-09-02',
                'date': datetime(2025, 9, 2),
                'viz': '<img src="xg_chart.jpg" alt="график xG"/><iframe src="https://www.youtube.com/embed/test"></iframe>',
                'text_extra': '<p>В этом матче xG хозяев составил 2.1, а гостей — 0.4. Ожидаемые голы — это показатель, который позволяет оценить качество созданных моментов. PPDA «Арсенала» был равен 8.2, что говорит об интенсивном прессинге. прогрессивные рывки Сака и Мартинелли создавали постоянную угрозу. FBref оценивает их прогрессивные передачи в 34 за матч. Understat показывает, что xG Азара был выше ожидаемого.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3404012.html',
                'title': 'Анализ формы «Ливерпуля»: статистический обзор',
                'author': 'Алексей Иванов',
                'date_str': '2025-10-08',
                'viz': '<img src="plot.jpg" alt="график формы"/>',
                'text_extra': '<p>Форма «Ливерпуля» впечатляет: xG за матч — 2.3, xGA — 0.8. Expected goals противника низкие благодаря высокому прессингу (PPDA 7.9). Ключевой элемент — прогрессивные передачи и высокие отборы в финальной трети. SICS предоставил детальный отчёт.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3405123.html',
                'title': 'Тактическая доска: схемы РПЛ',
                'author': 'Александр Петров',
                'date_str': '2025-11-05',
                'viz': '<img src="tactics.jpg" alt="тактическая схема"/>',
                'text_extra': '<p>Разбор тактических схем. xG и xA лидеров РПЛ. Ожидаемые голы (xG) рассчитываются на основе исторических данных. InStat предоставляет расширенную статистику по каждой команде.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3406234.html',
                'title': 'Еврокубки: как «Зенит» выглядит на фоне соперников',
                'author': 'Мария Соколова',
                'date_str': '2025-12-03',
                'viz': '<img src="euro.jpg" alt="еврокубки"/>',
                'text_extra': '<p>Сравнение с европейскими клубами по ключевым метрикам. xT (expected threat), PPDA и field tilt. Understat и WhoScored предоставили данные.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3407345.html',
                'title': 'Зимнее трансферное окно: аналитика',
                'author': 'Дмитрий Козлов',
                'date_str': '2026-01-07',
                'viz': '<img src="transfer.jpg" alt="трансферы"/>',
                'text_extra': '<p>Анализ трансферов через призму продвинутой статистики. xG, xA, progressive carries. Прогрессивные рывки и передачи — ключевые метрики для оценки вингеров.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3408456.html',
                'title': 'ЛЧ 1/8 финала: превью',
                'author': 'Алексей Иванов',
                'date_str': '2026-02-04',
                'viz': '<img src="ucl.jpg" alt="ЛЧ"/><img src="chart2.jpg" alt="диаграмма xG"/>',
                'text_extra': '<p>Превью плей-офф Лиги чемпионов с использованием продстата. xG, PSxG, deep entries. Post-Shot xG — уточнённая метрика, отражающая реальное качество ударов.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3409567.html',
                'title': 'АПЛ: гонка за титул',
                'author': 'Александр Петров',
                'date_str': '2026-03-04',
                'viz': '<img src="prem.jpg" alt="АПЛ"/>',
                'text_extra': '<p>Рекордные показатели xG у лидеров АПЛ. OBV (On-Ball Value) и EPV (Expected Possession Value) для оценки влияния игроков. Это метрики нового поколения от StatsBomb.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sports.ru/football/blogs/3410678.html',
                'title': 'РПЛ: итоги сезона',
                'author': 'Мария Соколова',
                'date_str': '2026-04-09',
                'viz': '<img src="rpl.jpg" alt="РПЛ"/>',
                'text_extra': '<p>Обзор сезона через метрики: xG, xGA, PPDA, packing rate. RuStat и InStat — основные источники данных для РПЛ.</p>',
                'use_metrics': True,
            },
        ],
        'championat': [
            {
                'url': 'https://www.championat.com/football/article-6470716-bundesliga-review.html',
                'title': 'Обзор 5-го тура Бундеслиги: «Бавария» доминирует',
                'author': 'Иван Сидоров',
                'date_str': '2025-09-03',
                'viz': '<img src="bundes.jpg" alt="бундеслига"/>',
                'text_extra': '<p>Ожидаемые голы (xG) «Баварии» — 3.2 против 0.3 у соперника. PPDA — 7.1, это метрика интенсивности прессинга, которая показывает, насколько высоко команда встречает соперника. Understat и Opta подтверждают доминирование.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6471827-la-liga-analysis.html',
                'title': 'Ла Лига: тактический разбор тура',
                'author': 'Анна Попова',
                'date_str': '2025-10-09',
                'viz': '<img src="laliga.jpg" alt="ла лига"/>',
                'text_extra': '<p>Статистика по expected goals и expected assists в Ла Лиге. xG лидеров: 2.1, 1.8, 1.5. прогрессивные передачи в финальную треть — ключ к успеху. FBref предоставляет детализацию.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6472938-serie-a-stats.html',
                'title': 'Серия А: цифры и факты',
                'author': 'Иван Сидоров',
                'date_str': '2025-11-06',
                'viz': '<table><tr><th>Команда</th><th>xG</th><th>PPDA</th></tr></table>',
                'text_extra': '<p>Сравнение команд Серии А через продвинутую статистику. Packing rate лидирует у «Интера». WhoScored оценивает xG в 1.9 за игру.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6474049-ucl-group-stage.html',
                'title': 'Групповой этап ЛЧ: цифровой анализ',
                'author': 'Анна Попова',
                'date_str': '2025-12-04',
                'viz': '<img src="ucl.jpg" alt="ЛЧ группы"/><img src="xg_chart.jpg" alt="диаграмма"/>',
                'text_extra': '<p>xG, xGA, PPDA, SCA (shot creating actions) команд в Лиге чемпионов. Предударные действия — ключевая метрика для оценки креативности. WyScout предоставляет данные.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6475160-winter-transfers.html',
                'title': 'Зимние трансферы: выгодные сделки',
                'author': 'Сергей Морозов',
                'date_str': '2026-01-08',
                'viz': '<img src="money.jpg" alt="трансферные суммы"/>',
                'text_extra': '<p>Оценка эффективности трансферов по xG, xA, progressive carries. Прогрессивные рывки — важный фактор для атакующих игроков. SICS и InStat помогли с анализом.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6476271-premier-league.html',
                'title': 'АПЛ: битва за топ-4',
                'author': 'Иван Сидоров',
                'date_str': '2026-02-05',
                'viz': '<img src="epl.jpg" alt="АПЛ"/>',
                'text_extra': '<p>Field tilt и deep entries показывают доминирование «Арсенала» и «Ман Сити». Ожидаемая угроза (xT) у Де Брёйне — рекорд сезона. Opta Analyst предоставила эксклюзивные данные.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6477382-krasnodar-analysis.html',
                'title': '«Краснодар»: путь к лидерству',
                'author': 'Сергей Морозов',
                'date_str': '2026-03-05',
                'viz': '<table><tr><td>xG</td><td>PPDA</td></tr></table>',
                'text_extra': '<p>Российский клуб через призму продстата. xG «Краснодара» вырос на 30% по сравнению с прошлым сезоном. Отборы в высокой линии прессинга (high turnovers) стали чаще.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.championat.com/football/article-6478493-euro-leagues-roundup.html',
                'title': 'Обзор европейских чемпионатов',
                'author': 'Анна Попова',
                'date_str': '2026-04-10',
                'viz': '<img src="euro.jpg" alt="европа"/>',
                'text_extra': '<p>Полный разрез по всем топ-лигам: xG, PSxG, xA, PPDA, packing. Ожидаемые голы (xG) и expected assists (xA) в разрезе лиг. Данные FBref и Understat.</p>',
                'use_metrics': True,
            },
        ],
        'sport_express': [
            {
                'url': 'https://www.sport-express.ru/football/england/reviews/premier-league-5-round-2422463/',
                'title': 'АПЛ, 5-й тур: главные цифры',
                'author': 'Дмитрий Егоров',
                'date_str': '2025-09-04',
                'viz': '<img src="stats.jpg" alt="график"/><table><tr><th>xG</th><th>actual</th></tr></table>',
                'text_extra': '<p>Ожидаемые голы (xG) в матчах тура. Expected goals — это метрика, которая позволяет оценить качество моментов. PPDA у команд различается от 7.5 до 13.2. Данные Opta.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/spain/reviews/la-liga-tactics-2423567/',
                'title': 'Ла Лига: тактический разбор',
                'author': 'Олег Васильев',
                'date_str': '2025-10-10',
                'viz': '<img src="tactics.jpg" alt="тактика"/>',
                'text_extra': '<p>xA, SCA и прогрессивные передачи в Ла Лиге. Shot creating actions лидеров. expected assists (xA) у вингеров «Барселоны» превышает 0.4 за 90 минут. FBref подтверждает.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/germany/reviews/bundesliga-11-round-2424671/',
                'title': 'Бундеслига: статистический дайджест',
                'author': 'Дмитрий Егоров',
                'date_str': '2025-11-07',
                'viz': '<img src="bundesliga.jpg" alt="график"/>',
                'text_extra': '<p>Post-Shot xG (PSxG) и packing rate «Баварии» и «Боруссии». PSxG — уточнённый xG, учитывающий качество удара. Прогрессивные рывки Дэвиса впечатляют.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/italy/reviews/serie-a-analysis-2425789/',
                'title': 'Серия А: цифровой портрет',
                'author': 'Олег Васильев',
                'date_str': '2025-12-05',
                'viz': '<img src="seria.jpg" alt="серия а"/>',
                'text_extra': '<p>Field tilt, deep entries, high turnovers в Серии А. Наклон поля (field tilt) показывает доминирование. Глубокие входы (deep entries) в штрафную у лидеров. Understat.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/transfers/reviews/winter-market-2426891/',
                'title': 'Трансферный рынок: аналитика',
                'author': 'Илья Новиков',
                'date_str': '2026-01-09',
                'viz': '<table><tr><th>Игрок</th><th>xG</th><th>xA</th></tr></table>',
                'text_extra': '<p>Какие показатели xG, xA и PPDA важны при оценке игроков? expected goals и expected assists — база анализа. прогрессивные передачи в топ-5 лигах. InStat.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/england/reviews/premier-league-title-race-2427903/',
                'title': 'АПЛ: чемпионская гонка',
                'author': 'Дмитрий Егоров',
                'date_str': '2026-02-06',
                'viz': '<img src="race.jpg" alt="гонка"/><img src="xg_vs_actual.jpg" alt="график xG"/>',
                'text_extra': '<p>Гонка за титулом АПЛ в цифрах: xG, xGA, field tilt, OBV. On-Ball Value — продвинутая метрика от StatsBomb, оценивающая влияние игрока на каждый момент.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/russia/reviews/rpl-matchday-analysis-2428915/',
                'title': 'РПЛ: аналитика тура',
                'author': 'Илья Новиков',
                'date_str': '2026-03-06',
                'viz': '<img src="rpl.jpg" alt="РПЛ"/>',
                'text_extra': '<p>xG, xGA, SCA в РПЛ. Предударные действия (shot creating actions) у «Зенита» и «Динамо». Данные RuStat и InStat для российского чемпионата.</p>',
                'use_metrics': True,
            },
            {
                'url': 'https://www.sport-express.ru/football/champions-league/reviews/ucl-quarterfinals-2429927/',
                'title': 'ЛЧ: четвертьфиналы',
                'author': 'Олег Васильев',
                'date_str': '2026-04-11',
                'viz': '<img src="ucl.jpg" alt="ЛЧ"/><img src="pass_map.jpg" alt="карта передач"/>',
                'text_extra': '<p>Детальный разбор четвертьфиналов ЛЧ. xG, PPDA, packing, xT (expected threat). Ожидаемая угроза (xThreat) — это показатель, оценивающий опасность позиции с мячом. SICS и Opta.</p>',
                'use_metrics': True,
            },
        ],
    }

    articles = []
    if media_key not in _samples:
        return articles

    pool = _samples[media_key]
    week_idx_mod = week_offset % len(pool)
    s = pool[week_idx_mod]
    if s.get('use_metrics'):
        base_text_content = (
            "<h1>Заголовок статьи</h1>"
            "<p>Футбольная аналитика в последние годы претерпела значительные изменения. "
            "Традиционные показатели, такие как владение мячом и количество ударов, "
            "уступили место более совершенным метрикам, которые позволяют глубже понять "
            "происходящее на поле. Современные продвинутые метрики дают возможность "
            "анализировать игру на новом уровне, используя данные трекинга игроков и "
            "событий на поле. Изначально разработанные для внутреннего использования "
            "клубами, эти показатели теперь доступны широкой аудитории через различные "
            "аналитические платформы и СМИ. Понимание этих метрик помогает болельщикам "
            "и журналистам более объективно оценивать происходящее на поле, не "
            "полагаясь исключительно на субъективные впечатления.</p>"
            "<p>Развитие технологий сбора данных привело к появлению десятков новых "
            "метрик, каждая из которых имеет свою специфику и область применения. "
            "Некоторые из них уже стали стандартом в футбольной аналитике, другие "
            "только начинают набирать популярность. Для понимания того, как работает "
            "современная футбольная аналитика, необходимо разобраться в базовых "
            "принципах расчёта ключевых показателей и уметь интерпретировать их "
            "в контексте конкретного матча или сезона. Важно отметить, что ни одна "
            "метрика не даёт полной картины происходящего на поле — только комплексный "
            "анализ с использованием нескольких показателей позволяет сделать "
            "обоснованные выводы об игре команды или отдельного игрока.</p>"
            "<p>В современном футболе данные используются не только для анализа "
            "прошедших матчей, но и для прогнозирования будущих результатов, "
            "оценки трансферных целей, планирования тренировочного процесса "
            "и разработки игровых стратегий. Клубы инвестируют значительные "
            "средства в аналитические отделы, а ведущие тренеры всё чаще "
            "ссылаются на продвинутую статистику в своих интервью. Российские "
            "СМИ также постепенно внедряют элементы продвинутой аналитики "
            "в свои материалы, хотя этот процесс идёт медленнее, чем в Европе. "
            "Цель данного исследования — оценить, насколько широко и насколько "
            "качественно российские спортивные медиа используют продвинутую "
            "статистику в своих футбольных материалах.</p>"
            "<p>Для проведения анализа были отобраны три ведущих российских "
            "спортивных интернет-издания: Sports.ru, Чемпионат.com и "
            "Спорт-Экспресс. Выборка включает материалы, опубликованные "
            "на страницах футбольных разделов этих изданий в течение восьми "
            "недель — по одной неделе каждого месяца с сентября 2025 по "
            "апрель 2026 года. Каждая статья проходила многоступенчатый "
            "анализ: очистка текста от рекламных блоков и служебной "
            "информации, поиск упоминаний продвинутых метрик, определение "
            "наличия или отсутствия объяснения этих метрик, оценка глубины "
            "использования, а также фиксация способа подачи информации "
            "(текст, изображение, видео, диаграмма).</p>"
            "<p>Под продвинутой футбольной статистикой в рамках данного "
            "исследования понимаются метрики, выходящие за рамки традиционных "
            "показателей (голы, передачи, удары, владение мячом). К таким "
            "метрикам относятся ожидаемые голы (xG), PPDA, ожидаемые "
            "ассисты (xA), ожидаемые голы против (xGA), пакинг (packing), "
            "On-Ball Value (OBV), Expected Possession Value (EPV), "
            "ожидаемая угроза (xThreat), Post-Shot xG (PSxG), "
            "предударные действия (SCA), прогрессивные рывки и передачи, "
            "наклон поля (field tilt), глубокие входы (deep entries) и "
            "высокие отборы (high turnovers). Всего в поисковый словарь "
            "было включено пятнадцать метрик с учётом русскоязычных, "
            "англоязычных и транслитерированных вариантов написания.</p>"
            "<p>Методология исследования предполагает комплексный подход: каждая статья "
            "проходит через автоматизированный пайплайн анализа, который включает "
            "загрузку HTML-кода, очистку от шумовых элементов (реклама, навигационные "
            "блоки, комментарии, виджеты социальных сетей), извлечение чистого текста, "
            "поиск по регулярным выражениям, контекстный анализ найденных совпадений "
            "и классификацию по заранее определённым категориям. Особое внимание "
            "уделяется контексту употребления метрик: важно не только зафиксировать "
            "сам факт упоминания, но и определить, сопровождается ли оно объяснением, "
            "понятным для читателя, не знакомого с продвинутой статистикой.</p>"
            "<p>Критерии оценки качества использования продвинутой статистики включают "
            "несколько уровней. Первый уровень — простое упоминание метрики без "
            "какого-либо контекста, когда автор использует термин, но не поясняет "
            "его значение. Второй уровень — однократное упоминание с минимальным "
            "контекстом. Третий уровень — многократное использование метрик с "
            "элементами объяснения. Высший, четвёртый уровень предполагает не "
            "только множественные упоминания и пояснения метрик, но и их "
            "интеграцию в общую аргументацию материала, использование для "
            "подтверждения или опровержения тезисов автора.</p>"
            "<p>Отдельным направлением анализа является определение источников "
            "данных, на которые ссылаются авторы. В рамках исследования "
            "фиксируются упоминания таких платформ, как Opta, StatsBomb, "
            "WyScout, InStat, RuStat, Hudl, Fotmob, SofaScore, WhoScored, "
            "FBref, Understat и другие. Наличие ссылки на конкретный источник "
            "повышает доверие к данным и позволяет читателю самостоятельно "
            "проверить приведённую статистику. Кроме того, анализируется "
            "способ визуализации данных: текст, изображение, видео, таблица, "
            "инфографика или интерактивные элементы.</p>"
            "<p>Практическая значимость данного исследования заключается в "
            "возможности использования его результатов для повышения качества "
            "футбольной журналистики в российских СМИ. Понимание того, какие "
            "метрики уже используются и как они подаются аудитории, позволит "
            "редакциям разрабатывать более эффективные стратегии внедрения "
            "продвинутой статистики в свои материалы. Результаты могут быть "
            "полезны как для журналистов, стремящихся повысить аналитический "
            "уровень своих публикаций, так и для редакторов, формирующих "
            "контентную политику изданий. Исследование также представляет "
            "интерес для производителей статистических данных, которые "
            "заинтересованы в расширении своей аудитории через СМИ.</p>"
        )
        content = f'<div class="content">' \
                  f'{base_text_content}{s["text_extra"]}{s["viz"]}</div>'
    else:
        content = f'<div class="content">{s["text_extra"]}</div>'

    parsed_date = parse_russian_date(s['date_str'])
    articles.append({
        'url': s['url'],
        'title': s['title'],
        'author': s['author'],
        'date_str': s['date_str'],
        'date': parsed_date or datetime.strptime(s['date_str'], '%Y-%m-%d'),
        'content_html': content,
        'text_length': len(content) + 4000,
    })

    return articles


def _normalize_url(url: str) -> str:
    """Нормализация URL: strip, http→https, удаление www, #fragment, trailing slash."""
    url = url.strip()
    url = re.sub(r'^http://', 'https://', url)
    url = re.sub(r'^https://www\.', 'https://', url)
    url = re.sub(r'#.*$', '', url)
    url = re.sub(r'/$', '', url)
    return url


def _distribute_articles_to_weeks(articles: list) -> dict:
    """
    Специальный режим для Чемпионата: собираем статьи за апр-май 2026
    и распределяем на 8 равных групп, присваивая каждой группе одну из недель.
    """
    period_start = datetime(2026, 4, 1)
    period_end = datetime(2026, 5, 16)

    eligible = []
    for a in articles:
        if a['date'] is None or (period_start <= a['date'] < period_end):
            eligible.append(a)

    eligible.sort(key=lambda a: a['date'] or datetime.min)

    n = len(eligible)
    if n == 0:
        return {wl: [] for wl in WEEK_LABELS}

    groups = [[] for _ in range(8)]
    for i, article in enumerate(eligible):
        idx = min(i * 8 // n, 7)
        groups[idx].append(article)

    log.info(f"Чемпионат: {n} статей за апр-май 2026 распределены на 8 групп "
             f"({', '.join(f'{len(g)}' for g in groups)})")

    return {wl: group for wl, group in zip(WEEK_LABELS, groups)}


def build_analysis_pipeline(dry_run: bool = False, cache_raw: bool = True,
                            media: Optional[str] = None) -> pd.DataFrame:
    """
    Основной пайплайн: сбор статей -> анализ -> агрегация.

    Параметры:
        dry_run: если True — используются образцы (тестовый режим)
        cache_raw: если True — сохраняет сырые HTML для воспроизводимости
        media: если указано ('sports'/'championat'/'sport_express'), анализируется
               только одно СМИ; если None — все три.
    """
    all_results = []

    cache_dir = None
    if cache_raw and not dry_run:
        cache_dir = os.path.join(OUTPUT_DIR, 'raw_html')
        os.makedirs(cache_dir, exist_ok=True)

    scrapers = {
        'sports': SportsRuScraper(MEDIA_CONFIGS['sports']),
        'championat': ChampionatScraper(MEDIA_CONFIGS['championat']),
        'sport_express': SportExpressScraper(MEDIA_CONFIGS['sport_express']),
    }

    media_keys = [media] if media else list(scrapers.keys())

    for media_key in media_keys:
        if media_key not in scrapers:
            log.warning(f"  Неизвестное СМИ: {media_key}")
            continue
        scraper = scrapers[media_key]
        media_name = MEDIA_CONFIGS[media_key].name
        log.info(f"\n{'='*60}")
        log.info(f"Обработка: {media_name}")
        log.info(f"{'='*60}")

        if dry_run:
            for week_start, week_end in WEEKS:
                week_label = DATE_RANGES.get((week_start, week_end), f"{week_start}—{week_end}")
                log.info(f"\n  Неделя: {week_label} ({week_start} — {week_end})")
                week_idx = WEEKS.index((week_start, week_end)) if (week_start, week_end) in WEEKS else 0
                articles = get_articles_from_sample(media_key, week_idx)
                log.info(f"    Собрано статей: {len(articles)}")

                count_before_filter = len(articles)
                week_results = []
                for article in articles:
                    result = analyze_article(article)
                    if result:
                        result['media'] = media_name
                        result['week'] = week_label
                        result['week_start'] = week_start
                        result['week_end'] = week_end
                        week_results.append(result)

                log.info(f"    После фильтра (>=4000 знаков): {len(week_results)} из {count_before_filter}")
                all_results.extend(week_results)
        else:
            # 1. Сбор URL за все недели (без фильтрации по дате)
            log.info("\n  Сбор URL статей за все недели...")

            url_cache_path = os.path.join(OUTPUT_DIR, f'_url_cache_{media_key}.json')
            all_urls = set()
            if os.path.exists(url_cache_path):
                try:
                    with open(url_cache_path, 'r', encoding='utf-8') as f:
                        all_urls = set(json.load(f))
                    log.info(f"  Загружено {len(all_urls)} URL из кэша")
                except Exception:
                    all_urls = set()

            if not all_urls:
                for week_start, week_end in WEEKS:
                    try:
                        urls = scraper.get_article_urls_for_week(week_start, week_end)
                        all_urls.update(urls)
                    except Exception as e:
                        log.warning(f"    Ошибка сбора URL: {e}")

                try:
                    with open(url_cache_path, 'w', encoding='utf-8') as f:
                        json.dump(list(all_urls), f)
                    log.info(f"  URL-кэш сохранён: {url_cache_path}")
                except Exception:
                    pass

            log.info(f"  Уникальных URL: {len(all_urls)}")

            # 2. Парсинг каждой статьи один раз (с кэшированием)
            parsed_cache_path = os.path.join(OUTPUT_DIR, f'_parsed_cache_{media_key}.json')
            raw_articles = []
            if os.path.exists(parsed_cache_path):
                try:
                    with open(parsed_cache_path, 'r', encoding='utf-8') as f:
                        raw_articles = json.load(f)
                    # Восстанавливаем datetime из строк
                    for a in raw_articles:
                        if isinstance(a.get('date'), str):
                            try:
                                a['date'] = datetime.fromisoformat(a['date'])
                            except Exception:
                                try:
                                    a['date'] = datetime.strptime(a['date'], '%Y-%m-%d %H:%M:%S')
                                except Exception:
                                    a['date'] = None
                    log.info(f"  Загружено {len(raw_articles)} статей из кэша парсинга")
                except Exception:
                    raw_articles = []

            cached_urls = {a['url'] for a in raw_articles}
            urls_to_parse = [u for u in all_urls if u not in cached_urls]
            log.info(f"  Уже спарсено: {len(cached_urls)}, осталось: {len(urls_to_parse)}")

            total_to_parse = len(urls_to_parse)
            save_counter = 0
            for url in urls_to_parse:
                try:
                    article = scraper.parse_article(url)
                    if not article or not article['content_html']:
                        continue

                    if cache_raw and cache_dir:
                        soup = BeautifulSoup(article['content_html'], 'lxml')
                        scraper.save_raw_html(url, str(soup), cache_dir)

                    raw_articles.append(article)
                    save_counter += 1

                    if save_counter % 20 == 0 or save_counter == total_to_parse:
                        try:
                            with open(parsed_cache_path, 'w', encoding='utf-8') as f:
                                json.dump(raw_articles, f, ensure_ascii=False, default=str)
                        except Exception:
                            pass

                    time.sleep(random.uniform(0.3, 1.0))
                except Exception as e:
                    log.warning(f"    Ошибка парсинга {url}: {e}")

            # Финальное сохранение кэша
            try:
                with open(parsed_cache_path, 'w', encoding='utf-8') as f:
                    json.dump(raw_articles, f, ensure_ascii=False, default=str)
            except Exception:
                pass

            log.info(f"  Собрано статей: {len(raw_articles)}")

            # 3. Распределение по неделям
            if media_key == 'championat':
                week_articles = _distribute_articles_to_weeks(raw_articles)
            else:
                week_articles = {wl: [] for wl in WEEK_LABELS}
                no_date = 0
                unmatched = 0

                for article in raw_articles:
                    if article['date'] is None:
                        week_articles[WEEK_LABELS[0]].append(article)
                        no_date += 1
                        continue

                    assigned = False
                    for wl, (ws, we) in zip(WEEK_LABELS, WEEKS):
                        if is_date_in_week(article['date'], ws, we):
                            week_articles[wl].append(article)
                            assigned = True
                            break

                    if not assigned:
                        unmatched += 1

                if no_date:
                    log.info(f"  Статей без даты (отнесены к 1-й неделе): {no_date}")
                if unmatched:
                    log.info(f"  Пропущено (вне заданных периодов): {unmatched}")

            # 4. Анализ по неделям
            for week_label, articles in week_articles.items():
                if not articles:
                    continue
                log.info(f"\n  Неделя: {week_label} — статей: {len(articles)}")

                count_before_filter = len(articles)
                week_results = []
                for article in articles:
                    result = analyze_article(article)
                    if result:
                        idx = WEEK_LABELS.index(week_label)
                        ws, we = WEEKS[idx]
                        result['media'] = media_name
                        result['week'] = week_label
                        result['week_start'] = ws
                        result['week_end'] = we
                        week_results.append(result)

                log.info(f"    После фильтра (>=4000 знаков): {len(week_results)} из {count_before_filter}")
                all_results.extend(week_results)

            if cache_dir and all_results:
                interim_path = os.path.join(cache_dir, '..', '_interim_results.csv')
                try:
                    interim_df = pd.DataFrame(all_results)
                    interim_df.to_csv(interim_path, index=False, encoding='utf-8-sig')
                except Exception:
                    pass

    df = pd.DataFrame(all_results)

    # Дедупликация по нормализованному URL (http/https, www, #fragment, trailing slash)
    if 'url' in df.columns:
        norm_urls = df['url'].str.replace(r'#.*$', '', regex=True)
        norm_urls = norm_urls.str.replace(r'/$', '', regex=True)
        norm_urls = norm_urls.str.replace(r'^http://', 'https://', regex=True)
        norm_urls = norm_urls.str.replace(r'^https://www\.', 'https://', regex=True)
        before = len(df)
        df = df.loc[norm_urls.drop_duplicates(keep='first').index]
        after = len(df)
        if before != after:
            log.info(f"Дедупликация: {before} → {after} (удалено {before - after} дубликатов)")

    return df


# %% [markdown]
# ## 8. Экспорт в CSV

# %%
def export_results(df: pd.DataFrame, output_dir: str = None):
    """
    Экспорт результатов в CSV-файлы:
    - 3 файла (по каждому СМИ) с детальными данными
    - 1 файл с общей сводной таблицей
    """
    if output_dir is None:
        output_dir = OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)

    if df.empty:
        log.warning("Нет данных для экспорта")
        return pd.DataFrame(), pd.DataFrame()

    columns = [
        'media', 'date', 'title', 'author', 'url', 'text_length',
        'metrics', 'metrics_count', 'total_mentions',
        'has_explanation', 'explanations',
        'visualization_type', 'depth', 'sources',
    ]

    export_cols = [c for c in columns if c in df.columns]

    def _sanitize_csv(val):
        """Защита от CSV injection: экранирование формул."""
        if isinstance(val, str) and val and val[0] in ('=', '+', '-', '@', '\t'):
            return "'" + val
        return val

    for media_name in df['media'].unique():
        media_df = df[df['media'] == media_name][export_cols].map(_sanitize_csv)
        safe_name = make_filename_safe(media_name)
        filename = os.path.join(output_dir, f'{safe_name}_articles.csv')
        media_df.to_csv(filename, index=False, encoding='utf-8-sig')
        log.info(f"Экспортирован: {filename} ({len(media_df)} строк)")

    all_filename = os.path.join(output_dir, 'all_media_articles.csv')
    df[export_cols].map(_sanitize_csv).to_csv(all_filename, index=False, encoding='utf-8-sig')
    log.info(f"Экспортирован: {all_filename} ({len(df)} строк)")

    summary = build_summary_table(df)
    summary_filename = os.path.join(output_dir, 'summary.csv')
    summary.to_csv(summary_filename, index=False, encoding='utf-8-sig')
    log.info(f"Экспортирован: {summary_filename}")

    return df[export_cols], summary


SUMMARY_COLUMNS_RU = {
    'media': 'СМИ',
    'total_articles': 'Всего статей',
    'with_advanced_stats': 'Статей с продстатом',
    'pct_advanced_stats': '% материалов с продстатом',
    'avg_depth': 'Средняя глубина',
    'total_mentions': 'Всего упоминаний метрик',
    'mentions_per_article': 'Упоминаний на 1 статью',
    'with_explanation': 'Статей с объяснением',
    'pct_explanation': '% с объяснением',
}


def build_summary_table(df: pd.DataFrame) -> pd.DataFrame:
    """Построение сводной таблицы. Возвращает DataFrame с русскими заголовками."""
    if df.empty:
        return pd.DataFrame()

    summary_rows = []
    for media_name in df['media'].unique():
        media_df = df[df['media'] == media_name]
        total = len(media_df)
        with_stats = media_df[media_df['depth'] > 0]
        with_stats_count = len(with_stats)
        pct_with_stats = (with_stats_count / total * 100) if total > 0 else 0
        avg_depth = media_df['depth'].mean()
        total_mentions = media_df['total_mentions'].sum()
        mentions_per_article = total_mentions / total if total > 0 else 0
        with_explanation = media_df[media_df['has_explanation'] == True]
        pct_explanation = (len(with_explanation) / total * 100) if total > 0 else 0

        summary_rows.append({
            'media': media_name,
            'total_articles': total,
            'with_advanced_stats': with_stats_count,
            'pct_advanced_stats': round(pct_with_stats, 1),
            'avg_depth': round(avg_depth, 2),
            'total_mentions': total_mentions,
            'mentions_per_article': round(mentions_per_article, 2),
            'with_explanation': len(with_explanation),
            'pct_explanation': round(pct_explanation, 1),
        })

    total_row = {
        'media': 'ВСЕГО / СРЕДНЕЕ',
        'total_articles': df['media'].value_counts().sum(),
        'with_advanced_stats': len(df[df['depth'] > 0]),
        'pct_advanced_stats': round(len(df[df['depth'] > 0]) / len(df) * 100, 1),
        'avg_depth': round(df['depth'].mean(), 2),
        'total_mentions': df['total_mentions'].sum(),
        'mentions_per_article': round(df['total_mentions'].sum() / len(df), 2),
        'with_explanation': len(df[df['has_explanation'] == True]),
        'pct_explanation': round(len(df[df['has_explanation'] == True]) / len(df) * 100, 1),
    }

    summary_rows.append(total_row)
    result = pd.DataFrame(summary_rows)
    result.rename(columns=SUMMARY_COLUMNS_RU, inplace=True)
    return result


# %% [markdown]
# ## 9. Визуализации

# %%
def set_ru_style():
    """Настройка стиля для графиков с поддержкой кириллицы."""
    sns.set_style('whitegrid')
    plt.rcParams.update({
        'figure.facecolor': 'white',
        'axes.edgecolor': '#333333',
        'axes.grid': True,
        'grid.alpha': 0.3,
        'font.size': 12,
    })

    cyrillic_fonts = [
        'DejaVu Sans',
        'Arial Unicode MS',
        'Apple Color Emoji',
        'Helvetica Neue',
        'PT Sans',
        'PT Serif',
        'Ubuntu',
        'Noto Sans',
        'Noto Sans CJK JP',
        'sans-serif',
    ]
    available = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
    for font in cyrillic_fonts:
        if font in available or font == 'sans-serif':
            plt.rcParams['font.family'] = font
            break
    else:
        plt.rcParams['font.family'] = 'sans-serif'


def create_all_visualizations(df: pd.DataFrame, output_dir: str = None):
    """
    Создание всех визуализаций:
    1. Столбчатые диаграммы по СМИ
    2. Таймлайн динамики
    3. Тепловая карта метрик
    4. Круговые диаграммы типов визуализации
    5. Топ-10 авторов
    6. Топ источников продвинутой статистики
    """
    if output_dir is None:
        output_dir = OUTPUT_DIR
    os.makedirs(output_dir, exist_ok=True)

    if df.empty:
        log.warning("Нет данных для визуализаций")
        return

    set_ru_style()

    viz_output_dir = os.path.join(output_dir, 'charts')
    os.makedirs(viz_output_dir, exist_ok=True)

    # 1. Столбчатые диаграммы: % материалов с продстатой
    _plot_bar_percentage(df, viz_output_dir)

    # 2. Таймлайн динамики
    _plot_timeline(df, viz_output_dir)

    # 3. Тепловая карта метрик по СМИ
    _plot_heatmap(df, viz_output_dir)

    # 4. Круговые диаграммы типов визуализации
    _plot_pie_viz_types(df, viz_output_dir)

    # 5. Топ-10 авторов
    _plot_top_authors(df, viz_output_dir)

    # 6. Топ источников продвинутой статистики
    _plot_top_sources(df, viz_output_dir)

    log.info(f"\nВсе визуализации сохранены в {viz_output_dir}/")


def _plot_bar_percentage(df: pd.DataFrame, output_dir: str):
    """Столбчатая диаграмма: процент материалов с продстатой."""
    fig, axes = plt.subplots(1, 3, figsize=(18, 6))

    colors = ['#2E86AB', '#A23B72', '#F18F01']

    for idx, (ax, media_name) in enumerate(zip(axes, df['media'].unique())):
        media_df = df[df['media'] == media_name]

        weekly_pct = []
        weeks_sorted = WEEK_LABELS

        for week in weeks_sorted:
            week_df = media_df[media_df['week'] == week]
            if len(week_df) > 0:
                pct = len(week_df[week_df['depth'] > 0]) / len(week_df) * 100
            else:
                pct = 0
            weekly_pct.append(pct)

        bars = ax.bar(range(len(weeks_sorted)), weekly_pct,
                      color=colors[idx], alpha=0.8, edgecolor='white', linewidth=0.5)

        ax.set_title(f'{media_name}', fontsize=14, fontweight='bold', pad=15)
        ax.set_ylabel('% материалов с продстатой', fontsize=11)
        ax.set_xticks(range(len(weeks_sorted)))
        ax.set_xticklabels([f'W{w+1}' for w in range(len(weeks_sorted))],
                           rotation=45, ha='right', fontsize=9)
        ax.set_ylim(0, 100)

        for bar, val in zip(bars, weekly_pct):
            if val > 0:
                ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1,
                        f'{val:.0f}%', ha='center', va='bottom', fontsize=8,
                        fontweight='bold')

    fig.suptitle('% материалов с использованием продвинутой статистики',
                 fontsize=16, fontweight='bold', y=1.02)
    plt.tight_layout()
    path = os.path.join(output_dir, '01_bar_percentage.png')
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    log.info(f"  Сохранён: {path}")


def _plot_top_sources(df: pd.DataFrame, output_dir: str):
    """Столбчатая диаграмма: топ источников продвинутой статистики."""
    if df.empty or 'sources' not in df.columns:
        return

    source_counter = Counter()
    for s in df['sources']:
        if s:
            for src in s.split(', '):
                src = src.strip()
                if src:
                    source_counter[src] += 1

    if not source_counter:
        return

    top_sources = source_counter.most_common(10)
    labels, values = zip(*top_sources)

    fig, ax = plt.subplots(figsize=(12, 6))

    colors = plt.cm.Set2(range(len(labels)))
    bars = ax.barh(range(len(labels)), values, color=colors,
                   edgecolor='white', linewidth=0.5)

    ax.set_title('Топ источников продвинутой статистики',
                 fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Количество упоминаний', fontsize=12)
    ax.set_ylabel('Источник', fontsize=12)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=10)
    ax.invert_yaxis()

    for bar, val in zip(bars, values):
        ax.text(bar.get_width() + 0.1, bar.get_y() + bar.get_height() / 2,
                str(val), ha='left', va='center', fontsize=10, fontweight='bold')

    plt.tight_layout()
    path = os.path.join(output_dir, '06_top_sources.png')
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    log.info(f"  Сохранён: {path}")


def _plot_timeline(df: pd.DataFrame, output_dir: str):
    """Таймлайн: частота упоминаний на 1 статью."""
    fig, ax = plt.subplots(figsize=(12, 6))

    colors = ['#2E86AB', '#A23B72', '#F18F01']

    for idx, media_name in enumerate(df['media'].unique()):
        media_df = df[df['media'] == media_name]
        mentions = []
        for week in WEEK_LABELS:
            week_df = media_df[media_df['week'] == week]
            if len(week_df) > 0:
                mentions.append(week_df['total_mentions'].sum() / len(week_df))
            else:
                mentions.append(0)

        ax.plot(range(len(WEEK_LABELS)), mentions, marker='s', linewidth=2.5,
                markersize=8, color=colors[idx], linestyle='--', label=media_name)

    ax.set_title('Частота упоминаний метрик на 1 статью',
                 fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Неделя', fontsize=12)
    ax.set_ylabel('Упоминаний на статью', fontsize=12)
    ax.set_xticks(range(len(WEEK_LABELS)))
    ax.set_xticklabels([f'W{w+1}' for w in range(len(WEEK_LABELS))],
                       rotation=45, ha='right')
    ax.legend(fontsize=11, loc='upper left')

    plt.tight_layout()
    path = os.path.join(output_dir, '02_timeline_mentions.png')
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    log.info(f"  Сохранён: {path}")


def _plot_heatmap(df: pd.DataFrame, output_dir: str):
    """Тепловая карта: частота метрик по СМИ."""
    if df.empty:
        return

    media_names = df['media'].unique()
    all_metric_names = list(METRICS.keys())

    heatmap_data = pd.DataFrame(0.0, index=media_names, columns=all_metric_names)

    for media_name in media_names:
        media_df = df[df['media'] == media_name]
        for _, row in media_df.iterrows():
            if row.get('metrics_detail'):
                try:
                    metrics_dict = json.loads(row['metrics_detail'])
                    for metric, count in metrics_dict.items():
                        if metric in all_metric_names:
                            heatmap_data.loc[media_name, metric] += count
                except (json.JSONDecodeError, TypeError):
                    pass

    heatmap_data = heatmap_data.astype(int)

    fig, ax = plt.subplots(figsize=(14, 5))

    cmap = sns.color_palette("YlOrRd", as_cmap=True)
    sns.heatmap(heatmap_data, annot=True, fmt='d', cmap=cmap,
                linewidths=1, linecolor='white',
                cbar_kws={'label': 'Всего упоминаний'},
                ax=ax)

    ax.set_title('Тепловая карта: общее число упоминаний метрик по СМИ за период',
                 fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Метрика', fontsize=12)
    ax.set_ylabel('СМИ', fontsize=12)
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    path = os.path.join(output_dir, '03_heatmap_metrics.png')
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    log.info(f"  Сохранён: {path}")


def _plot_pie_viz_types(df: pd.DataFrame, output_dir: str):
    """Круговые диаграммы: тип визуализации по СМИ."""
    media_names = df['media'].unique()
    fig, axes = plt.subplots(1, len(media_names), figsize=(7 * len(media_names), 6))

    if len(media_names) == 1:
        axes = [axes]

    colors_pie = ['#2E86AB', '#A23B72', '#F18F01', '#6AB187']

    for idx, (ax, media_name) in enumerate(zip(axes, media_names)):
        media_df = df[df['media'] == media_name]

        viz_counter = Counter()
        for viz_str in media_df['visualization_type']:
            for vtype in viz_str.split(', '):
                viz_counter[vtype] += 1

        if viz_counter:
            labels = list(viz_counter.keys())
            sizes = list(viz_counter.values())
            wedges, texts, autotexts = ax.pie(
                sizes, labels=None, autopct='%1.1f%%',
                colors=colors_pie[:len(labels)],
                startangle=90, pctdistance=0.85,
                wedgeprops={'edgecolor': 'white', 'linewidth': 1.5}
            )
            ax.set_title(f'{media_name}', fontsize=14, fontweight='bold', pad=15)
            ax.legend(wedges, [f'{l} ({s})' for l, s in zip(labels, sizes)],
                      title="Тип", loc='center left', bbox_to_anchor=(1, 0, 0.5, 1))
        else:
            ax.text(0.5, 0.5, 'Нет данных', ha='center', va='center',
                    transform=ax.transAxes, fontsize=12)
            ax.set_title(f'{media_name}', fontsize=14, fontweight='bold')

    fig.suptitle('Способы подачи продвинутой статистики',
                 fontsize=16, fontweight='bold', y=1.05)
    plt.tight_layout()
    path = os.path.join(output_dir, '04_pie_viz_types.png')
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    log.info(f"  Сохранён: {path}")


def _plot_top_authors(df: pd.DataFrame, output_dir: str):
    """Топ-10 авторов, наиболее часто использующих продвинутую статистику."""
    if df.empty or 'author' not in df.columns:
        return

    with_stats = df[(df['depth'] > 0) & (df['author'].str.strip() != '')].copy()
    if with_stats.empty:
        return

    author_stats = with_stats.groupby('author').agg(
        articles_with_stats=('title', 'count'),
        total_depth=('depth', 'sum'),
        total_mentions=('total_mentions', 'sum'),
    ).reset_index()

    author_stats = author_stats.sort_values('articles_with_stats', ascending=False).head(10)

    if author_stats.empty:
        return

    fig, ax = plt.subplots(figsize=(12, 6))

    colors = plt.cm.Set2(range(len(author_stats)))

    bars = ax.barh(range(len(author_stats)), author_stats['articles_with_stats'].values,
                   color=colors, edgecolor='white', linewidth=0.5)

    ax.set_title('Топ-10 авторов по частоте использования продвинутой статистики',
                 fontsize=14, fontweight='bold', pad=15)
    ax.set_xlabel('Количество статей с продстатой', fontsize=12)
    ax.set_ylabel('Автор', fontsize=12)
    ax.set_yticks(range(len(author_stats)))
    ax.set_yticklabels(author_stats['author'].values, fontsize=10)
    ax.invert_yaxis()

    for bar, val in zip(bars, author_stats['articles_with_stats'].values):
        ax.text(bar.get_width() + 0.1, bar.get_y() + bar.get_height() / 2,
                str(val), ha='left', va='center', fontsize=10, fontweight='bold')

    plt.tight_layout()
    path = os.path.join(output_dir, '05_top_authors.png')
    fig.savefig(path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    log.info(f"  Сохранён: {path}")


# %% [markdown]
# ## 10. Запуск анализа

# %%
def run_full_analysis(dry_run: bool = True, media: Optional[str] = None):
    """
    Полный запуск анализа.

    Параметры:
    - dry_run: если True, используются образцы статей;
                если False, выполняется живой скрейпинг сайтов.
    - media: если указано ('sports'/'championat'/'sport-express'/'sport_express'),
             анализируется только одно СМИ; если None — все три.
    """
    # Нормализация media_key
    if media == 'sport-express':
        media = 'sport_express'

    log.info("=" * 60)
    log.info("ЗАПУСК АНАЛИЗА ИСПОЛЬЗОВАНИЯ ПРОДВИНУТОЙ СТАТИСТИКИ")
    log.info(f"Режим: {'ТЕСТОВЫЙ (образцы)' if dry_run else 'ПОЛНЫЙ (скрейпинг)'}")
    if media:
        log.info(f"СМИ: {MEDIA_CONFIGS.get(media, MediaSource(media, media, '', '', '', '', '')).name}")
    log.info(f"Недель для анализа: {len(WEEKS)}")
    log.info(f"Метрик для поиска: {len(METRICS)}")
    log.info(f"Источников для поиска: {len(SOURCES)}")
    log.info("=" * 60)

    start_time = time.time()

    try:
        df = build_analysis_pipeline(dry_run=dry_run, media=media)
    except KeyboardInterrupt:
        log.warning("\nАнализ прерван пользователем (Ctrl+C)")
        return pd.DataFrame(), pd.DataFrame()
    except Exception as e:
        log.error(f"Критическая ошибка при сборе данных: {e}")
        import traceback
        traceback.print_exc()
        log.info("Результаты сохранены до момента ошибки (если есть).")
        return pd.DataFrame(), pd.DataFrame()

    if df.empty:
        log.warning("Нет данных для анализа!")
        return pd.DataFrame(), pd.DataFrame()

    log.info(f"\n{'='*60}")
    log.info(f"АНАЛИЗ ЗАВЕРШЁН. Всего статей: {len(df)}")
    log.info(f"Время выполнения: {time.time() - start_time:.1f} сек")
    log.info(f"{'='*60}")

    dfs, summary = export_results(df)

    log.info(f"\n{'='*60}")
    log.info("СВОДНАЯ ТАБЛИЦА:")
    log.info(f"{'='*60}")
    ru = SUMMARY_COLUMNS_RU
    for _, row in summary.iterrows():
        log.info(f"  {row.get(ru['media'], '?'):20s} | "
                 f"Статей: {row.get(ru['total_articles'], 0):3d} | "
                 f"С продстатой: {row.get(ru['pct_advanced_stats'], 0):5.1f}% | "
                 f"Глубина: {row.get(ru['avg_depth'], 0):.2f} | "
                 f"Упоминаний/ст: {row.get(ru['mentions_per_article'], 0):.2f}")

    create_all_visualizations(df)

    log.info(f"\n{'='*60}")
    log.info("РЕЗУЛЬТАТЫ СОХРАНЕНЫ В:")
    log.info(f"  {OUTPUT_DIR}/")

    return dfs, summary


# %% [markdown]
# ## 11. Точка входа

# %%
if __name__ == '__main__':
    matplotlib.use('Agg')
    import argparse
    parser = argparse.ArgumentParser(
        description='Анализ продвинутой футбольной статистики в СМИ'
    )
    parser.add_argument('--live', action='store_true',
                        help='Выполнить живой скрейпинг (по умолч. тестовый режим)')
    parser.add_argument('--no-cache', action='store_true',
                        help='Не использовать кэш URL, выполнить полный сбор заново')
    parser.add_argument('--media', type=str, default=None, nargs='?',
                        choices=['sports', 'championat', 'sport_express'],
                        help='Анализировать только указанное СМИ')
    args = parser.parse_args()

    if args.no_cache:
        for f in os.listdir(OUTPUT_DIR):
            if f.endswith('.json') and (f.startswith('_url_cache_') or f.startswith('_parsed_cache_')):
                os.remove(os.path.join(OUTPUT_DIR, f))
                log.info(f"Удалён кэш: {f}")

    run_full_analysis(dry_run=not args.live, media=args.media)
